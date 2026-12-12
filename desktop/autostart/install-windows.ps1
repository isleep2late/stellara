# Runs Stellara every 10 minutes, only when idle-friendly, as the current user.
$py = (Get-Command pythonw).Source
$script = Join-Path $PSScriptRoot "..\stellara.py" | Resolve-Path
$action = New-ScheduledTaskAction -Execute $py -Argument "`"$script`" --once"
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 10)
$settings = New-ScheduledTaskSettingsSet -Priority 9 -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
Register-ScheduledTask -TaskName "Stellara" -Action $action -Trigger $trigger -Settings $settings -Force
