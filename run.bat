@echo off
cd /d "%~dp0"
 python -m pip install -r requirements.txt
if errorlevel 1 (echo Could not install Flask. Check that Python is installed and added to PATH. & pause & exit /b 1)
echo Getting real train photos (first time only)...
python get_photos.py
start "" http://127.0.0.1:5000
python app.py
pause
