@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0" || exit /b 1
echo ============================================================
echo   BaDu Mall
echo ============================================================

where python >nul 2>nul
if errorlevel 1 (
    echo [LOI] Khong tim thay Python 3.11+ trong PATH. Hay cai Python truoc.
    pause
    exit /b 1
)
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if errorlevel 1 (
    echo [LOI] Can Python 3.11 tro len va Python phai chay duoc.
    pause
    exit /b 1
)

python -c "import fastapi, uvicorn, openpyxl, reportlab" >nul 2>nul
if errorlevel 1 (
    echo [1/3] Cai dat thu vien tu requirements.txt.
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [LOI] Cai dat thu vien that bai.
        pause
        exit /b 1
    )
) else (
    echo [1/3] Thu vien phu thuoc da san sang.
)

echo [2/3] Khoi chay Backend OOP + SQLite 3NF va kiem tra ket noi HTTP.
rem The Python section below runs the server in the foreground and checks
rem HTTP readiness in a daemon thread. No additional Python file is needed.
python -c "import sys; from pathlib import Path; p=Path(sys.argv[1]); exec(compile(p.read_text(encoding='utf-8').split('\n# --- PYTHON LAUNCHER ---\n', 1)[1], str(p), 'exec'))" "%~f0"
set "APP_EXIT=%errorlevel%"
if not "%APP_EXIT%"=="0" echo [LOI] Backend dung voi ma loi %APP_EXIT%.
pause
exit /b %APP_EXIT%

# --- PYTHON LAUNCHER ---
import json
import runpy
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve().parent
READY_TIMEOUT = 120
POLL_INTERVAL = 0.5

def get_server_url():
    settings = json.loads(
        (ROOT / "config" / "appsettings.json").read_text(encoding="utf-8")
    )["server"]
    host = settings["host"]
    port = int(settings["port"])
    # A wildcard bind address is not a browser destination.
    host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(host, host)
    url_host = f"[{host}]" if ":" in host and not host.startswith("[") else host
    return host, port, f"http://{url_host}:{port}/"

def wait_and_open(url, stopped):
    # Local HTTP checks must not go through a configured system proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + READY_TIMEOUT
    while not stopped.is_set() and time.monotonic() < deadline:
        try:
            with opener.open(url, timeout=2) as response:
                ready = response.status == 200
            if ready and not stopped.is_set():
                print(f"[3/3] Backend da san sang. Mo trinh duyet tai {url}", flush=True)
                try:
                    if not webbrowser.open(url):
                        print(f"[INFO] Hay mo thu cong: {url}", flush=True)
                except Exception as exc:
                    print(f"[CANH BAO] Khong mo duoc trinh duyet: {exc}", flush=True)
                    print(f"[INFO] Hay mo thu cong: {url}", flush=True)
                return
        except (OSError, ValueError):
            pass
        stopped.wait(POLL_INTERVAL)
    if not stopped.is_set():
        print(f"[CANH BAO] Backend chua san sang sau {READY_TIMEOUT} giay.", flush=True)
        print(f"[INFO] Kiem tra log. Khi backend san sang, mo: {url}", flush=True)

def main():
    host, port, url = get_server_url()
    try:
        with socket.create_connection((host, port), timeout=1):
            print(f"[LOI] Cong {port} dang duoc su dung. Kiem tra phien backend cu.", flush=True)
            print(f"[INFO] Neu BaDu Mall da chay, truy cap: {url}", flush=True)
            return 1
    except OSError:
        pass

    stopped = threading.Event()
    worker = threading.Thread(target=wait_and_open, args=(url, stopped), daemon=True)
    worker.start()
    try:
        # Run the original entrypoint in the main thread for normal Ctrl+C.
        runpy.run_path(str(ROOT / "run.py"), run_name="__main__")
        return 0
    except KeyboardInterrupt:
        return 0
    finally:
        stopped.set()

if __name__ == "__main__":
    sys.exit(main())
