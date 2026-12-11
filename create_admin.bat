@echo off
rem Pehla Super Admin (sab se bara user) banane ke liye. Sirf ek dafa chalayein.
title HRMS - Super Admin banayein
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Pehle start_server.bat ek dafa chalayein, phir yeh file.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" manage.py migrate --noinput
echo.
echo  Ab Super Admin ka username aur password likhein.
echo  (Password likhte waqt screen par kuch nazar nahi aayega, yeh theek hai.)
echo.
".venv\Scripts\python.exe" manage.py createsuperuser --email ""
pause
