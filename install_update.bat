@echo off
rem ======================================================================
rem  PRODUCTION computer par chalayein.
rem  1. HRMS-update-....zip isi folder mein rakhein.
rem  2. HRMS ki kaali window band karein.
rem  3. Yeh file chalayein.
rem  Pehle backup banta hai, phir naya code lagta hai. data folder aur .env ko haath nahi lagta.
rem ======================================================================
title HRMS - Update install
rem Run from a temporary copy, so this file can itself be replaced by the update safely.
if /i not "%~1"=="--from-temp" (
    copy /y "%~f0" "%TEMP%\hrms_install_update.bat" >nul
    call "%TEMP%\hrms_install_update.bat" --from-temp "%~dp0."
    exit /b
)
cd /d "%~2"
set "ZIP="
for /f "delims=" %%f in ('dir /b /o-d "HRMS-update-*.zip" 2^>nul') do if not defined ZIP set "ZIP=%%f"
if not defined ZIP (
    echo  Is folder mein HRMS-update-....zip file nahi mili. Pehle USB se copy karein.
    pause
    exit /b 1
)
echo.
echo  Update file: %ZIP%
echo  Pehle HRMS ki kaali window band kar dein, phir koi bhi button dabayein.
pause >nul

if exist ".venv\Scripts\python.exe" (
    echo  1/4  Backup ban raha hai...
    ".venv\Scripts\python.exe" manage.py backup
    if errorlevel 1 (
        echo  Backup nahi bana, is liye update rok diya gaya. Kuch nahi badla.
        pause
        exit /b 1
    )
)

echo  2/4  Naya code lag raha hai...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath '%ZIP%' -DestinationPath '.' -Force"
if errorlevel 1 (
    echo  Zip nahi khul saki. Backup "backups" folder mein mehfooz hai.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo  3/4  Pehli dafa setup...
    python -m venv .venv
)
echo  3/4  Zaroori cheezen check ho rahi hain...
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
echo  4/4  Database update ho raha hai...
".venv\Scripts\python.exe" manage.py migrate --noinput
if errorlevel 1 (
    echo  Database update mein masla aaya. Screenshot TechFlow Minds ko bhejein: 0345 323 1545
    pause
    exit /b 1
)

if not exist "updates_done" mkdir "updates_done"
move /y "%ZIP%" "updates_done\" >nul
echo.
echo  Update mukammal. Ab Desktop par HRMS ka shortcut chalayein.
echo.
pause
