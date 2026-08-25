@echo off
REM ============================================================================
REM  Idea Garden - launch the Streamlit UI.
REM  Activates the venv, sets AWS profile/region, and starts the app.
REM
REM  Usage:
REM    ui.bat            (local JSON storage - simplest)
REM    ui.bat aws        (use DynamoDB storage - deploy the stack first)
REM
REM  Then open http://localhost:8501
REM ============================================================================
setlocal

set "REPO=%~dp0"
set "PY=%REPO%.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

if "%AWS_PROFILE%"=="" set "AWS_PROFILE=dev-user"
if "%AWS_REGION%"==""  set "AWS_REGION=us-west-2"

set "USE_DYNAMODB=false"
if /I "%~1"=="aws" set "USE_DYNAMODB=true"

chcp 65001 >nul
set "PYTHONIOENCODING=utf-8"

echo ==^> Starting Idea Garden UI (storage=%USE_DYNAMODB:true=DynamoDB%, profile=%AWS_PROFILE%)...
echo ==^> Open http://localhost:8501
"%PY%" -m streamlit run "%REPO%idea_garden\app.py"

endlocal
