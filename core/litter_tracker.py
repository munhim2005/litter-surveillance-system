"""
litter_tracker.py
Handles the state machine for objects with Flicker Protection
"""
import math
from datetime import datetime, timedelta
from collections import deque
from core.vision_utils import get_closest_face, nearest_person_dist

class LitterTracker:
    def __init__(self):
        self.tracked_objects = {}
        self.ghost_events = []
        
        # Tracking Thresholds (Calibrated for 30fps)
        self.PERSON_ASSOC_DIST = 180
        self.MIN_FRAMES_ASSOC = 15
        self.ABANDON_FRAMES_REQ = 45
        self.STATIONARY_PX_THRESH = 50
        self.GHOST_EXPIRE_SEC = 5
        self.GHOST_RADIUS_PX = 150
        
        # NEW: Flicker Protection!
        # Allow a bottle to disappear for 15 frames (0.5s) without losing its memory
        self.MAX_INVISIBLE_FRAMES = 15 

    def update(self, trash_data, person_boxes, cached_people, ground_y):
        now = datetime.now()
        active_ids = {t[1] for t in trash_data if t[1] is not None}
        new_fines = []

        # 1. Clean up stale objects (With Flicker Protection)
        stale_ids = [k for k in self.tracked_objects if k not in active_ids]
        for stale_id in stale_ids:
            obj = self.tracked_objects[stale_id]
            obj['invisible_frames'] += 1  # The bottle is missing this frame

            # ONLY delete the object if it has been missing for too long
            if obj['invisible_frames'] > self.MAX_INVISIBLE_FRAMES:
                if obj['state'] == 'NEAR_PERSON' and obj['frames_associated'] >= self.MIN_FRAMES_ASSOC:
                    last_pos = list(obj['pos_history'])[-1] if obj['pos_history'] else None
                    if last_pos:
                        self.ghost_events.append({
                            'holder': obj['last_holder'],
                            'last_pos': last_pos,
                            'expires': now + timedelta(seconds=self.GHOST_EXPIRE_SEC),
                        })
                del self.tracked_objects[stale_id]

        # 2. Clean up expired ghosts
        self.ghost_events[:] = [g for g in self.ghost_events if g['expires'] > now]

        # 3. Update active trash objects
        for box, track_id, label in trash_data:
            if track_id is None:
                continue

            x1, y1, x2, y2 = map(int, box)
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2

            # Initialize new object
            if track_id not in self.tracked_objects:
                self.tracked_objects[track_id] = {
                    'state': 'IDLE',
                    'pos_history': deque(maxlen=30),
                    'frames_associated': 0,
                    'abandon_frames': 0,
                    'last_holder': 'Unknown',
                    'fined': False,
                    'invisible_frames': 0  # NEW: Tracks missing frames
                }
                # Check if it spawned near a ghost
                for ghost in self.ghost_events:
                    ghost_dist = math.hypot(cx - ghost['last_pos'][0], cy - ghost['last_pos'][1])
                    if ghost_dist < self.GHOST_RADIUS_PX:
                        self.tracked_objects[track_id].update({
                            'state': 'POSSIBLY_ABANDONED',
                            'last_holder': ghost['holder'],
                            'frames_associated': self.MIN_FRAMES_ASSOC,
                        })
                        self.ghost_events.remove(ghost)
                        break

            # Process state transitions
            obj = self.tracked_objects[track_id]
            
            # Reset the invisible counter because we see it this frame!
            obj['invisible_frames'] = 0 
            obj['pos_history'].append((cx, cy))

            person_dist = nearest_person_dist(cx, cy, person_boxes)
            on_ground = cy > ground_y

            if person_dist < self.PERSON_ASSOC_DIST:
                obj['state'] = 'NEAR_PERSON'
                obj['frames_associated'] += 1
                obj['abandon_frames'] = 0
                obj['last_holder'] = get_closest_face(cx, cy, cached_people)
            
            elif obj['state'] == 'NEAR_PERSON' and person_dist >= self.PERSON_ASSOC_DIST:
                obj['state'] = 'POSSIBLY_ABANDONED' if obj['frames_associated'] >= self.MIN_FRAMES_ASSOC else 'IDLE'
            
            elif obj['state'] == 'POSSIBLY_ABANDONED':
                if person_dist < self.PERSON_ASSOC_DIST:
                    obj['state'] = 'NEAR_PERSON'
                    obj['abandon_frames'] = 0
                else:
                    # FIX 1: We removed the strict 'on_ground' requirement.
                    positions = list(obj['pos_history'])
                    if len(positions) >= 5:
                        recent_movement = max(math.hypot(positions[-1][0] - p[0], positions[-1][1] - p[1]) for p in positions[-5:])
                        
                        # FIX 2: Hardcoded a generous 50-pixel jitter allowance
                        if recent_movement < self.STATIONARY_PX_THRESH:
                            obj['abandon_frames'] += 1
                        else:
                            obj['abandon_frames'] = 0

            # Trigger fine
            if obj['state'] == 'POSSIBLY_ABANDONED' and obj['abandon_frames'] >= self.ABANDON_FRAMES_REQ and not obj['fined']:
                obj['fined'] = True
                obj['state'] = 'LITTERED'
                new_fines.append({'holder': obj['last_holder'], 'offense': 'Littering'})

        return new_fines