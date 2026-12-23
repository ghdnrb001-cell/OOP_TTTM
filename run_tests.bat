@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0" || exit /b 1
echo ============================================================
echo   BaDu Mall V9.5 - Automated Test Suite (47 Tests)
echo ============================================================
where python >nul 2>nul
if errorlevel 1 (
    echo [LOI] Khong tim thay Python 3.11+ trong PATH.
    pause
    exit /b 1
)
python run_tests.py
set "TEST_EXIT=%errorlevel%"
echo.
if "%TEST_EXIT%"=="0" (
    echo [OK] Tat ca kiem thu PASS 100%%!
) else (
    echo [LOI] Co ca kiem thu that bai (ma loi %TEST_EXIT%).
)
pause
exit /b %TEST_EXIT%
