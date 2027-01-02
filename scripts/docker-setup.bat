@echo off
REM TaleWeaver Docker Setup (double-click starter). The work is done in docker-setup.ps1,
REM so there is only one Windows version of it to maintain.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0docker-setup.ps1"
set EXIT_CODE=%ERRORLEVEL%
pause
exit /b %EXIT_CODE%
