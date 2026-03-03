@echo off
title JARVIS Installer
echo.
echo  =============================================
echo   J.A.R.V.I.S  --  Installer
echo   Just A Rather Very Intelligent System
echo  =============================================
echo.

:: ── Check Python ──────────────────────────────────────────────
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found. Install Python 3.10+ from python.org
    pause & exit /b 1
)

:: ── Install packages ──────────────────────────────────────────
echo [1/3] Installing Python packages...
pip install vosk sounddevice pyttsx3 anthropic pyautogui pystray pillow numpy requests pycaw comtypes --quiet
if errorlevel 1 (
    echo [WARN] Some packages may have failed. Continuing...
)
echo       Done.
echo.

:: ── Check for Vosk model ──────────────────────────────────────
echo [2/3] Checking Vosk speech model...
if exist "%~dp0vosk-model\" (
    echo       Model already present.
) else (
    echo       Model not found -- it will auto-download on first launch (~50 MB).
)
echo.

:: ── Add API key reminder ──────────────────────────────────────
echo [3/3] Configuration...
if not exist "%~dp0jarvis_config.json" (
    echo       Config file will be created on first run.
)
echo       IMPORTANT: Edit jarvis_config.json and add your Anthropic API key.
echo       Get one free at: https://console.anthropic.com
echo.

:: ── Autostart shortcut ────────────────────────────────────────
set PYTHONW=
for /f "delims=" %%i in ('where pythonw.exe 2^>nul') do set PYTHONW=%%i

if not "%PYTHONW%"=="" (
    set STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup
    set SHORTCUT=%STARTUP%\JARVIS.lnk
    set SCRIPT=%~dp0jarvis_tray.py

    set VBSTMP=%TEMP%\jarvis_shortcut.vbs
    (
    echo Set ws = CreateObject^("WScript.Shell"^)
    echo Set sc = ws.CreateShortcut^("%SHORTCUT%"^)
    echo sc.TargetPath = "%PYTHONW%"
    echo sc.Arguments = """%SCRIPT%"""
    echo sc.WorkingDirectory = "%~dp0"
    echo sc.WindowStyle = 7
    echo sc.Description = "JARVIS AI Assistant"
    echo sc.Save
    ) > "%VBSTMP%"
    cscript //nologo "%VBSTMP%"
    del "%VBSTMP%"
    echo [OK] Added JARVIS to Windows startup.
) else (
    echo [SKIP] pythonw.exe not found, skipping autostart.
)

echo.
echo  =============================================
echo   Installation complete!
echo.
echo   Next steps:
echo   1. Edit jarvis_config.json -- add Anthropic API key
echo   2. Run JARVIS now:
echo        pythonw "%~dp0jarvis_tray.py"
echo   3. Say "Hey Jarvis" to activate
echo.
echo   Voice commands examples:
echo     "Hey Jarvis, open Notepad"
echo     "Hey Jarvis, search for the weather"
echo     "Hey Jarvis, set volume to 50"
echo     "Hey Jarvis, take a screenshot"
echo     "Hey Jarvis, what time is it"
echo     "Hey Jarvis, lock my computer"
echo  =============================================
echo.
pause
