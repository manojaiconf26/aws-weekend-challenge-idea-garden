@echo off
REM ============================================================================
REM  Idea Garden - delete ALL AWS resources created by the project. Idempotent.
REM
REM  Deletes:
REM    1. The CloudFormation stack (DynamoDB tables, IAM role, and - if enabled -
REM       the EC2 instance/SG/instance profile and the declarative AgentCore runtime).
REM    2. Out-of-band resources NOT in the stack (best-effort, skipped if absent):
REM       - The UI ECR repository (idea-garden-ui).
REM       - Any starter-toolkit AgentCore runtime (name prefix IdeaGardenAgentRuntime)
REM         and its CloudWatch log group.
REM       - The toolkit's auto-created ECR repository.
REM
REM  Usage:
REM    scripts\teardown.bat
REM    scripts\teardown.bat us-west-2 idea-garden dev-user
REM
REM  Args (all optional, positional):
REM    %1 Region     (default us-west-2)
REM    %2 StackName  (default idea-garden)
REM    %3 Profile    (default dev-user)
REM ============================================================================
setlocal enabledelayedexpansion

set "REGION=%~1"
if "%REGION%"=="" set "REGION=us-west-2"
set "STACK=%~2"
if "%STACK%"=="" set "STACK=idea-garden"
set "PROFILE=%~3"
if "%PROFILE%"=="" set "PROFILE=dev-user"

set "PROFILE_ARG=--profile %PROFILE%"
if "%PROFILE%"=="-" set "PROFILE_ARG="

set "UI_ECR=idea-garden-ui"
set "TOOLKIT_ECR=bedrock-agentcore-ideagardenagentruntime"
set "RUNTIME_PREFIX=IdeaGardenAgentRuntime"

REM --------------------------------------------------------------------------
REM  1. CloudFormation stack
REM --------------------------------------------------------------------------
echo ==^> Checking whether stack "%STACK%" exists...
aws cloudformation describe-stacks --stack-name %STACK% --region %REGION% %PROFILE_ARG% >nul 2>&1
if errorlevel 1 (
    echo ==^> Stack "%STACK%" does not exist. Skipping stack delete.
) else (
    echo ==^> Deleting stack "%STACK%"...
    aws cloudformation delete-stack --stack-name %STACK% --region %REGION% %PROFILE_ARG%
    if errorlevel 1 ( echo ERROR: delete-stack call failed. & exit /b 1 )
    echo ==^> Waiting for delete to complete...
    aws cloudformation wait stack-delete-complete --stack-name %STACK% --region %REGION% %PROFILE_ARG%
    if errorlevel 1 ( echo ERROR: Stack delete did not complete cleanly. & exit /b 1 )
    echo ==^> Stack "%STACK%" deleted.
)

REM --------------------------------------------------------------------------
REM  2. Toolkit-created AgentCore runtimes (Route A, out-of-band)
REM --------------------------------------------------------------------------
echo ==^> Looking for toolkit-created AgentCore runtimes ^("%RUNTIME_PREFIX%*"^)...
for /f "usebackq tokens=1,2" %%R in (`aws bedrock-agentcore-control list-agent-runtimes --region %REGION% %PROFILE_ARG% --query "agentRuntimes[?starts_with(agentRuntimeName, '%RUNTIME_PREFIX%')].[agentRuntimeId,agentRuntimeName]" --output text 2^>nul`) do (
    echo ==^> Deleting AgentCore runtime %%S ^(%%R^)...
    aws bedrock-agentcore-control delete-agent-runtime --agent-runtime-id %%R --region %REGION% %PROFILE_ARG% >nul 2>&1
    aws logs delete-log-group --log-group-name "/aws/bedrock-agentcore/runtimes/%%R" --region %REGION% %PROFILE_ARG% >nul 2>&1
)

REM --------------------------------------------------------------------------
REM  3. ECR repositories (out-of-band): the UI repo + any toolkit repo
REM --------------------------------------------------------------------------
echo ==^> Deleting UI ECR repository "%UI_ECR%" ^(if present^)...
aws ecr delete-repository --repository-name %UI_ECR% --force --region %REGION% %PROFILE_ARG% >nul 2>&1
if errorlevel 1 ( echo ==^> ECR repo "%UI_ECR%" not found. Skipping. ) else ( echo ==^> Deleted ECR repo "%UI_ECR%". )

echo ==^> Deleting toolkit ECR repository "%TOOLKIT_ECR%" ^(if present^)...
aws ecr delete-repository --repository-name %TOOLKIT_ECR% --force --region %REGION% %PROFILE_ARG% >nul 2>&1
if errorlevel 1 ( echo ==^> Toolkit ECR repo not found. Skipping. ) else ( echo ==^> Deleted ECR repo "%TOOLKIT_ECR%". )

echo ==^> Teardown complete.
endlocal
