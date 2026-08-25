@echo off
REM ============================================================================
REM  Idea Garden - ONE-CLICK deploy of the ENTIRE stack:
REM  DynamoDB + IAM + the Streamlit UI running on EC2.
REM
REM  Builds and pushes the UI container to ECR, provisions everything via
REM  CloudFormation, loads seeds, and prints the live app URL.
REM  Counterpart to scripts\teardown.bat (which deletes everything).
REM
REM  Usage:
REM    scripts\deploy_all.bat
REM    scripts\deploy_all.bat us-west-2 dev-user               (open to internet)
REM    scripts\deploy_all.bat us-west-2 dev-user myip           (restrict UI to your IP)
REM
REM  Args (all optional, positional):
REM    %1 Region      (default us-west-2)
REM    %2 Profile     (default dev-user)
REM    %3 IngressMode "myip" to restrict UI ingress to your public IP; anything
REM                   else (or empty) leaves it open (0.0.0.0/0).
REM ============================================================================
setlocal enabledelayedexpansion

set "REGION=%~1"
if "%REGION%"=="" set "REGION=us-west-2"
set "PROFILE=%~2"
if "%PROFILE%"=="" set "PROFILE=dev-user"
set "INGRESS_MODE=%~3"

set "STACK=idea-garden"
set "PROJECT=IdeaGarden"
set "ECR_REPO=idea-garden-ui"
set "PLATFORM=linux/amd64"
set "INSTANCE_TYPE=t3.small"

set "PROFILE_ARG=--profile %PROFILE%"
if "%PROFILE%"=="-" set "PROFILE_ARG="

set "REPO=%~dp0.."

echo ===============================================================
echo  Idea Garden - one-click deploy ^(DynamoDB + IAM + EC2 UI^)
echo ===============================================================

REM --------------------------------------------------------------------------
echo.
echo [1/7] Preflight: verifying AWS credentials and Docker...
for /f "usebackq delims=" %%A in (`aws sts get-caller-identity %PROFILE_ARG% --query "Account" --output text 2^>nul`) do set "ACCT=%%A"
if "%ACCT%"=="" (
    echo ERROR: AWS credentials not valid for profile "%PROFILE%". Refresh creds and retry.
    exit /b 1
)
echo       AWS account: %ACCT%  ^(region: %REGION%, profile: %PROFILE%^)
docker info >nul 2>&1
if errorlevel 1 (
    echo ERROR: Docker is not running on THIS machine, and it is required here.
    echo        The Streamlit UI runs on EC2, but its container image must be BUILT
    echo        locally and pushed to ECR first ^(the EC2 instance then pulls that image
    echo        on boot^). So local Docker is needed at deploy time, not on the server.
    echo        Fix: start Docker Desktop, wait until it reports running, then re-run.
    echo        Verify with: docker info
    exit /b 1
)
echo       Docker is running.

set "ECR_HOST=%ACCT%.dkr.ecr.%REGION%.amazonaws.com"
set "IMAGE_URI=%ECR_HOST%/%ECR_REPO%:latest"

REM --------------------------------------------------------------------------
echo.
echo [2/7] Creating ^(or reusing^) ECR repository "%ECR_REPO%"...
aws ecr describe-repositories --repository-names %ECR_REPO% --region %REGION% %PROFILE_ARG% >nul 2>&1
if errorlevel 1 (
    aws ecr create-repository --repository-name %ECR_REPO% --region %REGION% %PROFILE_ARG% >nul
    if errorlevel 1 ( echo ERROR: Failed to create ECR repository. & exit /b 1 )
    echo       Repository created: %ECR_HOST%/%ECR_REPO%
) else (
    echo       Repository already exists.
)

REM --------------------------------------------------------------------------
echo.
echo [3/7] Logging Docker in to ECR...
for /f "usebackq delims=" %%P in (`aws ecr get-login-password --region %REGION% %PROFILE_ARG%`) do set "ECR_PW=%%P"
if "%ECR_PW%"=="" ( echo ERROR: Failed to get ECR login password. & exit /b 1 )
echo %ECR_PW% | docker login --username AWS --password-stdin %ECR_HOST% >nul 2>&1
if errorlevel 1 ( echo ERROR: docker login to ECR failed. & exit /b 1 )
echo       Authenticated to %ECR_HOST%

REM --------------------------------------------------------------------------
echo.
echo [4/7] Building the Streamlit UI image ^(platform: %PLATFORM%^)...
docker build --platform %PLATFORM% -t "%ECR_REPO%:latest" "%REPO%"
if errorlevel 1 ( echo ERROR: docker build failed. & exit /b 1 )
echo       Image built: %ECR_REPO%:latest

REM --------------------------------------------------------------------------
echo.
echo [5/7] Tagging and pushing image to ECR...
docker tag "%ECR_REPO%:latest" "%IMAGE_URI%"
docker push "%IMAGE_URI%"
if errorlevel 1 ( echo ERROR: docker push failed. & exit /b 1 )
echo       Pushed: %IMAGE_URI%

REM --------------------------------------------------------------------------
echo.
echo [6/7] Deploying CloudFormation stack with EC2 hosting + loading seeds...
set "CIDR=0.0.0.0/0"
if /I "%INGRESS_MODE%"=="myip" (
    for /f "usebackq delims=" %%I in (`powershell -NoProfile -Command "(Invoke-RestMethod https://checkip.amazonaws.com).Trim()"`) do set "MYIP=%%I"
    if not "!MYIP!"=="" set "CIDR=!MYIP!/32"
    echo       Restricting UI ingress to your IP: !CIDR!
) else (
    echo       UI ingress CIDR: %CIDR%  ^(pass "myip" as arg 3 to lock down^)
)

call "%~dp0deploy.bat" %REGION% %STACK% %PROJECT% %PROFILE% false - "%IMAGE_URI%" "!CIDR!" %INSTANCE_TYPE%
if errorlevel 1 ( echo ERROR: Stack deploy failed. & exit /b 1 )
echo       Stack deployed.

REM --------------------------------------------------------------------------
echo.
echo [7/7] Fetching the app URL...
for /f "usebackq delims=" %%U in (`aws cloudformation describe-stacks --stack-name %STACK% --region %REGION% %PROFILE_ARG% --query "Stacks[0].Outputs[?OutputKey=='AppUrl'].OutputValue" --output text`) do set "APP_URL=%%U"

echo.
echo ===============================================================
echo  Deploy complete.
echo    App URL : %APP_URL%
echo    Note    : allow ~2-3 min for the instance to pull the image
echo              and start Streamlit before the URL responds.
echo    Teardown: scripts\teardown.bat %REGION% %STACK% %PROFILE%
echo ===============================================================
endlocal
