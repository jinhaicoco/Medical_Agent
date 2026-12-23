@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

rem 优先使用项目内的虚拟环境，其次使用当前已激活的环境。
set "PYTHON_EXE="
set "PYTHON_ARGS="

if exist ".venv\Scripts\python.exe" set "PYTHON_EXE=.venv\Scripts\python.exe"
if not defined PYTHON_EXE if exist "venv\Scripts\python.exe" set "PYTHON_EXE=venv\Scripts\python.exe"
if not defined PYTHON_EXE if defined VIRTUAL_ENV if exist "%VIRTUAL_ENV%\Scripts\python.exe" set "PYTHON_EXE=%VIRTUAL_ENV%\Scripts\python.exe"
if not defined PYTHON_EXE if defined CONDA_PREFIX if exist "%CONDA_PREFIX%\python.exe" set "PYTHON_EXE=%CONDA_PREFIX%\python.exe"

if not defined PYTHON_EXE goto find_python
goto run_python

:find_python
where py >nul 2>nul
if not errorlevel 1 (
    set "PYTHON_EXE=py"
    set "PYTHON_ARGS=-3"
    goto run_python
)

where python >nul 2>nul
if not errorlevel 1 (
    set "PYTHON_EXE=python"
    goto run_python
)

echo [错误] 未找到 Python，请安装 Python 3.11+ 或创建项目虚拟环境。
pause
exit /b 1

:run_python
if defined PYTHON_ARGS (
    "%PYTHON_EXE%" %PYTHON_ARGS% backend\run.py %*
) else (
    "%PYTHON_EXE%" backend\run.py %*
)
set "EXIT_CODE=%ERRORLEVEL%"
pause
exit /b %EXIT_CODE%
