@echo off
rem 重新打包：产出 dist\MovieTrim_v2\MovieTrim_v2.exe
rem 需要 Python 3.10+、requirements.txt 依赖与 PyInstaller；用 PYTHON 环境变量可指定解释器。
setlocal
set "PY=python"
if defined PYTHON set "PY=%PYTHON%"
cd /d "%~dp0"
"%PY%" -m PyInstaller --noconfirm --clean MovieTrim.spec
echo.
echo Build finished: dist\MovieTrim_v2\MovieTrim_v2.exe
pause
endlocal
