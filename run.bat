@echo off
rem 开发模式启动（不开黑框）。正式使用请直接运行 dist\MovieTrim\MovieTrim.exe
setlocal
set PY=D:\Programs\miniconda3\envs\py312\pythonw.exe
if not exist "%PY%" set PY=pythonw
start "" "%PY%" "%~dp0run.py" %*
endlocal
