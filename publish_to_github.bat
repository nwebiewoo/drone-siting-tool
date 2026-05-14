@echo off
cd /d "%~dp0"

echo ========================================
echo  Publish DroneSitingTool to GitHub
echo ========================================
echo.

where gh >nul 2>nul
if errorlevel 1 (
    echo GitHub CLI is not installed.
    echo Please install it first:
    echo   winget install GitHub.cli
    echo Then run:
    echo   gh auth login
    echo After login, double-click this script again.
    pause
    exit /b 1
)

gh auth status >nul 2>nul
if errorlevel 1 (
    echo GitHub CLI is installed but not logged in.
    echo Please run:
    echo   gh auth login
    pause
    exit /b 1
)

set /p REPO_NAME=Repository name [drone-siting-tool]:
if "%REPO_NAME%"=="" set REPO_NAME=drone-siting-tool

set /p VISIBILITY=Visibility public/private [public]:
if "%VISIBILITY%"=="" set VISIBILITY=public

if /I "%VISIBILITY%"=="private" (
    gh repo create "%REPO_NAME%" --source . --private --push
) else (
    gh repo create "%REPO_NAME%" --source . --public --push
)

echo.
echo Publish finished.
pause
