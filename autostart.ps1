# Автозапуск HyperX Mute Pause при входе в Windows (Планировщик заданий).
# Отключить: Unregister-ScheduledTask -TaskName 'HyperX Mute Pause' -Confirm:$false
$ErrorActionPreference = 'Stop'
$dir = $PSScriptRoot
if (Get-Command py -ErrorAction SilentlyContinue) {
    $exe = & py -3 -c "import sys, pathlib; print(pathlib.Path(sys.executable).with_name('pythonw.exe'))"
} else {
    $exe = (Get-Command pythonw).Source
}
$action = New-ScheduledTaskAction -Execute $exe -Argument "`"$dir\hyperx_mute_pause.py`"" -WorkingDirectory $dir
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'HyperX Mute Pause' -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Host "Автозапуск включён: $exe"
