"""
hud_drawer.py
Handles all OpenCV drawing operations to keep the main logic clean.
"""
import cv2
from core.vision_utils import name_from_identity_path

class HUDVisualizer:
    @staticmethod
    def draw_people(frame, person_boxes):
        for box in person_boxes:
            px1, py1, px2, py2 = map(int, box)
            cv2.rectangle(frame, (px1, py1), (px2, py2), (0, 255, 0), 1)
            cv2.putText(frame, "person", (px1, py1 - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 0), 1)

    @staticmethod
    def draw_faces(frame, cached_people):
        if cached_people and not cached_people[0].empty:
            for person in cached_people:
                try:
                    fx = person['source_x'].iloc[0]
                    fy = person['source_y'].iloc[0]
                    fw = person['source_w'].iloc[0]
                    fh = person['source_h'].iloc[0]
                    name = name_from_identity_path(person['identity'].iloc[0])
                    cv2.rectangle(frame, (fx, fy), (fx + fw, fy + fh), (255, 0, 255), 2)
                    cv2.putText(frame, name, (fx, fy - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 0, 255), 2)
                except Exception:
                    continue

    @staticmethod
    def draw_trash_tracking(frame, trash_data, tracked_objects, ghost_events):
        # Draw ghosts
        for ghost in ghost_events:
            gx, gy = int(ghost['last_pos'][0]), int(ghost['last_pos'][1])
            cv2.drawMarker(frame, (gx, gy), (0, 255, 255), cv2.MARKER_CROSS, 20, 2)
            cv2.putText(frame, f"Ghost: {ghost['holder']}", (gx + 10, gy - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)

        # Draw trash
        for box, track_id, label in trash_data:
            x1, y1, x2, y2 = map(int, box)
            
            if track_id is None:
                cv2.rectangle(frame, (x1, y1), (x2, y2), (255, 255, 255), 2)
                cv2.putText(frame, f"{label} (Tracking...)", (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
                continue

            obj = tracked_objects.get(track_id)
            if not obj: continue

            # Determine color based on state
            color = (0, 255, 0)
            if obj['state'] == 'NEAR_PERSON': color = (255, 165, 0)
            elif obj['state'] == 'POSSIBLY_ABANDONED': color = (0, 0, 255) if obj['abandon_frames'] > 0 else (0, 165, 255)
            elif obj['state'] == 'LITTERED': color = (0, 0, 200)

            if obj['state'] == 'LITTERED':
                cv2.putText(frame, f"LITTERED BY: {obj['last_holder']}", (x1, y1 - 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            status = f"ID:{track_id} {label} | {obj['state']} | assoc:{obj['frames_associated']}"
            if obj['state'] == 'POSSIBLY_ABANDONED': status += f" | aband:{obj['abandon_frames']}"
            cv2.putText(frame, status, (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.4, color, 1)

    @staticmethod
    def draw_system_hud(frame, ground_y, buf_depth, buffer_fps, buffer_seconds, frame_w):
        cv2.line(frame, (0, int(ground_y)), (frame_w, int(ground_y)), (200, 200, 200), 1)
        cv2.putText(frame, f"Buffer: {buf_depth / buffer_fps:.0f}s / {buffer_seconds}s",
                    (frame_w - 210, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (150, 150, 150), 1)
