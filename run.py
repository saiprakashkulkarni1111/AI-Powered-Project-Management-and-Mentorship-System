"""
One-Click Launcher for Reusable AI Scope Definition Agent.
Starts the backend server (which also serves the Pure HTML/CSS/JS frontend)
and automatically opens your default web browser.
"""

import os
import sys
import time
import webbrowser
import threading
import subprocess
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def ensure_dependencies():
    try:
        import fastapi  # noqa: F401
        import uvicorn  # noqa: F401
        import pymongo  # noqa: F401
    except ImportError:
        print("[*] Installing required Python packages from backend/requirements.txt ...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", str(BACKEND_DIR / "requirements.txt")])


def open_browser():
    time.sleep(1.5)
    url = "http://localhost:8000"
    print(f"\n[+] Opening AI Scope Definition Agent in your browser: {url}")
    webbrowser.open(url)


def main():
    ensure_dependencies()
    os.chdir(BACKEND_DIR)
    print("=" * 65)
    print("      REUSABLE AI SCOPE DEFINITION AGENT - QUICK START")
    print("=" * 65)
    print("[*] Backend Folder  :", BACKEND_DIR)
    print("[*] Frontend Folder :", ROOT_DIR / "frontend")
    print("[*] Config (.env)   :", ROOT_DIR / ".env")
    print("[*] Web App URL     : http://localhost:8000")
    print("[*] API Docs URL    : http://localhost:8000/docs")
    print("=" * 65)

    threading.Thread(target=open_browser, daemon=True).start()

    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)


if __name__ == "__main__":
    main()
