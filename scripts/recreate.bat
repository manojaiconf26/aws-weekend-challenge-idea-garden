@echo off
REM ============================================================================
REM  Idea Garden - delete then re-provision the stack in one command.
REM
REM  Usage:
REM    scripts\recreate.bat
REM    scripts\recreate.bat us-west-2 idea-garden IdeaGarden dev-user
REM
REM  Args (all optional, positional):
REM    %1 Region       (default us-west-2)
REM    %2 StackName    (default idea-garden)
REM    %3 ProjectName  (default IdeaGarden)
REM    %4 Profile      (default dev-user)
REM ============================================================================
setlocal

set "REGION=%~1"
if "%REGION%"=="" set "REGION=us-west-2"
set "STACK=%~2"
if "%STACK%"=="" set "STACK=idea-garden"
set "PROJECT=%~3"
if "%PROJECT%"=="" set "PROJECT=IdeaGarden"
set "PROFILE=%~4"
if "%PROFILE%"=="" set "PROFILE=dev-user"

call "%~dp0teardown.bat" %REGION% %STACK% %PROFILE%
if errorlevel 1 exit /b 1

call "%~dp0deploy.bat" %REGION% %STACK% %PROJECT% %PROFILE%
if errorlevel 1 exit /b 1

echo ==^> Recreate complete.
endlocal
