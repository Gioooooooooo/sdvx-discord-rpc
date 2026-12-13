@echo off
echo YuanCon / official SOUND VOLTEX EXCEED GEAR input diagnostics
echo.
echo Rotate both knobs clockwise and counterclockwise while the test runs.
echo Do not move your ordinary PC mouse during the test.
echo.
cd /d "%~dp0"
"%~dp0.venv\Scripts\python.exe" "%~dp0diagnose_yuancon.py"
pause
