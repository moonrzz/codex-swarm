param(
    [switch]$Background,
    [string]$HostAddr = "127.0.0.1",
    [int]$Port = 8765,
    [switch]$NoNotify
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$DataDir = Join-Path $Root "data"
$PidFile = Join-Path $DataDir "daemon.pid"
$OutLog = Join-Path $DataDir "daemon.stdout.log"
$ErrLog = Join-Path $DataDir "daemon.stderr.log"
$HealthUrl = "http://${HostAddr}:${Port}/health"

New-Item -ItemType Directory -Force -Path $DataDir | Out-Null

function Test-SwarmHealth {
    try {
        $resp = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 2 -ErrorAction Stop
        return ($resp.ok -eq $true)
    } catch {
        return $false
    }
}

if (Test-SwarmHealth) {
    Write-Output "Codex Swarm Daemon is already running at http://${HostAddr}:${Port}/ (MCP: http://${HostAddr}:${Port}/mcp)"
    exit 0
}

$PythonExe = (Get-Command python -ErrorAction Stop).Source
$PyArgs = @("-m", "codex_swarm", "--host", $HostAddr, "--port", "$Port", "--data-dir", $DataDir, "--pid-file", $PidFile)
if ($NoNotify) {
    $PyArgs += "--no-notify"
}

if ($Background) {
    $proc = Start-Process -FilePath $PythonExe `
        -ArgumentList $PyArgs `
        -WorkingDirectory $Root `
        -WindowStyle Hidden `
        -RedirectStandardOutput $OutLog `
        -RedirectStandardError $ErrLog `
        -PassThru

    $deadline = (Get-Date).AddSeconds(20)
    $ready = $false
    while ((Get-Date) -lt $deadline) {
        if ($proc.HasExited) {
            $errText = if (Test-Path $ErrLog) { Get-Content $ErrLog -Tail 30 | Out-String } else { "" }
            throw "Codex Swarm Daemon exited early (code $($proc.ExitCode)).`n$errText"
        }
        if (Test-SwarmHealth) {
            $ready = $true
            break
        }
        Start-Sleep -Milliseconds 400
    }
    if (-not $ready) {
        throw "Timed out waiting for Codex Swarm Daemon at $HealthUrl. Check $ErrLog"
    }
    Write-Output "Codex Swarm Daemon started in background (PID $($proc.Id))."
    Write-Output "Dashboard: http://${HostAddr}:${Port}/"
    Write-Output "MCP URL:   http://${HostAddr}:${Port}/mcp"
} else {
    Push-Location $Root
    try {
        & $PythonExe @PyArgs
    } finally {
        Pop-Location
    }
}
