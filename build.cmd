@echo off
rem Builds dist\HyperXMutePause.exe next to this file: one file that needs neither Python nor anything else.
rem Needs Python 3.11 or newer, 64-bit: https://www.python.org/downloads/
rem The libraries go into a temporary folder that is deleted at the end, your own Python stays as it is.
setlocal
chcp 65001 >nul
cd /d "%~dp0"

rem "py" comes with Python from python.org even if it is not in PATH
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY goto nopython
%PY% -c "import struct, sys; sys.exit(sys.version_info < (3, 11) or struct.calcsize('P') != 8)" >nul 2>nul
if errorlevel 1 goto nopython

set "WORK=%TEMP%\hyperxmutepause-build"
if exist "%WORK%" rmdir /s /q "%WORK%"
set "PYINSTALLER_CONFIG_DIR=%WORK%\cache"

echo [1/2] Downloading PyInstaller and the libraries... / Скачиваю PyInstaller и библиотеки...
%PY% -m venv "%WORK%\venv" || goto failed
"%WORK%\venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r requirements-build.txt || goto failed

echo [2/2] Building the program... / Собираю программу...
"%WORK%\venv\Scripts\python.exe" -m PyInstaller --noconfirm --log-level WARN --distpath "%WORK%\dist" --workpath "%WORK%\work" HyperXMutePause.spec || goto failed

if not exist dist mkdir dist
copy /y "%WORK%\dist\HyperXMutePause.exe" dist >nul || goto busy
rmdir /s /q "%WORK%"

echo.
echo Done / Готово: %~dp0dist\HyperXMutePause.exe
pause
exit /b 0

:nopython
echo Python 3.11 or newer, 64-bit, was not found. Install it from https://www.python.org/downloads/
echo Не найден Python 3.11 или новее, 64-бит. Установи его с https://www.python.org/downloads/
pause
exit /b 1

:busy
echo.
echo dist\HyperXMutePause.exe cannot be replaced. If the program is running, close it: right-click its icon near the clock, Exit.
echo Не удалось заменить dist\HyperXMutePause.exe. Если программа запущена, закрой её: правый щелчок по значку у часов, «Выход».
pause
exit /b 1

:failed
echo.
echo Build failed / Сборка не удалась.
pause
exit /b 1
