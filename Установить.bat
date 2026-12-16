@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Python: сначала запускатель py (ставится вместе с Python с python.org даже без галочки PATH), потом python
set "PY="
set "PYW="
where py >nul 2>nul && set "PY=py -3" && set "PYW=pyw -3"
if not defined PY where python >nul 2>nul && set "PY=python" && set "PYW=pythonw"
if not defined PY (
    echo Не найден Python. Установите Python 3.14 с https://www.python.org/downloads/
    echo и при установке отметьте галочку "Add python.exe to PATH".
    pause
    exit /b 1
)
echo Ставлю библиотеки в папку lib...
%PY% -m pip install --upgrade --target lib -r requirements.txt
if errorlevel 1 (
    echo.
    echo Не получилось поставить библиотеки. Проверьте интернет.
    pause
    exit /b 1
)
echo.
choice /c 12 /m "Запускать автоматически при входе в Windows? 1 - да, 2 - нет"
if errorlevel 2 goto run
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0autostart.ps1"
:run
start "" %PYW% "%~dp0hyperx_mute_pause.py"
echo.
echo Готово: программа работает в фоне. Журнал: hyperx_mute_pause.log
pause
