@echo off
cd /d %~dp0
if not exist .venv (
  where py >nul 2>nul && (py -3 -m venv .venv) || (python -m venv .venv)
  .venv\Scripts\python.exe -m pip install -r requirements.txt
)
.venv\Scripts\python.exe -m streamlit run app.py --server.address localhost
