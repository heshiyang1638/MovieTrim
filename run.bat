@echo off
rem 开发模式启动（不开黑框）。正式使用请直接运行 dist\MovieTrim_v2\MovieTrim_v2.exe
rem 需要 Python 3.10+ 与 requirements.txt 里的依赖；用 PYTHON 环境变量可指定解释器。
setlocal
set "PY=pythonw"
if defined PYTHON set "PY=%PYTHON%"
where pythonw >nul 2>nul || set "PY=python"
start "" "%PY%" "%~dp0run.py" %*
endlocal
