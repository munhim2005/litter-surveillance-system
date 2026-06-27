"""
backend/main.py
FastAPI server — run from the project root (litter_dashboard/):
    uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
"""

import asyncio
import json
import os
import queue
import threading
from pathlib import Path
from typing import AsyncGenerator

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from database.db_manager import db

# ── Paths (resolved relative to project root) ─────────────────────────────────
ROOT          = Path(__file__).resolve().parent.parent
FINE_DB_DIR   = ROOT / "FineDatabase"
CLIPS_DIR     = FINE_DB_DIR / "Clips"
SCREENSHOTS   = FINE_DB_DIR / "Screenshots"
EXCEL_PATH    = FINE_DB_DIR / "fines.xlsx"

FINE_DB_DIR.mkdir(exist_ok=True)
CLIPS_DIR.mkdir(exist_ok=True)
SCREENSHOTS.mkdir(exist_ok=True)

app = FastAPI(title="LitterWatch Dashboard")

_default_origins = "http://localhost:5173,http://127.0.0.1:5173"
allowed_origins = os.environ.get("CORS_ORIGINS", _default_origins).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Serve clip videos as static files ─────────────────────────────────────────
app.mount("/clips", StaticFiles(directory=str(CLIPS_DIR)), name="clips")
app.mount("/screenshots", StaticFiles(directory=str(SCREENSHOTS)), name="screenshots")

# ── Surveillance thread ───────────────────────────────────────────────────────
_surveillance_started = False

@app.on_event("startup")
def start_surveillance():
    global _surveillance_started
    if _surveillance_started:
        return
    _surveillance_started = True
    try:
        import sys
        sys.path.insert(0, str(ROOT))
        from core import surveillance_core
        app.state.core = surveillance_core
        t = threading.Thread(target=surveillance_core.run, daemon=True)
        t.start()
        print("[API] Surveillance thread started.")
    except Exception as e:
        print(f"[API] Could not start surveillance: {e}")
        app.state.core = None


# ══════════════════════════════════════════════════════════════════════════════
# VIDEO STREAM — MJPEG
# ══════════════════════════════════════════════════════════════════════════════

async def _mjpeg_generator() -> AsyncGenerator[bytes, None]:
    core = getattr(app.state, "core", None)
    if core is None:
        return
    
    loop = asyncio.get_event_loop()
    
    while True:
        try:
            # 1. Try to get a frame (Throws queue.Empty if none are ready)
            jpeg = await loop.run_in_executor(
                None, lambda: core.frame_queue.get(timeout=1)
            )
        except queue.Empty:
            # Normal behavior: Wait a tiny bit and try again
            await asyncio.sleep(0.05)
            continue
        except Exception:
            # Thread pool shutting down or core crash
            break

        try:
            # 2. Try to send the frame to the browser
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
            )
        except Exception:
            break

@app.get("/video_feed")
async def video_feed():
    return StreamingResponse(
        _mjpeg_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


# ══════════════════════════════════════════════════════════════════════════════
# SERVER-SENT EVENTS — real-time alerts
# ══════════════════════════════════════════════════════════════════════════════

async def _sse_generator() -> AsyncGenerator[str, None]:
    core = getattr(app.state, "core", None)
    if core is None:
        return
    loop = asyncio.get_event_loop()
    while True:
        try:
            event = await loop.run_in_executor(
                None, lambda: core.event_queue.get(timeout=1)
            )
            yield f"data: {json.dumps(event)}\n\n"
        except Exception:
            yield ": keep-alive\n\n"
            await asyncio.sleep(1)

@app.get("/events")
async def events():
    return StreamingResponse(
        _sse_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ══════════════════════════════════════════════════════════════════════════════
# FINES — CRUD
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/api/fines")
def get_fines():
    df = db.read_fines()
    df["Date"] = df["Date"].astype(str)
    return JSONResponse(df.to_dict(orient="records"))

@app.delete("/api/fines/{index}")
def delete_fine(index: int):
    success = db.delete_fine(index)
    if not success:
        raise HTTPException(status_code=404, detail="Fine not Found")
    return {"ok": True}
# ══════════════════════════════════════════════════════════════════════════════
# CLIPS — list & delete
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/api/clips")
def list_clips():
    clips = []
    for f in sorted(CLIPS_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if f.suffix == ".mp4":
            clips.append({
                "filename": f.name,
                "url":      f"/clips/{f.name}",
                "size_kb":  round(f.stat().st_size / 1024, 1),
                "modified": f.stat().st_mtime,
            })
    return clips

@app.delete("/api/clips/{filename}")
def delete_clip(filename: str):
    # Sanitize
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    path = CLIPS_DIR / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Clip not found")
    path.unlink()
    # Also remove matching screenshot if present
    stem = path.stem
    for ext in [".jpg", ".png"]:
        ss = SCREENSHOTS / (stem + ext)
        if ss.exists():
            ss.unlink()
    return {"ok": True}
