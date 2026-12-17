@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if not exist "start_here.py" goto incomplete
if not exist "src\crucible_farm.scar" goto incomplete
python -E -S -B -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if not errorlevel 1 (
    python -E -S -B "start_here.py"
    goto finished
)
py -3 -E -S -B -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if not errorlevel 1 (
    py -3 -E -S -B "start_here.py"
    goto finished
)
echo This tool needs Python 3.10 or newer for Windows.
echo Install Python from https://www.python.org/downloads/windows/
echo Then close this window and open Start Here again.
goto failed
:incomplete
echo Extract the entire ZIP first. Keep Start Here beside start_here.py and the src folder.
goto failed
:finished
if errorlevel 1 goto failed
popd
exit /b 0
:failed
popd
pause
exit /b 1
