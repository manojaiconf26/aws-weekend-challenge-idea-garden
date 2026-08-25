@echo off
REM ============================================================================
REM  Idea Garden - deploy (create-or-update) the CloudFormation stack + seeds.
REM  Idempotent and safe to re-run.
REM
REM  Usage:
REM    scripts\deploy.bat
REM    scripts\deploy.bat us-west-2 idea-garden IdeaGarden dev-user
REM    scripts\deploy.bat us-west-2 idea-garden IdeaGarden dev-user true <ecr-image-uri>
REM
REM  Args (all optional, positional):
REM    %1 Region                 (default us-west-2)
REM    %2 StackName              (default idea-garden)
REM    %3 ProjectName            (default IdeaGarden)
REM    %4 Profile                (default dev-user)
REM    %5 DeployAgentCoreRuntime (default false)
REM    %6 AgentRuntimeImageUri   (required when %5=true; ECR image URI)
REM    %7 ContainerImage         (UI image URI; when set, EC2 hosting is enabled)
REM    %8 AllowedIngressCidr     (UI ingress CIDR; default template value if empty)
REM    %9 InstanceType           (EC2 instance type; default template value if empty)
REM ============================================================================
setlocal enabledelayedexpansion

set "REGION=%~1"
if "%REGION%"=="" set "REGION=us-west-2"
set "STACK=%~2"
if "%STACK%"=="" set "STACK=idea-garden"
set "PROJECT=%~3"
if "%PROJECT%"=="" set "PROJECT=IdeaGarden"
set "PROFILE=%~4"
if "%PROFILE%"=="" set "PROFILE=dev-user"
set "DEPLOY_AGENTCORE=%~5"
if "%DEPLOY_AGENTCORE%"=="" set "DEPLOY_AGENTCORE=false"
set "AGENT_IMAGE=%~6"
if "%AGENT_IMAGE%"=="-" set "AGENT_IMAGE="
set "UI_IMAGE=%~7"
if "%UI_IMAGE%"=="-" set "UI_IMAGE="
set "INGRESS_CIDR=%~8"
if "%INGRESS_CIDR%"=="-" set "INGRESS_CIDR="
set "INSTANCE_TYPE=%~9"
if "%INSTANCE_TYPE%"=="-" set "INSTANCE_TYPE="

REM EC2 hosting is enabled whenever a UI ContainerImage is provided.
set "DEPLOY_HOSTING=false"
if not "%UI_IMAGE%"=="" set "DEPLOY_HOSTING=true"

set "PROFILE_ARG=--profile %PROFILE%"
if "%PROFILE%"=="-" set "PROFILE_ARG="

REM Resolve repo root (parent of this scripts\ dir) and python.
set "REPO=%~dp0.."
set "PY=%REPO%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
set "TEMPLATE=%REPO%\infra\idea-garden.yaml"

echo ==^> Checking existing stack state...
for /f "usebackq delims=" %%S in (`aws cloudformation describe-stacks --stack-name %STACK% --region %REGION% %PROFILE_ARG% --query "Stacks[0].StackStatus" --output text 2^>nul`) do set "STATUS=%%S"

if "%STATUS%"=="ROLLBACK_COMPLETE" (
    echo ==^> Stack in ROLLBACK_COMPLETE ^(unrecoverable^); deleting before redeploy...
    aws cloudformation delete-stack --stack-name %STACK% --region %REGION% %PROFILE_ARG%
    aws cloudformation wait stack-delete-complete --stack-name %STACK% --region %REGION% %PROFILE_ARG%
)

echo ==^> Deploying stack "%STACK%" in %REGION% ...
set "OVERRIDES=ProjectName=%PROJECT% DeployHosting=%DEPLOY_HOSTING% DeployAgentCoreRuntime=%DEPLOY_AGENTCORE%"
if not "%AGENT_IMAGE%"=="" set "OVERRIDES=!OVERRIDES! AgentRuntimeImageUri=%AGENT_IMAGE%"
if not "%UI_IMAGE%"=="" set "OVERRIDES=!OVERRIDES! ContainerImage=%UI_IMAGE%"
if not "%INGRESS_CIDR%"=="" set "OVERRIDES=!OVERRIDES! AllowedIngressCidr=%INGRESS_CIDR%"
if not "%INSTANCE_TYPE%"=="" set "OVERRIDES=!OVERRIDES! InstanceType=%INSTANCE_TYPE%"
aws cloudformation deploy ^
    --stack-name %STACK% ^
    --template-file "%TEMPLATE%" ^
    --region %REGION% ^
    --capabilities CAPABILITY_NAMED_IAM ^
    --parameter-overrides !OVERRIDES! %PROFILE_ARG%
if errorlevel 1 (
    echo ERROR: CloudFormation deploy failed.
    exit /b 1
)

echo ==^> Loading canonical seeds into DynamoDB...
"%PY%" -m idea_garden.load_seeds --table %PROJECT%-Seeds --region %REGION% --profile %PROFILE%
if errorlevel 1 (
    echo ERROR: Seed load failed.
    exit /b 1
)

REM ---------------------------------------------------------------------------
REM  MMDSv2 is REQUIRED for all AgentCore runtimes since 2026-06-30. The
REM  CloudFormation resource (AWS::BedrockAgentCore::Runtime) does NOT expose a
REM  MetadataConfiguration property, so we enable it out-of-band via the
REM  control-plane API. update-agent-runtime requires the full artifact + role-arn
REM  (not just id + metadata), so we resolve those from the stack outputs / args.
REM ---------------------------------------------------------------------------
if /I "%DEPLOY_AGENTCORE%"=="true" (
    if "%AGENT_IMAGE%"=="" (
        echo ==^> WARNING: DeployAgentCoreRuntime=true but no image URI; skipped MMDSv2 enablement.
    ) else (
        echo ==^> Enabling MMDSv2 on the AgentCore Runtime...
        for /f "usebackq delims=" %%R in (`aws cloudformation describe-stacks --stack-name %STACK% --region %REGION% %PROFILE_ARG% --query "Stacks[0].Outputs[?OutputKey=='AgentRuntimeId'].OutputValue" --output text`) do set "RUNTIME_ID=%%R"
        for /f "usebackq delims=" %%A in (`aws cloudformation describe-stacks --stack-name %STACK% --region %REGION% %PROFILE_ARG% --query "Stacks[0].Outputs[?OutputKey=='AgentRoleArn'].OutputValue" --output text`) do set "ROLE_ARN=%%A"
        aws bedrock-agentcore-control update-agent-runtime ^
            --agent-runtime-id "!RUNTIME_ID!" ^
            --agent-runtime-artifact "{\"containerConfiguration\":{\"containerUri\":\"%AGENT_IMAGE%\"}}" ^
            --role-arn "!ROLE_ARN!" ^
            --network-configuration "networkMode=PUBLIC" ^
            --protocol-configuration "serverProtocol=HTTP" ^
            --metadata-configuration "requireMMDSV2=true" ^
            --region %REGION% %PROFILE_ARG%
        if errorlevel 1 (
            echo ERROR: Failed to enable MMDSv2 on runtime !RUNTIME_ID!.
            exit /b 1
        )
        echo ==^> MMDSv2 enabled on runtime !RUNTIME_ID!.
    )
)

echo ==^> Stack outputs:
aws cloudformation describe-stacks --stack-name %STACK% --region %REGION% %PROFILE_ARG% --query "Stacks[0].Outputs" --output table

echo ==^> Done.
endlocal
