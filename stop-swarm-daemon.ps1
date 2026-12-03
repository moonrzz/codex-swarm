param(
    [string]$HostAddr = "127.0.0.1",
    [int]$Port = 8765
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$PidFile = Join-Path $Root "data\daemon.pid"

if (Test-Path $PidFile) {
    $pidText = (Get-Content $PidFile -Raw).Trim()
    if ($pidText -match '^\d+$') {
        $targetPid = [int]$pidText
        $proc = Get-Process -Id $targetPid -ErrorAction SilentlyContinue
        if ($proc) {
            Stop-Process -Id $targetPid -Force
            Write-Output "Stopped Codex Swarm Daemon (PID $targetPid)."
        } else {
            Write-Output "Process PID $targetPid is not running."
        }
    }
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
} else {
    Write-Output "No daemon.pid found at $PidFile."
}
