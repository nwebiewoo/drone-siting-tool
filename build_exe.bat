@echo off
cd /d "%~dp0"

echo ========================================
echo  Drone Siting Tool - EXE Builder
echo ========================================
echo.

if not exist venv\Scripts\python.exe (
    echo Creating local Python virtual environment...
    python -m venv venv
)

call venv\Scripts\activate.bat

echo Installing or updating dependencies. The first run may take several minutes...
python -m pip install --upgrade pip
python -m pip install -r requirements_gui.txt pyinstaller

echo.
echo Building the program...
python -m PyInstaller ^
  --noconfirm ^
  --clean ^
  --windowed ^
  --onedir ^
  --collect-all matplotlib ^
  --collect-all scipy ^
  --name "DroneSitingTool" ^
  app_gui.py

echo.
echo ========================================
echo Build finished.
echo Please zip the whole folder: dist\DroneSitingTool
echo Your classmate should unzip it and double-click: DroneSitingTool.exe
echo ========================================
pause
