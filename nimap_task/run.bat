@echo off
echo =========================================
echo Financial Document Management System Setup
echo =========================================

echo.
echo Installing dependencies...
pip install -r requirements.txt

echo.
if not exist ".env" (
    echo Creating .env file from .env.example...
    copy .env.example .env
    echo IMPORTANT: Please update the GEMINI_API_KEY in the .env file.
) else (
    echo .env file already exists.
)

echo.
echo Starting the FastAPI application...
echo Swagger UI will be available at: http://127.0.0.1:8000/docs
echo.
uvicorn app.main:app --reload
