@echo off
rem Opens STELA. If it is already open, this brings its cockpit back.
cd /d "%~dp0"
if not exist "dist\v2\StelaSpatial.exe" (echo STELA is not built yet. Run setup.ps1 first. & pause & exit /b 1)
tasklist /fi "imagename eq Stela.exe" | find /i "Stela.exe" >nul && "dist\app\stela-cli.exe" quit >nul
start "" "dist\v2\StelaSpatial.exe"
