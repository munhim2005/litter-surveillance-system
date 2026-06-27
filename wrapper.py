"""
wrapper.py — zero-effort launcher
Just run: python wrapper.py
"""

import subprocess
import sys
import os
import time
import shutil
import signal
import threading

ROOT = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.join(ROOT, "frontend")
DB_DIR       = os.path.join(ROOT, "FineDatabase")

processes = []

# ── Colour helpers ────────────────────────────────────────────────────────────
def c(text, code): return f"\033[{code}m{text}\033[0m"
def green(t):  return c(t, "92")
def yellow(t): return c(t, "93")
def red(t):    return c(t, "91")
def cyan(t):   return c(t, "96")
def bold(t):   return c(t, "1")

def log(tag, msg, colour=cyan):
    print(f"  {colour(f'[{tag}]')} {msg}")

# ── Step 1: Create directories & fines.xlsx if missing ───────────────────────
def setup_dirs():
    log("SETUP", "Creating directories…")
    for sub in ("Screenshots", "Clips"):
        os.makedirs(os.path.join(DB_DIR, sub), exist_ok=True)

    excel_path = os.path.join(DB_DIR, "fines.xlsx")
    if not os.path.exists(excel_path):
        try:
            import openpyxl
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.append(["Reg_No", "Date", "Offense", "Fine", "Clip"])
            wb.save(excel_path)
            log("SETUP", "Created fines.xlsx")
        except ImportError:
            # openpyxl not yet installed; pandas will create it later
            pass

# ── Step 2: npm install if node_modules is missing ───────────────────────────
def find_npm():
    """Find npm executable, handling Windows where it's npm.cmd."""
    # Try explicit Windows cmd first
    for candidate in ["npm.cmd", "npm"]:
        found = shutil.which(candidate)
        if found:
            return found
    return None

def ensure_npm():
    nm = os.path.join(FRONTEND_DIR, "node_modules")
    if os.path.isdir(nm):
        log("NPM", "node_modules already present, skipping install.")
        return

    npm = find_npm()
    if not npm:
        print(red("  [ERROR] npm not found. Install Node.js from https://nodejs.org"))
        sys.exit(1)

    log("NPM", "Running npm install… (first time only, may take a minute)")
    result = subprocess.run(
        [npm, "install"],
        cwd=FRONTEND_DIR,
        capture_output=True, text=True,
        shell=False
    )
    if result.returncode != 0:
        print(red("  [ERROR] npm install failed:"))
        print(result.stderr[-2000:])
        sys.exit(1)
    log("NPM", green("npm install done."))

# ── Step 3: Launch a subprocess and stream its output with a prefix ──────────
def stream(proc, prefix, colour):
    """Read stdout/stderr from proc and print with a coloured prefix."""
    def _read(stream):
        for line in iter(stream.readline, ""):
            line = line.rstrip()
            if line:
                print(f"  {colour(f'[{prefix}]')} {line}")
    t1 = threading.Thread(target=_read, args=(proc.stdout,), daemon=True)
    t2 = threading.Thread(target=_read, args=(proc.stderr,), daemon=True)
    t1.start(); t2.start()

def launch(name, cmd, cwd, colour, env=None):
    log(name, f"Starting: {' '.join(cmd)}")
    proc = subprocess.Popen(
        cmd, cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, **(env or {})}
    )
    processes.append(proc)
    stream(proc, name, colour)
    return proc

# ── Step 4: Graceful shutdown on Ctrl+C ──────────────────────────────────────
def shutdown(sig=None, frame=None):
    print()
    log("STOP", "Shutting down…", yellow)
    for p in processes:
        try:
            p.terminate()
        except Exception:
            pass
    for p in processes:
        try:
            p.wait(timeout=5)
        except Exception:
            p.kill()
    log("STOP", green("All processes stopped. Goodbye."), yellow)
    sys.exit(0)

signal.signal(signal.SIGINT,  shutdown)
signal.signal(signal.SIGTERM, shutdown)

# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    print()
    print(bold(cyan("  ╔══════════════════════════════╗")))
    print(bold(cyan("  ║   LitterWatch  —  Launcher   ║")))
    print(bold(cyan("  ╚══════════════════════════════╝")))
    print()

    # 1. Dirs
    setup_dirs()

    # 2. npm
    ensure_npm()

    # 3. Backend (uvicorn)
    uvicorn = shutil.which("uvicorn")
    if not uvicorn:
        # try running as a module
        uvicorn_cmd = [sys.executable, "-m", "uvicorn"]
    else:
        uvicorn_cmd = ["uvicorn"]

    backend = launch(
        "API",
        uvicorn_cmd + ["backend.main:app", "--host", "0.0.0.0", "--port", "8000"],
        cwd=ROOT,
        colour=lambda t: c(t, "94"),   # blue
    )

    # Give uvicorn a moment to bind before starting frontend
    time.sleep(1.5)

    if backend.poll() is not None:
        print(red("  [ERROR] Backend failed to start. Check logs above."))
        shutdown()

    # 4. Vite dev server
    npm = find_npm() or "npm.cmd"
    launch(
        "UI",
        [npm, "run", "dev", "--", "--host"],
        cwd=FRONTEND_DIR,
        colour=lambda t: c(t, "95"),   # magenta
    )

    # 5. Wait a moment then print the access URLs
    time.sleep(2)
    print()
    print(bold(green("  ✓ LitterWatch is running!")))
    print(f"    {bold('Dashboard →')} {cyan('http://localhost:5173')}")
    print(f"    {bold('API       →')} {cyan('http://localhost:8000')}")
    print()
    print(f"  {yellow('Press Ctrl+C to stop.')}")
    print()

    # 6. Keep alive, restart crashed processes
    while True:
        time.sleep(3)
        for p in list(processes):
            if p.poll() is not None:
                log("WARN", red(f"A process exited unexpectedly (PID {p.pid}). Shutting down."), yellow)
                shutdown()

if __name__ == "__main__":
    main()