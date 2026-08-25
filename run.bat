@echo off
REM ============================================================================
REM  Idea Garden - run the deterministic agent demo (CLI).
REM  Activates the venv, sets AWS profile/region, and runs the before/after demo.
REM
REM  Usage:
REM    run.bat            (full run - calls Bedrock)
REM    run.bat --dry-run  (offline: shows garden state, no model call)
REM
REM  Override profile/region by setting them before calling, e.g.:
REM    set AWS_PROFILE=dev-user & set AWS_REGION=us-west-2 & run.bat
REM ============================================================================
setlocal

set "REPO=%~dp0"
set "PY=%REPO%.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

if "%AWS_PROFILE%"=="" set "AWS_PROFILE=dev-user"
if "%AWS_REGION%"==""  set "AWS_REGION=us-west-2"
REM Ensure emojis render in cmd.exe (UTF-8 code page).
chcp 65001 >nul
set "PYTHONIOENCODING=utf-8"

echo ==^> Running Idea Garden demo (profile=%AWS_PROFILE%, region=%AWS_REGION%)...
"%PY%" -m idea_garden.demo %*

endlocal
