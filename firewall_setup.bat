@echo off
rem ======================================================================
rem  HRMS: Windows Firewall rule - port 8000 sirf office network ke liye
rem  Is file par Right-click karein -> "Run as administrator"
rem ======================================================================
title HRMS - Firewall setup
net session >nul 2>&1
if errorlevel 1 (
    echo.
    echo  Yeh file "Run as administrator" se chalayein.
    echo  File par Right-click karein, phir "Run as administrator" chunein.
    echo.
    pause
    exit /b 1
)
set PORT=8000
if not "%~1"=="" set PORT=%~1

rem Purane HRMS rules hata dein, phir naya rule banayein
netsh advfirewall firewall delete rule name="HRMS (office network only)" >nul 2>&1
netsh advfirewall firewall add rule name="HRMS (office network only)" dir=in action=allow protocol=TCP localport=%PORT% remoteip=localsubnet profile=private,domain >nul
if errorlevel 1 (
    echo  Rule nahi ban saka. Screenshot le kar TechFlow Minds ko bhejein: 0345 323 1545
    pause
    exit /b 1
)

echo.
echo  Ho gaya. Port %PORT% ab sirf isi office network ke computers ke liye khula hai.
echo  Internet ya kisi aur network se yeh port band rahega.
echo.
echo  Zaroori: Network ki qisam "Private" honi chahiye:
echo  Settings ^> Network ^& Internet ^> (apna network) ^> Network profile: Private
echo.
pause
