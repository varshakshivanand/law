"""
AEGIS LAW - Persistent Server Runner
Keeps the Uvicorn application server running with automatic restart.
"""
import subprocess
import sys
import time

def main():
    python_exe = sys.executable
    cmd = [python_exe, "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", "8000"]
    print(f"[AEGIS LAW] Starting server at http://127.0.0.1:8000 using: {python_exe}")
    
    while True:
        try:
            proc = subprocess.Popen(cmd)
            proc.wait()
            if proc.returncode == 0:
                print("[AEGIS LAW] Server exited cleanly.")
                break
            print(f"[AEGIS LAW] Server stopped with exit code {proc.returncode}. Auto-restarting in 2 seconds...")
            time.sleep(2)
        except KeyboardInterrupt:
            print("\n[AEGIS LAW] Shutting down server gracefully...")
            if proc:
                proc.terminate()
            break
        except Exception as err:
            print(f"[AEGIS LAW] Error: {err}. Restarting in 3 seconds...")
            time.sleep(3)

if __name__ == "__main__":
    main()
