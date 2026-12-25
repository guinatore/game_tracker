<#
.SYNOPSIS
    Start the poller and the dashboard server at logon via Task Scheduler.
    Re-run to deploy the latest origin/main, -Uninstall to remove.

.DESCRIPTION
    The tasks themselves, and why they are tasks: installer/startup_tasks.ps1.

    The tasks record to their own data folder, -DataDir, not to the project folder.
    A dev poller run from a terminal records to its own DB at the same time.

    The tasks run their own copy of the code, -AppDir: a git worktree of this repo,
    at origin/main. Checking out a branch in the project folder never changes what
    they run. -AppDir borrows this project's .venv and frontend\node_modules.

    A run has two steps:
      1. This checkout's copy of the script moves -AppDir to the latest origin/main.
      2. -AppDir's copy of the script backs up the DB, installs the requirements,
         builds the frontend and restarts both tasks.
    So the deploy steps always come from the code they deploy, whatever this
    checkout's version.
#>
param(
    [string]$DataDir = (Join-Path $env:LOCALAPPDATA "GameTracker"),
    [string]$AppDir = (Join-Path $env:LOCALAPPDATA "GameTracker\app"),
    [switch]$Uninstall,
    # Passed only when this checkout's copy runs -AppDir's (below): the checkout.
    [string]$ProjectRoot
)

$ErrorActionPreference = "Stop"
# Passed explicitly so the task's command line shows it. Must match SERVER_PORT
# in database/config.py, which a terminal run and the tray's Game Tracker item use.
$ServerPort = 8765
$DeployLogMaxBytes = 1000000  # As the poller's and the server's (database/logging_setup.py)

$IsAppDirCopy = [bool]$ProjectRoot
if (-not $IsAppDirCopy) { $ProjectRoot = Split-Path -Parent $PSScriptRoot }
$AppDir = [IO.Path]::GetFullPath($AppDir).TrimEnd('\')
# Absolute, and no trailing backslash, as installer/startup_tasks.ps1 needs.
$DataDir = [IO.Path]::GetFullPath($DataDir).TrimEnd('\')
$AppNodeModules = Join-Path $AppDir "frontend\node_modules"

# Native commands do not stop the script on failure, even with "Stop": check each one.
# Their stderr must not stop it either: when the output is redirected (2>&1, *> file),
# Windows PowerShell turns each stderr line into an error, even when the command succeeds.
function Invoke-Native([scriptblock]$Command) {
    $ErrorActionPreference = "Continue"  # This function's scope only.
    # A command that cannot start (not installed, wrong path) sets no exit code,
    # and "Continue" lets it pass: clear the code first, so that fails too.
    $global:LASTEXITCODE = $null
    # Through PowerShell, so that the deploy log records it: Start-Transcript misses what a
    # program writes straight to the console.
    & $Command 2>&1 | ForEach-Object { "$_" } | Out-Host
    $ExitCode = $global:LASTEXITCODE
    if ($null -eq $ExitCode) { throw "Could not run: $Command" }
    if ($ExitCode -ne 0) { throw "Failed (exit code $ExitCode): $Command" }
}

if ($Uninstall) {
    & (Join-Path $ProjectRoot "installer\startup_tasks.ps1") -Remove
    if (Test-Path $AppDir) {
        # The junction first, on its own: removing the worktree must not follow it
        # into this project's node_modules.
        if (Test-Path $AppNodeModules) { [IO.Directory]::Delete($AppNodeModules) }
        Invoke-Native { git -C $ProjectRoot worktree remove --force $AppDir }
        Write-Host "Removed $AppDir."
    }
    return
}

# pythonw.exe is the windowless interpreter: python.exe would open a console at every logon.
$Pythonw = Join-Path $ProjectRoot ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $Pythonw)) {
    throw "$Pythonw not found. Create the venv first (see README)."
}
if (-not (Test-Path (Join-Path $ProjectRoot "frontend\node_modules"))) {
    throw "frontend\node_modules not found. Install the frontend dependencies first (see README)."
}

# This checkout's copy: deploy origin/main to its own worktree, detached (a branch can
# only be checked out in one worktree, and main may be checked out here), then hand
# over to that worktree's copy of this script for the rest. Everything from here is
# appended to deploy.log, which outlives the window.
if (-not $IsAppDirCopy) {
    $DeployLog = Join-Path $DataDir "logs\deploy.log"
    New-Item -ItemType Directory -Force (Split-Path $DeployLog) | Out-Null
    # Past the size, a new log starts: the previous one is kept as deploy.log.1.
    if ((Test-Path $DeployLog) -and (Get-Item $DeployLog).Length -gt $DeployLogMaxBytes) {
        Move-Item -Force $DeployLog "$DeployLog.1"
    }
    Start-Transcript -Append -Path $DeployLog | Out-Null
    # The terminal's settings come back in the finally: the script runs in its session.
    $ConsoleEncoding = [Console]::OutputEncoding
    $NoColor = $env:NO_COLOR
    try {
        # git and vite write UTF-8, and PowerShell reads a program's output in the
        # console's code page (850 here, which garbles every non-ASCII character).
        [Console]::OutputEncoding = [Text.Encoding]::UTF8
        # Vite colours its output on Windows even when it is piped: the colour codes would
        # go in deploy.log as text.
        $env:NO_COLOR = "1"
        Write-Host "Checkout: $ProjectRoot at $(git -C $ProjectRoot log -1 --format='%h %s')"
        Invoke-Native { git -C $ProjectRoot fetch --quiet origin }
        if (-not (Test-Path $AppDir)) {
            Invoke-Native { git -C $ProjectRoot worktree add --quiet --detach $AppDir origin/main }
        } else {
            if (git -C $AppDir status --porcelain) {
                throw "$AppDir has local changes. It only runs origin/main: discard them, then re-run."
            }
            Invoke-Native { git -C $AppDir checkout --quiet --detach origin/main }
        }
        Write-Host "Deployed origin/main ($(git -C $AppDir log -1 --format='%h %s')) to $AppDir."
        & (Join-Path $AppDir "scripts\install_startup.ps1") -DataDir $DataDir -AppDir $AppDir -ProjectRoot $ProjectRoot
    } catch {
        # Written while the transcript runs: PowerShell shows an uncaught error only once
        # the script has ended.
        Write-Host ($_ | Out-String)
        throw
    } finally {
        [Console]::OutputEncoding = $ConsoleEncoding
        $env:NO_COLOR = $NoColor
        Stop-Transcript | Out-Null
    }
    return
}

# Back up the DB first, before a later step can fail with the new code checked out: the
# next logon would run it anyway. With the new code (-m runs -AppDir's), before pip: the
# snapshot needs only the standard library and pywin32. The old poller still runs: a
# failure stops the deploy before anything is restarted.
Push-Location $AppDir
try { Invoke-Native { & (Join-Path $ProjectRoot ".venv\Scripts\python.exe") -m database.snapshot --data-dir $DataDir } } finally { Pop-Location }

# The borrowed .venv gets main's requirements; already installed ones are skipped.
Invoke-Native { & (Join-Path $ProjectRoot ".venv\Scripts\python.exe") -m pip install --quiet --disable-pip-version-check -r (Join-Path $AppDir "requirements.txt") }
if (-not (Test-Path $AppNodeModules)) {
    New-Item -ItemType Junction -Path $AppNodeModules -Target (Join-Path $ProjectRoot "frontend\node_modules") | Out-Null
}
Push-Location (Join-Path $AppDir "frontend")
try { Invoke-Native { npm run build --silent } } finally { Pop-Location }

& (Join-Path $AppDir "installer\startup_tasks.ps1") -Pythonw $Pythonw -AppDir $AppDir `
    -DataDir $DataDir -ServerPort $ServerPort

Write-Host "Both restarted, and start at every logon."
Write-Host "Dashboard:      http://localhost:$ServerPort"
Write-Host "Code:           $AppDir"
Write-Host "Data folder:    $DataDir"
Write-Host "Logs:           $DataDir\logs\poller.log, server.log and deploy.log"
Write-Host "Check they run: Get-ScheduledTask GameTracker*  (State: Running)"
