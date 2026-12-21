#!/usr/bin/env bash
# Start News Remix (macOS / Linux). First run installs what it needs.
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi
.venv/bin/streamlit run app.py
