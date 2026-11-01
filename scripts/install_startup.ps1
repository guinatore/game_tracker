<#
.SYNOPSIS
    Start the poller and the dashboard server at logon via Task Scheduler.
    Re-run to update, -Uninstall to remove.

.DESCRIPTION
    Not a Windows service on purpose: services run in session 0, which has no
    access to the user's desktop, so EnumWindows would never see the user's apps.
    A logon task with an Interactive principal runs inside the user's session.

    Two tasks rather than one process doing both: each one is restarted on its
    own, and a server crash never stops the recording.

    Registers tasks for the current user only: no admin rights needed.

    This is the real instance: it writes to -DataDir, not to the project folder,
    so a dev poller run from a terminal can record to its own DB at the same time.
#>
param(
    [string]$DataDir = (Join-Path $env:LOCALAPPDATA "GameTracker"),
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$PollerTaskName = "GameTrackerPoller"  # Must match STARTUP_TASK_NAME in poller/poller.py
$ServerTaskName = "GameTrackerServer"  # Must match STARTUP_TASK_NAME in backend/server.py
# Passed explicitly so the task's command line shows it. Must match SERVER_PORT
# in database/config.py, which a terminal run and the tray's Game Tracker item use.
$ServerPort = 8765

if ($Uninstall) {
    foreach ($TaskName in $PollerTaskName, $ServerTaskName) {
        # Tolerate a missing task: an install from before the server task has only the poller.
        if (-not (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue)) {
            Write-Host "Task $TaskName is not registered."
            continue
        }
        Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Host "Removed task $TaskName."
    }
    return
}

$ProjectRoot = Split-Path -Parent $PSScriptRoot
# pythonw.exe is the windowless interpreter: python.exe would open a console at every logon.
$Pythonw = Join-Path $ProjectRoot ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $Pythonw)) {
    throw "$Pythonw not found. Create the venv first (see README)."
}
# The server refuses to start without it, but only says so in server.log.
# A warning, not an error: the poller does not need it, and the server task
# picks the build up on its next 5-minute retry.
if (-not (Test-Path (Join-Path $ProjectRoot "frontend\dist"))) {
    Write-Warning "frontend\dist not found: the server will fail until you build the frontend (see README)."
}

# Absolute, and no trailing backslash: in a Windows command line `\"` is an
# escaped quote, so "D:\data\" would swallow the closing quote of --data-dir.
$DataDir = [IO.Path]::GetFullPath($DataDir).TrimEnd('\')

$User = "$env:USERDOMAIN\$env:USERNAME"

# `-m <module>` resolves the package from the working directory, so it must
# be the project root. Task Scheduler defaults to C:\Windows\System32 otherwise.
# --tray: with no console window, the tray icon is the only sign the poller runs.
$PollerAction = New-ScheduledTaskAction -Execute $Pythonw `
    -Argument "-m poller.poller --data-dir `"$DataDir`" --tray" -WorkingDirectory $ProjectRoot
# Same data folder: the server reads the DB the poller writes, and logs next to it.
$ServerAction = New-ScheduledTaskAction -Execute $Pythonw `
    -Argument "-m backend.server --data-dir `"$DataDir`" --port $ServerPort" -WorkingDirectory $ProjectRoot

$LogonTrigger = New-ScheduledTaskTrigger -AtLogOn -User $User
# Crash recovery. Task Scheduler's RestartCount only covers a failed launch, not
# a process exiting with an error, so instead the task is re-triggered every few
# minutes. MultipleInstances=IgnoreNew (the default) makes that a no-op while
# the process runs. When it is not the task's own instance that is running, the
# poller's mutex and the server's port bind make it exit at once.
# No duration = repeats forever. Only fires while you are logged on.
$WatchdogTrigger = New-ScheduledTaskTrigger -Once -At (Get-Date) `
    -RepetitionInterval (New-TimeSpan -Minutes 5)
$Principal = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Limited

# The defaults are built for short jobs and would silently stop a long-running process:
#   ExecutionTimeLimit 72h        -> killed after 3 days of uptime
#   DisallowStartIfOnBatteries    -> never starts on an unplugged laptop
#   StopIfGoingOnBatteries        -> killed when the laptop is unplugged
# RestartCount retries a launch that failed outright (e.g. venv mid-rebuild).
$Settings = New-ScheduledTaskSettingsSet `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 1)

foreach ($Task in @(
        @{ Name = $PollerTaskName; Action = $PollerAction },
        @{ Name = $ServerTaskName; Action = $ServerAction }
    )) {
    Register-ScheduledTask -TaskName $Task.Name -Action $Task.Action `
        -Trigger $LogonTrigger, $WatchdogTrigger `
        -Principal $Principal -Settings $Settings -Force | Out-Null
    Write-Host "Registered task $($Task.Name)."
}

Write-Host "Both start at logon, and within 5 minutes from now."
Write-Host "Start them now: Start-ScheduledTask $PollerTaskName; Start-ScheduledTask $ServerTaskName"
Write-Host "Dashboard:      http://localhost:$ServerPort"
Write-Host "Data folder:    $DataDir"
Write-Host "Logs:           $DataDir\logs\poller.log, $DataDir\logs\server.log"
Write-Host "Check they run: Get-ScheduledTask GameTracker*  (State: Running)"
