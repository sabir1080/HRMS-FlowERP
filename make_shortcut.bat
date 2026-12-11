@echo off
rem Desktop par "HRMS" ka shortcut banata hai. Sirf ek dafa chalayein.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$s = (New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop') + '\HRMS.lnk');" ^
  "$s.TargetPath = '%~dp0start_server.bat';" ^
  "$s.WorkingDirectory = '%~dp0';" ^
  "$s.IconLocation = '%~dp0static\img\hrms.ico';" ^
  "$s.WindowStyle = 7;" ^
  "$s.Description = 'Police-15, Calling Center - HRMS';" ^
  "$s.Save()"
if errorlevel 1 (
    echo  Shortcut nahi ban saka. TechFlow Minds se rabta karein: 0345 323 1545
) else (
    echo  Ho gaya. Desktop par "HRMS" ka shortcut ban gaya hai.
)
pause
