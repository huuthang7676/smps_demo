@echo off
chcp 65001 >nul
title SPMS - He thong Quan ly Cang bien Thong minh
setlocal
set "ROOT=%~dp0"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"

if not exist "%ROOT%python\python.exe" (
    echo [LOI] Khong tim thay bo chay Python di dong tai: "%ROOT%python\python.exe"
    echo Vui long giai nen day du toan bo thu muc truoc khi chay!
    pause
    exit /b 1
)

"%ROOT%python\python.exe" -s "%ROOT%app\launcher.py"
if errorlevel 1 (
    echo.
    echo Ung dung dung lai do co loi. Vui long kiem tra thong bao phia tren.
    pause
)
endlocal
