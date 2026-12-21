@echo off
setlocal
if defined LAB_PYTHON goto run
if exist "%USERPROFILE%\.pyenv\pyenv-win\versions\3.12.3\python.exe" (
  set "LAB_PYTHON=%USERPROFILE%\.pyenv\pyenv-win\versions\3.12.3\python.exe"
  goto run
)
where py.exe >nul 2>nul
if not errorlevel 1 (
  py.exe -3 "%~dp0lab.py" %*
  exit /b
)
set "LAB_PYTHON=python"
:run
"%LAB_PYTHON%" "%~dp0lab.py" %*
exit /b %errorlevel%
