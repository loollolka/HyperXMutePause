@echo off
rem Runs HyperXMutePause from the source code: installs the libraries into the "lib" folder and starts the program.
rem Most people do not need this: HyperXMutePause.exe from the Releases page works without Python.
setlocal
chcp 65001 >nul
cd /d "%~dp0"

rem "py" comes with Python from python.org even if it is not in PATH
set "PY="
set "PYW="
where py >nul 2>nul && set "PY=py -3" && set "PYW=pyw -3"
if not defined PY where python >nul 2>nul && set "PY=python" && set "PYW=pythonw"
if not defined PY goto nopython
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul
if errorlevel 1 goto nopython

echo Installing the libraries into the "lib" folder... / Ставлю библиотеки в папку lib...
%PY% -m pip install --disable-pip-version-check --upgrade --target lib -r requirements.txt
if errorlevel 1 (
  echo.
  echo Could not install the libraries. Check the internet connection.
  echo Не получилось поставить библиотеки. Проверь интернет.
  pause
  exit /b 1
)

echo.
echo Start the program together with Windows? You can change this in its window.
choice /c 12 /m "Запускать программу вместе с Windows? 1 = yes / да, 2 = no / нет"
if errorlevel 2 goto start
%PY% hyperx_mute_pause.py --autostart=on

:start
start "" %PYW% "%~dp0hyperx_mute_pause.py"
echo.
echo Done: the program is running, its icon is near the clock.
echo Готово: программа работает, значок рядом с часами.
pause
exit /b 0

:nopython
echo Python 3.11 or newer was not found. Install it from https://www.python.org/downloads/
echo Не найден Python 3.11 или новее. Установи его с https://www.python.org/downloads/
pause
exit /b 1
