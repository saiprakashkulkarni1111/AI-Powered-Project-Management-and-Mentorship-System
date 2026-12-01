"""
One-Click Launcher for Reusable AI Scope Definition Agent.
Starts the server and automatically opens your web browser.
"""

import sys
import time
import webbrowser
import threading
import subprocess
from pathlib import Path

def open_browser():
    time.sleep(1.5)
    url = "http://localhost:8000"
    print(f"\n[+] Opening AI Scope Definition Agent in your browser: {url}")
    webbrowser.open(url)

def main():
    base_dir = Path(__file__).resolve().parent
    print("=" * 65)
    print("      REUSABLE AI SCOPE DEFINITION AGENT - ONE-CLICK LAUNCHER")
    print("=" * 65)
    print("[*] Starting backend & Pure HTML/CSS/JS frontend server on port 8000...")
    print("[*] Access URL: http://localhost:8000")
    print("[*] API Docs:   http://localhost:8000/docs")
    print("=" * 65)

    # Launch browser after a brief delay in a background thread
    threading.Thread(target=open_browser, daemon=True).start()

    # Run uvicorn server
    try:
        import uvicorn
        uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)
        
        
    except ImportError:
        print("[!] Uvicorn not found in current environment. Running with python executable...")
        subprocess.run([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"])

if __name__ == "__main__":
    main()
