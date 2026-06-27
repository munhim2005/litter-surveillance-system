# litter-surveillance-system

An end-to-end system that watches a live camera feed, detects littering as it
happens, identifies who did it, and logs evidence — combining real-time
object detection, multi-object tracking, face recognition, and a custom
state machine, behind a full-stack live dashboard.

## Features

- **Real-time detection & tracking** — YOLO11 finds people and litter
  (bottles, cups) in each frame; ByteTrack keeps a persistent ID on each one
  across frames.
- **Littering state machine** — tracked objects move through
  `IDLE → NEAR_PERSON → POSSIBLY_ABANDONED → LITTERED`, with flicker
  protection (tolerates a few missed detections from occlusion/motion blur
  without losing track) and "ghost events" that re-associate an object with
  its last known holder if its tracking ID gets dropped and re-acquired.
- **Optional face recognition** — DeepFace (Facenet512 embeddings, cosine
  distance) runs in its own background thread every 5th frame, matching
  faces against `face_database/` to attach a name to each fine. Runs fine
  without it too — fines just log as "Unknown."
- **Automatic evidence capture** — each fine saves a screenshot and a 15-
  second video clip pulled from a rolling in-memory frame buffer, plus a row
  in an Excel-backed fines database (thread-safe, with a per-person cooldown
  so the same person isn't fined repeatedly for one incident).
- **Live web dashboard** — MJPEG video stream, Server-Sent Events for
  real-time alerts, and a fines/clips browser, all in one React app.

## How it works

Each frame goes through four phases in `core/surveillance_core.py`:

1. **Data extraction** — YOLO11 + ByteTrack detect and track people and
   litter in one pass (`model.track(..., classes=[0, 39, 41])` — restricted
   to person/bottle/cup at the model level). DeepFace, running in a separate
   thread, supplies the latest face-match results without blocking this loop.
2. **State machine** (`core/litter_tracker.py`) — updates every tracked
   object's state based on proximity to people and how long it's been
   stationary, returning any new fines this frame triggered.
3. **Drawing** (`core/hud_drawer.py`) — renders bounding boxes, face labels,
   and tracking state onto the frame.
4. **Stream push** — the frame is JPEG-encoded and pushed to a queue FastAPI
   reads from for the live video feed.

Fines and DeepFace results never block the main loop — both run as
background threads/workers that the loop reads from non-blockingly.

## Tech stack

| Layer | Tech |
|---|---|
| Detection & tracking | YOLO11 (Ultralytics), ByteTrack |
| Face recognition | DeepFace (Facenet512) |
| Backend | FastAPI, Uvicorn |
| Frontend | React (Vite) |
| Storage | pandas / openpyxl (Excel-backed fines DB) |
| Video | OpenCV |

## Project structure

```
.
├── core/
│   ├── surveillance_core.py   # main loop: capture → detect → track → draw → stream
│   ├── litter_tracker.py      # littering state machine
│   ├── hud_drawer.py          # all OpenCV drawing, kept separate from logic
│   └── vision_utils.py        # pure-logic helpers (no camera/GPU deps)
├── database/
│   └── db_manager.py          # thread-safe fines DB (Excel-backed)
├── backend/
│   └── main.py                # FastAPI: video stream, SSE events, fines/clips API
├── frontend/                  # React dashboard (Live / Fines / Clips tabs)
├── face_database/             # optional: add your own face photos here
├── wrapper.py                 # one-command launcher for backend + frontend
└── requirements.txt
```

## Setup

### 1. Install dependencies
```bash
pip install -r requirements.txt --break-system-packages
cd frontend && npm install && cd ..
```

### 2. (Optional) Add face photos for recognition
Create one subfolder per person inside `face_database/`, e.g.:
```
face_database/
└── Alice/
    └── photo1.jpg
```
Skip this entirely if you don't need names attached to fines — the system
runs fine without it.

### 3. Run
```bash
python wrapper.py
```
This starts both the backend and frontend. Open **http://localhost:5173**.

Or run manually in two terminals:
```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
cd frontend && npm run dev
```

## Configuration

Set these as environment variables before running — all optional, sensible
defaults are used if unset:

| Variable | Purpose | Default |
|---|---|---|
| `CAMERA_SOURCE` | Webcam index, or a URL for an IP/RTSP camera | `1` |
| `CORS_ORIGINS` | Comma-separated allowed origins, if deploying off localhost | `localhost:5173` |

## Known limitations

- **Litter class coverage**: only `bottle` and `cup` are detected. The
  YOLO11 checkpoint here is the stock COCO model (80 general classes) —
  COCO has no generic `trash`/`wrapper`/`can` category. Detecting those
  would need a model fine-tuned on a real litter dataset.
- **CPU fallback works but is slow** — runs without a GPU, but expect a
  noticeably lower frame rate.
- **Face recognition is approximate** — DeepFace match confidence isn't
  perfect; unmatched or low-confidence faces log as "Unknown" rather than a
  guess.

## License

MIT — see [LICENSE](./LICENSE). Built on [Ultralytics YOLO](https://github.com/ultralytics/ultralytics),
which is licensed AGPL-3.0 (or commercially) by Ultralytics; that applies to
the YOLO dependency itself, not to the code in this repository.
