@echo off
cd /d "%~dp0"
set "UV_PROJECT_ENVIRONMENT=%USERPROFILE%\.shauryafall\venv"
uv sync --no-dev --quiet
if errorlevel 1 (
  echo Could not set up. Install uv first: winget install astral-sh.uv
  pause
  exit /b 1
)
start "" "%USERPROFILE%\.shauryafall\venv\Scripts\pythonw.exe" -m shauryafall
