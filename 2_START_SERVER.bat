@echo off
echo =======================================================
echo          KidShield Backend - Connection Check
echo =======================================================
echo.

if not exist "venv\" (
    echo [ERROR] Virtual environment 'venv\' not found!
    echo Please run 1_SETUP_AND_MIGRATE.bat first to set up the project.
    pause
    exit /b
)

echo Activating virtual environment...
call venv\Scripts\activate

echo.
echo Checking Database Connection to pgAdmin (kidshield)...

:: Run a python one-liner to attempt a connection to the PostgreSQL database
python -c "import os, sys; import django; os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kidshield.settings'); django.setup(); from django.db import connection; connection.ensure_connection(); print('\n============================================='); print(' [SUCCESS] Connected securely to PostgreSQL!'); print('=============================================')"
if errorlevel 1 (
    echo.
    echo =======================================================
    echo [ERROR] DATABASE CONNECTION FAILED!
    echo.
    echo Troubleshooting Steps:
    echo 1. Ensure PostgreSQL is installed and running on this PC.
    echo 2. Ensure you have created a database named 'kidshield' in pgAdmin 4.
    echo 3. Ensure the password in your .env file matches your pgAdmin password.
    echo =======================================================
    pause
    exit /b
)

echo.
echo Starting Django Server on 0.0.0.0:8000 (Available to entire network)...
echo NOTE: Ensure the KidShield web and mobile apps are configured to this PC's IP address.
echo.
python manage.py runserver 0.0.0.0:8000

pause
