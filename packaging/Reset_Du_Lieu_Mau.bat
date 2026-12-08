@echo off
chcp 65001 >nul
title SPMS - Khoi tao lai du lieu mau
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

echo ================================================================
echo   KHOI TAO LAI DU LIEU MAU (RESET DEMO DATA)
echo ================================================================
echo Thao tac nay se xoa du lieu lich hen, nhat ky cong, vi tri bai
echo hien tai va nap lai du lieu mau ban dau.
echo.
set /p "CONFIRM=Ban co chac chan muon tiep tuc? (Y/N): "
if /i not "%CONFIRM%"=="Y" (
    echo Da huy thao tac.
    pause
    exit /b 0
)

"%ROOT%python\python.exe" -s "%ROOT%app\manage.py" seed_data --reset
if errorlevel 1 (
    echo [LOI] Khoi tao lai du lieu mau that bai!
) else (
    echo.
    echo [HOAN TAT] Da khoi tao lai du lieu mau thanh cong!
)
pause
endlocal
