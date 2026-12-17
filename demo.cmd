@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PY=python"
if exist "%USERPROFILE%\AppData\Local\Python\pythoncore-3.12-64\python.exe" set "PY=%USERPROFILE%\AppData\Local\Python\pythoncore-3.12-64\python.exe"
if exist "%LOCALAPPDATA%\Python\pythoncore-3.12-64\python.exe" set "PY=%LOCALAPPDATA%\Python\pythoncore-3.12-64\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import PIL, tkinter" 2>nul
if not errorlevel 1 goto run
if not exist "%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\selected-framework" goto run
set /p "BUNDLE="<"%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\selected-framework"
if exist "%BUNDLE%\dependencies\python\Lib\site-packages\PIL" set "PYTHONPATH=%BUNDLE%\dependencies\python\Lib\site-packages"
:run
if /i "%~1"=="--files" goto files
"%PY%" main.py gui --demo
goto done
:files
"%PY%" main.py gui --files
:done
if errorlevel 1 pause
endlocal
