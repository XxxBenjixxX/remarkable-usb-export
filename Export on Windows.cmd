@echo off
setlocal
where py.exe >nul 2>&1
if errorlevel 1 goto python
py -3 "%~dp0Export_reMarkable.py"
if errorlevel 1 goto help
exit /b 0

:python
where python.exe >nul 2>&1
if errorlevel 1 goto help
python "%~dp0Export_reMarkable.py"
if errorlevel 1 goto help
exit /b 0

:help
echo.
echo If Python is missing, install Python 3 with Tcl/Tk from https://www.python.org/downloads/
echo For tablet connection problems, see the troubleshooting section in README.md.
pause
exit /b 1
