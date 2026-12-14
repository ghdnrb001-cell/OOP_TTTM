@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ============================================================
echo   BaDu Mall Management System V9.5 - Clean-Room Launcher
echo ============================================================
where python >nul 2>nul
if errorlevel 1 (
    echo [LOI] Khong tim thay Python 3.11+ trong PATH. Hay cai Python truoc.
    pause
    exit /b 1
)
python -c "import fastapi, uvicorn, openpyxl, reportlab" >nul 2>nul
if errorlevel 1 (
    echo [1/3] Dang cai dat thu vien tu requirements.txt...
    pip install -r requirements.txt
    if errorlevel 1 (
        echo [LOI] Cai dat thu vien that bai.
        pause
        exit /b 1
    )
) else (
    echo [1/3] Thu vien phu thuoc da san sang.
)
echo [2/3] Mo trinh duyet tai http://127.0.0.1:8000 sau 2 giay...
start "" cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8000"
echo [3/3] Khoi chay Backend OOP + SQLite 3NF...
python run.py
pause
