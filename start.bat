@echo off
REM Start script for AppDost Flask app (Windows)
IF NOT EXIST venv (
    python -m venv venv
)
call venv\Scripts\activate
pip install -r requirements.txt
python app.py
pause
