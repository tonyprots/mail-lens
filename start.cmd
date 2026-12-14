@echo off
setlocal
chcp 65001 >nul
set "PYTHONDONTWRITEBYTECODE=1"
cd /d "%~dp0" || exit /b 1

py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if not errorlevel 1 goto launch_py
python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if not errorlevel 1 goto launch_python
echo Нужен Python 3.11 или новее. Инструкция в docs\install.md.
pause
exit /b 1

:launch_py
py -3 -m mail_lens
goto finish

:launch_python
python -m mail_lens

:finish
if not errorlevel 1 exit /b 0
echo Не удалось запустить приложение. Проверьте раздел запуска в docs\install.md.
pause
exit /b 1
