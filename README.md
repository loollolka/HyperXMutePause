# HyperX Mute Pause

Кнопка мута микрофона на **HyperX Cloud III Wireless** ставит текущий плеер на паузу.

- Выключил микрофон: если что-то играет, ставится пауза.
- Включил микрофон: воспроизведение продолжается, но только если паузу ставил скрипт.

Работает с любым плеером из панели медиа Windows: браузеры (YouTube, Twitch, ВК, Яндекс Музыка и т.д.), Spotify и другие.
Микрофон кнопка по-прежнему выключает: так её обрабатывают сами наушники.

## Как это устроено

USB-приёмник наушников (`VID 03F0`, `PID 05B7`) при нажатии мута отправляет компьютеру сигнал
по служебному HID-каналу HyperX (usage page `0xFF13`):

| Сигнал | Значение |
|---|---|
| `66 0A 01 01` | микрофон выключен |
| `66 0A 00 01` | микрофон включён |

Скрипт читает этот канал через `hidapi` и управляет плеером через
`GlobalSystemMediaTransportControlsSessionManager` (WinRT).

Одиночное нажатие кнопки питания (озвучка заряда) до компьютера не доходит.
Колёсико громкости приходит как обычные клавиши громкости.

## Установка

Нужен Python 3.14 для Windows.

```powershell
pip install --target lib -r requirements.txt
pythonw hyperx_mute_pause.py
```

Автозапуск при входе в Windows (Планировщик заданий):

```powershell
$d = (Get-Location).Path
$action = New-ScheduledTaskAction -Execute (Get-Command pythonw).Source -Argument "`"$d\hyperx_mute_pause.py`"" -WorkingDirectory $d
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'HyperX Mute Pause' -Action $action -Trigger $trigger -Settings $settings
```

Отключить: `Unregister-ScheduledTask -TaskName 'HyperX Mute Pause'`.

## Настройки

В начале `hyperx_mute_pause.py`:

- `RESUME_ON_UNMUTE = False`: включение микрофона ничего не делает, только пауза.

Журнал пишется в `hyperx_mute_pause.log` рядом со скриптом.

## Диагностика

`python hid_listen.py 60` в течение 60 секунд печатает все сигналы, которые приходят от наушников.
Полезно, чтобы найти сигналы других кнопок.
