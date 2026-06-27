"""
vision_utils.py
Pure-logic helpers used by surveillance_core.py — no cv2, no YOLO, no
DeepFace, no hardware. Kept separate so they're fast/cheap to unit-test
without loading a GPU model or starting background threads.
"""
import math


def name_from_identity_path(identity_path, db_root_name="face_database"):
    """Pull a person's name out of a DeepFace `identity` match path, e.g.
    'face_database/Murad/photo.jpg' -> 'Murad'.

    Two things go wrong with a plain `path.split('/')[-2]`:
      1. On Windows, DeepFace can return backslash paths, so splitting only
         on '/' never finds the separator.
      2. If an image sits directly in face_database/ instead of inside a
         per-person subfolder, the path only has two segments, so [-2]
         silently returns the db folder's own name — exactly how
         "Reg_No: face_database" showed up in the fines spreadsheet.
    """
    norm_path = str(identity_path).replace("\\", "/")
    parts = [p for p in norm_path.split("/") if p]
    if len(parts) < 2:
        return "Unknown"
    parent = parts[-2]
    if parent == db_root_name:
        return "Unknown"
    return parent


def get_closest_face(cx, cy, people, db_root_name="face_database"):
    closest_name = "Unknown"
    min_dist     = float('inf')
    if not people or people[0].empty:
        return closest_name
    for person in people:
        try:
            x = person['source_x'].iloc[0]
            y = person['source_y'].iloc[0]
            w = person['source_w'].iloc[0]
            h = person['source_h'].iloc[0]
            dist = math.hypot((x + w / 2) - cx, (y + h / 2) - cy)
            if dist < min_dist:
                min_dist     = dist
                closest_name = name_from_identity_path(person['identity'].iloc[0], db_root_name)
        except Exception:
            continue
    return closest_name


def nearest_person_dist(cx, cy, person_boxes):
    min_dist = float('inf')
    for box in person_boxes:
        x1, y1, x2, y2 = box
        dist = math.hypot(cx - (x1 + x2) / 2, cy - (y1 + y2) / 2)
        if dist < min_dist:
            min_dist = dist
    return min_dist