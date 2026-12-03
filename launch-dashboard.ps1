param(
    [string]$HostAddr = "127.0.0.1",
    [int]$Port = 8765
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$HealthUrl = "http://${HostAddr}:${Port}/health"
$DashboardUrl = "http://${HostAddr}:${Port}/"
$ErrLog = Join-Path $Root "data\daemon.stderr.log"

function Test-SwarmHealth {
    try {
        $resp = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 2 -ErrorAction Stop
        return ($resp.ok -eq $true)
    } catch {
        return $false
    }
}

try {
    if (-not (Test-SwarmHealth)) {
        & (Join-Path $Root "start-swarm-daemon.ps1") -Background -HostAddr $HostAddr -Port $Port | Out-Null
    }
    Start-Process $DashboardUrl
} catch {
    Add-Type -AssemblyName System.Windows.Forms
    $msg = "启动 Codex 蜂群后台服务失败：`n$($_.Exception.Message)`n`n请检查日志：$ErrLog"
    [System.Windows.Forms.MessageBox]::Show($msg, "Codex 蜂群协作看板", [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Error) | Out-Null
    exit 1
}
