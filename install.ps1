# Install the daily card job on this Windows PC. Safe to run again: it replaces the previous install. No admin needed.
#   powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1              install the task (daily at 06:00 local time)
#   powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -Kickstart   also run it once now and show the log
param([switch]$Kickstart)
$ErrorActionPreference = 'Stop'

$TaskName = 'ai-usage-card'
$Here = $PSScriptRoot
$Data = Join-Path $env:LOCALAPPDATA 'ai-usage-card'
$App = Join-Path $Data 'app'
$Log = Join-Path $Data 'ai-usage-card.log'

# The task runs a copy, so a checkout can move or change without breaking it. Run this again after pulling a change.
New-Item -ItemType Directory -Force -Path $App | Out-Null
$Package = Join-Path $App 'ai_usage_card'
if (Test-Path $Package) { Remove-Item -Recurse -Force $Package }
Copy-Item -Recurse (Join-Path $Here 'ai_usage_card') $Package
Copy-Item -Force (Join-Path $Here 'run.py') (Join-Path $App 'run.py')
Get-ChildItem -Path $App -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force

# The real interpreter, not the WindowsApps alias: Task Scheduler starts it directly. Run this again after a Python upgrade.
$Python = (& python -I -c "import sys; print(sys.executable if sys.version_info >= (3, 9) else '')").Trim()
if (-not $Python) { throw 'python on PATH is missing or older than 3.9' }

# pythonw.exe has no console, so the daily run opens no window; it logs to the file only.
$Pythonw = Join-Path (Split-Path -Parent $Python) 'pythonw.exe'
if (Test-Path $Pythonw) { $Runner = $Pythonw } else {
    $Runner = $Python
    Write-Output "Note: pythonw.exe was not found next to $Python, so the daily run will flash a console window."
}

$Action = New-ScheduledTaskAction -Execute $Runner -Argument ('-I "{0}"' -f (Join-Path $App 'run.py')) -WorkingDirectory $App
$Trigger = New-ScheduledTaskTrigger -Daily -At '06:00'
# StartWhenAvailable: a run missed while the PC was off or asleep starts as soon as it can.
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1) -MultipleInstances IgnoreNew
# Interactive: runs as this user, only while signed in, with no stored password.
$Principal = New-ScheduledTaskPrincipal -UserId ('{0}\{1}' -f $env:USERDOMAIN, $env:USERNAME) -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Principal $Principal `
    -Description 'Builds and publishes the AI usage card (ai-usage-card).' -Force | Out-Null

Write-Output "Installed task $TaskName (daily at 06:00 local time). Log: $Log"
Write-Output "The task runs: $Runner -I $(Join-Path $App 'run.py')"
$Zone = (Get-TimeZone).Id
if ($Zone -ne 'Bangladesh Standard Time') {
    Write-Output "Note: this PC's time zone is $Zone, so 06:00 here is not 06:00 BD time."
}

if ($Kickstart) {
    Start-ScheduledTask -TaskName $TaskName
    Write-Output 'Started once; waiting for it to finish (reading Claude Code transcripts can take a few minutes)...'
    $Deadline = (Get-Date).AddMinutes(10)
    do {
        Start-Sleep -Seconds 3
        $State = (Get-ScheduledTask -TaskName $TaskName).State
    } while ($State -eq 'Running' -and (Get-Date) -lt $Deadline)
    $Result = (Get-ScheduledTaskInfo -TaskName $TaskName).LastTaskResult
    Write-Output "Last result: $Result (0 is success)"
    if (Test-Path $Log) { Get-Content -Tail 5 $Log }
}
