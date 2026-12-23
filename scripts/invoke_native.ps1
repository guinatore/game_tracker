# Dot-sourced by the scripts that run programs (git, npm, pip): Invoke-Native.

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
