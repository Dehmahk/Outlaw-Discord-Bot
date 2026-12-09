@echo off
rem Starts OutlawBot in the tray (no window). Double-click this file.
cd /d "%~dp0"
set "PYW=C:\Users\vinny\AppData\Local\Python\pythoncore-3.14-64\pythonw.exe"
if exist "%PYW%" (
    start "" "%PYW%" tray_launcher.pyw
) else (
    start "" pyw tray_launcher.pyw
)
