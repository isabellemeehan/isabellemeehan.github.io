@echo off
rem Start News Remix (Windows). First run installs what it needs.
cd /d "%~dp0"
if not exist .venv (
  py -3 -m venv .venv
  .venv\Scripts\pip install -q -r requirements.txt
)
.venv\Scripts\streamlit run app.py
