@echo off
setlocal
cd /d "%~dp0"
title Dragon Warriors - Dragon 2 benchmark
if defined LAB_PYTHON goto run
if exist "%USERPROFILE%\.pyenv\pyenv-win\versions\3.12.3\python.exe" (
  set "LAB_PYTHON=%USERPROFILE%\.pyenv\pyenv-win\versions\3.12.3\python.exe"
  goto run
)
where py.exe >nul 2>nul
if errorlevel 1 goto fallback
py.exe -3 -B -u "%~dp0i7_bench.py" --dragon-2 --setup-ssh --open
goto done
:fallback
set "LAB_PYTHON=python.exe"
:run
"%LAB_PYTHON%" -B -u "%~dp0i7_bench.py" --dragon-2 --setup-ssh --open
:done
if errorlevel 1 (
  echo.
  echo One or more checks failed. See the report or messages above.
  pause
  exit /b 1
)
exit /b 0
