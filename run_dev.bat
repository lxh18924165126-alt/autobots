@echo off
set PROJECT_ROOT=%~dp0
cd /d %PROJECT_ROOT%

if not exist ".venv\Scripts\activate.bat" (
  echo Missing .venv. Create it with: py -3.10 -m venv .venv
  exit /b 1
)

call .venv\Scripts\activate.bat
uvicorn app.main:app --host 0.0.0.0 --port 16498 --reload
