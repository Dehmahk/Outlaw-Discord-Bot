@echo off
title OutlawBot (auto-restart)
cd /d "%~dp0"
:start
echo [%date% %time%] Starting OutlawBot...
python bot.py
echo [%date% %time%] OutlawBot stopped. Restarting in 10 seconds. Close this window to stop it for good.
timeout /t 10 /nobreak >nul
goto start
