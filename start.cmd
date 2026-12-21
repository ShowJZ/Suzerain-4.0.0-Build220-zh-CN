@echo off
setlocal
pushd "%~dp0" || exit /b 1
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONPATH="
set "PYTHONHOME="
echo Suzerain 4.0.0 Build 220 - Chinese Community Patch
echo AI-generated translations and revisions. No line-by-line human review.
echo 本版新增译文和修订由 AI 生成，未经真人逐句审校。社区译文来源见 README。
echo.
echo 1. Install / Enable
echo 2. Restore original files
echo 3. Check status
echo 4. Exit
choice /c 1234 /n /m "Select [1-4]: "
if errorlevel 4 goto finish
if errorlevel 3 goto status
if errorlevel 2 goto restore
if errorlevel 1 goto install
goto finish
:install
set "MODE=install"
goto runtime
:restore
set "MODE=restore"
goto runtime
:status
set "MODE=status"
:runtime
if exist ".venv\Scripts\python.exe" goto ready
py -3.12 -c "import sys;sys.exit(sys.maxsize < 2**32)" >nul 2>&1
if errorlevel 1 goto fallback
py -3.12 -m venv .venv
if errorlevel 1 goto failed
goto ready
:fallback
python -c "import sys;sys.exit(sys.version_info[:2]!=(3,12) or sys.maxsize < 2**32)" >nul 2>&1
if errorlevel 1 goto missing
python -m venv .venv
if errorlevel 1 goto failed
:ready
if not "%MODE%"=="install" goto run
".venv\Scripts\python.exe" -c "import UnityPy,importlib.metadata as m;assert all(m.version(x)==v for x,v in (l.strip().split('==') for l in open('requirements.txt') if l.strip()))" >nul 2>&1
if not errorlevel 1 goto run
echo Installing dependencies into .venv ...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --only-binary=:all: -r requirements.txt
if errorlevel 1 goto failed
:run
".venv\Scripts\python.exe" patch.py %MODE%
if errorlevel 1 goto failed
goto wait
:missing
echo Please install 64-bit Python 3.12 for Windows first. See README.md.
goto wait
:failed
echo Could not finish. Review the error above or consult README.md.
:wait
pause
:finish
popd
endlocal
