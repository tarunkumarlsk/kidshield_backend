@echo off
echo =======================================================
echo          KidShield Backend - First Time Setup
echo =======================================================
echo.

echo [1/4] Checking Python installation...
python --version
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH! Please install Python 3.12+.
    pause
    exit /b
)

echo [2/4] Resetting Virtual Environment (venv)...
if exist "venv\" (
    echo Existing venv found. Deleting it to ensure a completely fresh setup...
    rmdir /s /q venv
)
echo Creating fresh venv...
python -m venv venv

echo [3/4] Activating venv and installing requirements...
call venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt

echo [4/4] Setting up Environment Variables (.env)...
if not exist ".env" (
    echo Copying .env.example to .env
    copy .env.example .env
    echo.
    echo =======================================================
    echo ACTION REQUIRED!
    echo I have created a .env file for you.
    echo Please open the .env file and change YOUR_POSTGRES_PASSWORD
    echo to the password you set when installing pgAdmin/PostgreSQL.
    echo.
    echo NOTE: Make sure you created a database named 'kidshield' in pgAdmin!
    echo.
    echo After saving the .env file with your password, run this script again!
    echo =======================================================
    pause
    exit /b
)

echo.
echo Running Database Migrations (Syncing with pgAdmin 4)...
python manage.py makemigrations api
python manage.py migrate

echo.
echo =======================================================
echo 🎉 SETUP AND SYNC COMPLETE!
echo All Django tables have been created inside pgAdmin.
echo You can now run 2_START_SERVER.bat
echo =======================================================
pause
