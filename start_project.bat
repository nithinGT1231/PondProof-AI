@echo off
cd /d "%~dp0"
echo Starting PONDPROOF AI (Server + ESP32 COM Bridge)...
python -u backend/server.py --wired --com-port COM7
pause
