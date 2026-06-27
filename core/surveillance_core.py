"""
surveillance_core.py
Drop-in replacement for IntegratedArchitecture.py.
Instead of cv2.imshow it pushes:
  - JPEG-encoded frames  → frame_queue
  - event dicts          → event_queue
Run this in a background thread from FastAPI.
"""
import requests
import time
import logging
from ultralytics import YOLO
import cv2
import math
import pandas as pd
from datetime import datetime, timedelta
import os
from collections import deque
import threading
import queue
import torch
from core.vision_utils import get_closest_face, nearest_person_dist
from database.db_manager import db
from core.litter_tracker import LitterTracker
from core.hud_drawer import HUDVisualizer

#adding logger to get better info in terminal
logger = logging.getLogger(__name__)
if not logging.getLogger().hasHandlers():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

#making deepface optional incase its missing or fauils to load
try:
    from deepface import DeepFace as _DeepFace
    DEEPFACE_AVAILABLE = True
except Exception as e:
    _DeepFace = None
    DEEPFACE_AVAILABLE = False
    logger.warning(f"DeepFace not available ({e}) - face recognition disabled.")


# ── Public queues FastAPI reads from ──────────────────────────────────────────
frame_queue = queue.Queue(maxsize=2)   # holds raw JPEG bytes
event_queue = queue.Queue(maxsize=100) # holds dicts

# ── Models & paths ─────────────────────────────────────────────────────────────
models_list = ["VGG-Face", "Facenet", "Facenet512", "OpenFace", "DeepFace", "DeepID", "ArcFace", "Dlib", "SFace"]
metrics     = ["cosine", "euclidean", "euclidean_l2"]

FACE_DB_PATH = "face_database"
os.makedirs(FACE_DB_PATH, exist_ok=True)
CAMERA_SOURCE = os.environ.get("CAMERA_SOURCE", "1")
try:
    CAMERA_SOURCE = int(CAMERA_SOURCE)
except ValueError:
    pass 

# Use CUDA if it's actually present, otherwise fall back to CPU.
DEVICE = 'cuda' if torch.cuda.is_available() else 'cpu'
if DEVICE == 'cpu':
    logger.warning("No CUDA GPU detected - running YOLO on CPU (will be slower).")

YOLO_CONF_THRESH = 0.25  # minimum detection confidence;

model      = YOLO('yolo11s.pt').to(DEVICE)
classNames = model.names

directory      = 'FineDatabase'
screenshot_dir = os.path.join(directory, 'Screenshots')
clips_dir      = os.path.join(directory, 'Clips')
os.makedirs(directory,      exist_ok=True)
os.makedirs(screenshot_dir, exist_ok=True)
os.makedirs(clips_dir,      exist_ok=True)


# ── Tracking state ──────────────────────────────────────────────────────────
last_updated     = {}
tracked_objects  = {}
cached_people    = []
frame_count      = 0
ghost_events     = []

# ── Thresholds ──────────────────────────────────────────────────────────────
PERSON_ASSOC_DIST    = 180
MIN_FRAMES_ASSOC     = 3
ABANDON_FRAMES_REQ   = 5
STATIONARY_PX_THRESH = 15
GROUND_Y_RATIO       = 0.65
GHOST_EXPIRE_SEC     = 5
GHOST_RADIUS_PX      = 150
DEEPFACE_EVERY_N     = 5
FINE_COOLDOWN_MIN    = 2

# ── Rolling frame buffer ─────────────────────────────────────────────────────
BUFFER_SECONDS = 30
BUFFER_FPS     = 15
BUFFER_W       = 320
BUFFER_H       = 240

class FrameBuffer:
    def __init__(self, seconds=BUFFER_SECONDS, fps=BUFFER_FPS):
        self.maxlen      = seconds * fps
        self.fps         = fps
        self._buf        = deque(maxlen=self.maxlen)
        self._lock       = threading.Lock()
        self._skip_count = 0
        self._keep_every = max(1, round(30 / fps))

    def push(self, frame):
        self._skip_count += 1
        if self._skip_count < self._keep_every:
            return
        self._skip_count = 0
        small = cv2.resize(frame, (BUFFER_W, BUFFER_H))
        with self._lock:
            self._buf.append(small)

    def depth(self):
        with self._lock:
            return len(self._buf)

    def save_async(self, filepath, last_n_seconds=BUFFER_SECONDS):
        with self._lock:
            frames = list(self._buf)
        max_frames = last_n_seconds * self.fps
        frames     = frames[-max_frames:]
        t = threading.Thread(target=self._write_clip, args=(filepath, frames), daemon=True)
        t.start()

    @staticmethod
    def _write_clip(filepath, frames):
        if not frames:
            return
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        out    = cv2.VideoWriter(filepath, fourcc, BUFFER_FPS, (BUFFER_W, BUFFER_H))
        for f in frames:
            out.write(f)
        out.release()
        logger.info(f"Clip saved -> {filepath}")

frame_buffer = FrameBuffer()

# ── Helpers ──────────────────────────────────────────────────────────────────
def _push_event(kind: str, data: dict):
    try:
        event_queue.put_nowait({"type": kind, "ts": datetime.now().isoformat(), **data})
    except queue.Full:
        pass

def update_fines(name, offense, current_time, frame):
    logger.info(f"DEBUG: Attempting to issue fine for {name}...")
    
    timestamp_str  = current_time.strftime("%Y%m%d_%H%M%S")
    clip_filename  = f"{name}_{offense}_{timestamp_str}.mp4"

    try:
        fine_issued = db.add_fine(name, offense, current_time, clip_filename, fine_amount=200)
        logger.info(f"DEBUG: Database returned: {fine_issued}")
    except Exception:
        return # Stop here, don't try to save files if DB failed

    if fine_issued:
        logger.info("DEBUG: Fine accepted! Saving files...")
        screenshot_filename = f"{name}_{offense}_{timestamp_str}.jpg"
        cv2.imwrite(os.path.join(screenshot_dir, screenshot_filename), frame)
        
        clip_filepath = os.path.join(clips_dir, clip_filename)
        frame_buffer.save_async(clip_filepath, last_n_seconds=15)
    else:
        return

# ── Main surveillance loop ────────────────────────────────────────────────────
_stop_event = threading.Event()

deepface_frame = None
deepface_results = []
deepface_lock = threading.Lock()
deepface_frame_lock = threading.Lock()

def deepface_worker():
    global deepface_frame, deepface_results
    while not _stop_event.is_set():
        frame_to_scan = None
        with deepface_frame_lock:
            if deepface_frame is not None:
                frame_to_scan = deepface_frame.copy()
                deepface_frame = None   
        if frame_to_scan is not None:            
            try:
                # Run the heavy face recognition in the background
                res = _DeepFace.find(
                    img_path=frame_to_scan, db_path=f"{FACE_DB_PATH}/",
                    model_name=models_list[2], distance_metric=metrics[2],
                    enforce_detection=False, silent=True
                )
                # Safely update the results
                with deepface_lock:
                    deepface_results = res
            except Exception:
                pass
        time.sleep(0.05) # Prevent CPU thrashing

# Start the worker thread only if DeepFace actually imported.
if DEEPFACE_AVAILABLE:
    df_thread = threading.Thread(target=deepface_worker, daemon=True)
    df_thread.start()

def run():
    """Call this in a daemon thread from FastAPI startup."""
    global frame_count

    if not DEEPFACE_AVAILABLE:
        logger.warning("Running without face recognition (DeepFace unavailable).")

    logger.info("Booting surveillance...")
    cap = cv2.VideoCapture(CAMERA_SOURCE)
    if not cap.isOpened():
        logger.error(f"Could not open camera source: {CAMERA_SOURCE!r} - check it's correct and reachable.")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1) 

    VALID_TRASH_CLASSES = {'bottle', 'cup'}
    CAMERA_READ_RETRIES = 30
    camera_fail_streak = 0

    # 1. Initialize classes!
    tracker = LitterTracker()
    visuals = HUDVisualizer()

    while not _stop_event.is_set():
        ret, frame = cap.read()
        if not ret:
            camera_fail_streak += 1
            if camera_fail_streak >= CAMERA_READ_RETRIES:
                logger.error("Camera lost - surveillance stopped.")
                break
            time.sleep(0.5)
            continue
        
        camera_fail_streak = 0
        frame_count += 1
        frame_h, frame_w = frame.shape[:2]
        GROUND_Y = frame_h * GROUND_Y_RATIO

        frame_buffer.push(frame)

        # ══════════════════════════════════════════════════════════════════════
        # PHASE 1: DATA EXTRACTION (YOLO & DeepFace)
        # ══════════════════════════════════════════════════════════════════════
        predictions = model.track(frame, persist=True, tracker="bytetrack.yaml", conf=YOLO_CONF_THRESH, classes=[0, 39, 41], verbose=False)

        person_boxes = []
        trash_data   = []
        box_height = 0

        if predictions[0].boxes is not None:
            boxes     = predictions[0].boxes.xyxy.cpu().numpy()
            classes   = predictions[0].boxes.cls.int().cpu().tolist()
            track_ids = (predictions[0].boxes.id.int().cpu().tolist() if predictions[0].boxes.id is not None else [None] * len(boxes))

            # Gather pure data (Notice we are NO LONGER drawing boxes here!)
            for box, t_id, cls in zip(boxes, track_ids, classes):
                label = classNames[cls].lower()
                if label == 'person':
                    person_boxes.append(box)
                    # Set target for the cool HUD (largest person)
                    box_h = box[3] - box[1]
                    if box_h > box_height:
                        box_height = int(box_h)
                elif label in VALID_TRASH_CLASSES:
                    trash_data.append((box, t_id, classNames[cls]))

        # Grab DeepFace names safely
        if DEEPFACE_AVAILABLE and frame_count % DEEPFACE_EVERY_N == 0:
            with deepface_frame_lock:
                deepface_frame = frame.copy()

        with deepface_lock:
            cached_people = deepface_results

        # ══════════════════════════════════════════════════════════════════════
        # PHASE 2: STATE MACHINE LOGIC
        # ══════════════════════════════════════════════════════════════════════
        new_fines = tracker.update(trash_data, person_boxes, cached_people, GROUND_Y)
        
        for fine in new_fines:
            # FIRE AND FORGET: Hand the heavy lifting to a background worker
            threading.Thread(
                target=update_fines,
                args=(fine['holder'], fine['offense'], datetime.now(), frame.copy()),
                daemon=True
            ).start()
            
            _push_event("alert", {"msg": f"{fine['offense']} detected by {fine['holder']}"})

        # ══════════════════════════════════════════════════════════════════════
        # PHASE 3: DRAWING & VISUALS
        # ══════════════════════════════════════════════════════════════════════
        visuals.draw_people(frame, person_boxes)
        visuals.draw_faces(frame, cached_people)
        visuals.draw_trash_tracking(frame, trash_data, tracker.tracked_objects, tracker.ghost_events)
        visuals.draw_system_hud(frame, GROUND_Y, frame_buffer.depth(), BUFFER_FPS, BUFFER_SECONDS, frame_w)

        # ══════════════════════════════════════════════════════════════════════
        # PHASE 4: VIDEO STREAM PUSH
        # ══════════════════════════════════════════════════════════════════════
        _, jpeg = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        try:
            if frame_queue.full():
                try: frame_queue.get_nowait()
                except queue.Empty: pass
            frame_queue.put_nowait(jpeg.tobytes())
        except queue.Full:
            pass

    cap.release()
    logger.info("Surveillance stopped.")
