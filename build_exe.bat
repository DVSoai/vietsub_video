@echo off
REM Đóng gói thành SubtitleTranslator.exe (chạy trên Windows, cần Python 3.10+)
setlocal
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
if not exist build mkdir build || exit /b 1
set "VIETSUB_BUILD_LOG=%CD%\build\SubtitleTranslator-build.log"
powershell -NoProfile -Command "& cmd.exe /d /c 'python -m pip install -r requirements.txt pyinstaller 2>&1' | Tee-Object -FilePath $env:VIETSUB_BUILD_LOG; exit $LASTEXITCODE"
if errorlevel 1 goto :failed
powershell -NoProfile -Command "& cmd.exe /d /c 'python -m PyInstaller --noconfirm --onefile --windowed --name SubtitleTranslator --collect-binaries imageio_ffmpeg --collect-data imageio_ffmpeg main.py 2>&1' | Tee-Object -FilePath $env:VIETSUB_BUILD_LOG -Append; exit $LASTEXITCODE"
if errorlevel 1 goto :failed
echo.
echo Xong! File exe nam o thu muc dist\SubtitleTranslator.exe
echo Log: "%VIETSUB_BUILD_LOG%"
pause
exit /b 0

:failed
set "VIETSUB_BUILD_EXIT=%ERRORLEVEL%"
echo.
echo Build that bai. 40 dong cuoi:
powershell -NoProfile -Command "Get-Content -LiteralPath $env:VIETSUB_BUILD_LOG -Tail 40"
echo Log day du: "%VIETSUB_BUILD_LOG%"
pause
exit /b %VIETSUB_BUILD_EXIT%
