<#
.SYNOPSIS
    Register the poller's and the server's startup tasks, and restart them on the given
    code. -Remove stops and removes them.

.DESCRIPTION
    Run by scripts/install_startup.ps1 (the git deploy) and by the installer: the one
    place that defines the two tasks.

    Not a Windows service on purpose: services run in session 0, which has no
    access to the user's desktop, so EnumWindows would never see the user's apps.
    A logon task with an Interactive principal runs inside the user's session.

    Two tasks rather than one process doing both: each one is restarted on its
    own, and a server crash never stops the recording.

    Registers tasks for the current user only: no admin rights needed.
#>
# Two parameter sets: registering needs all four values, -Remove none of them.
# Paths absolute, with no trailing backslash: in a Windows command line `\"` is an
# escaped quote, so "D:\data\" would swallow the closing quote of --data-dir.
[CmdletBinding(DefaultParameterSetName = "Register")]
param(
    # The windowless interpreter the tasks run, and the folder of the code they run.
    [Parameter(Mandatory, ParameterSetName = "Register")][string]$Pythonw,
    [Parameter(Mandatory, ParameterSetName = "Register")][string]$AppDir,
    [Parameter(Mandatory, ParameterSetName = "Register")][string]$DataDir,
    [Parameter(Mandatory, ParameterSetName = "Register")][int]$ServerPort,
    [Parameter(Mandatory, ParameterSetName = "Remove")][switch]$Remove
)

$ErrorActionPreference = "Stop"
$PollerTaskName = "GameTrackerPoller"  # Must match STARTUP_TASK_NAME in poller/__main__.py, and installer/game_tracker.iss
$ServerTaskName = "GameTrackerServer"  # Must match STARTUP_TASK_NAME in backend/server.py, and installer/game_tracker.iss
# The poller and the server exit about 2.5 s after Stop-ScheduledTask (2026-12-24).
$StopTimeoutSeconds = 10

function Stop-StartupTask([string]$TaskName) {
    <#
    Stop the task, and return once its process has exited. Stop-ScheduledTask returns at
    once, while the process still holds the poller's lock, the server's port and the
    code's files: the installer would find them in use.
    #>
    # The task's running instances, with the ID of their process (EnginePID), e.g. 12756.
    $Service = New-Object -ComObject Schedule.Service
    $Service.Connect()
    $ProcessIds = @($Service.GetRunningTasks(0)) | Where-Object Name -eq $TaskName |
        ForEach-Object EnginePID
    Stop-ScheduledTask -TaskName $TaskName
    if ($ProcessIds) {
        Get-Process -Id $ProcessIds -ErrorAction SilentlyContinue |
            Wait-Process -Timeout $StopTimeoutSeconds
    }
}

if ($Remove) {
    foreach ($TaskName in $PollerTaskName, $ServerTaskName) {
        # Tolerate a missing task: an install from before the server task has only the poller.
        if (-not (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue)) {
            Write-Host "Task $TaskName is not registered."
            continue
        }
        Stop-StartupTask $TaskName
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Host "Removed task $TaskName."
    }
    return
}

$User = "$env:USERDOMAIN\$env:USERNAME"

# `-m <module>` resolves the package from the working directory: -AppDir runs
# its own code. Task Scheduler defaults to C:\Windows\System32 otherwise.
# --tray: with no console window, the tray icon is the only sign the poller runs.
$PollerAction = New-ScheduledTaskAction -Execute $Pythonw `
    -Argument "-m poller --data-dir `"$DataDir`" --tray --server-port $ServerPort" -WorkingDirectory $AppDir
# Same data folder: the server reads the DB the poller writes, and logs next to it.
$ServerAction = New-ScheduledTaskAction -Execute $Pythonw `
    -Argument "-m backend.server --data-dir `"$DataDir`" --port $ServerPort" -WorkingDirectory $AppDir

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

# Restart on the new code.
Stop-StartupTask $PollerTaskName
Stop-StartupTask $ServerTaskName
Start-ScheduledTask -TaskName $PollerTaskName
Start-ScheduledTask -TaskName $ServerTaskName
