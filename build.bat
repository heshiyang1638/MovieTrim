@echo off
rem 重新打包：产出 dist\MovieTrim\MovieTrim.exe
setlocal
set PY=D:\Programs\miniconda3\envs\py312\python.exe
cd /d "%~dp0"
"%PY%" -m PyInstaller --noconfirm --clean MovieTrim.spec
echo.
echo Build finished: dist\MovieTrim\MovieTrim.exe
pause
endlocal
