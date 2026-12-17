@echo off
cd /d "%~dp0"
echo ========================================================
echo   Phishing Shield v2.0 - One-Click Launcher
echo ========================================================
echo.
if not exist ".venv\Scripts\python.exe" (
  echo [Setup] First run detected - creating .venv and installing packages...
  where uv >nul 2>nul
  if %errorlevel%==0 (
    uv venv .venv --python 3.12
    uv pip install --python .venv\Scripts\python.exe -r requirements.txt
  ) else (
    python -m venv .venv
    .venv\Scripts\pip.exe install -r requirements.txt
  )
  if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Python environment setup failed. Please install Python 3.10-3.12.
    pause
    exit /b 1
  )
)
echo [1/2] Starting FastAPI ML Engine on http://127.0.0.1:8765 ...
start "Phishing Shield - FastAPI ML Engine" /D "%~dp0" cmd /k .venv\Scripts\python.exe -m uvicorn api.server:app --host 127.0.0.1 --port 8765
timeout /t 2 /nobreak >nul
echo [2/2] Starting Streamlit Dashboard on http://localhost:8501 ...
start "Phishing Shield - Streamlit Dashboard" /D "%~dp0" cmd /k .venv\Scripts\python.exe -m streamlit run app/streamlit_app.py
echo.
echo [OK] Both servers launched in new windows!
echo  - FastAPI ML API : http://127.0.0.1:8765/health
echo  - Streamlit Web  : http://localhost:8501
echo  - Chrome Ext Dir : %~dp0extension
echo.
pause
