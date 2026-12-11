@echo off
rem ======================================================================
rem  DEVELOPMENT computer par chalayein.
rem  Naye code ki ek zip banata hai (HRMS-update-....zip) jo USB se
rem  production computer par le ja kar install_update.bat se lagani hai.
rem  Is zip mein koi data nahi hota (data folder, .env, backups shamil nahi).
rem ======================================================================
title HRMS - Update zip banayein
cd /d "%~dp0"
git --version >nul 2>&1
if errorlevel 1 (
    echo  Git nahi mila. Yeh file sirf development computer par chalti hai.
    pause
    exit /b 1
)
git status --porcelain | findstr . >nul && (
    echo.
    echo  Dhyan dein: kuch tabdeeliyan abhi commit nahi huin. Zip mein sirf commit shuda code jayega.
    echo.
)
for /f %%d in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmm"') do set STAMP=%%d
set OUT=HRMS-update-%STAMP%.zip
git archive --format=zip -o "%OUT%" HEAD
if errorlevel 1 (
    echo  Zip nahi ban saki.
    pause
    exit /b 1
)
echo.
echo  Ho gaya: %OUT%
echo  Yeh file USB mein copy karein aur production computer ke HRMS folder mein rakh dein.
echo  Phir wahan install_update.bat chalayein.
echo.
pause
