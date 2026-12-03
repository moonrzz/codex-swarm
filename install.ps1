param(
    [string]$HostAddr = "127.0.0.1",
    [int]$Port = 8765,
    [bool]$DesktopShortcut = $true
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

# 1. Install $swarm Skill into %USERPROFILE%\.agents\skills\swarm\SKILL.md
$SkillSrc = Join-Path $Root "skills\swarm\SKILL.md"
$SkillDstDir = Join-Path $env:USERPROFILE ".agents\skills\swarm"
$SkillDst = Join-Path $SkillDstDir "SKILL.md"
New-Item -ItemType Directory -Force -Path $SkillDstDir | Out-Null

$skillContent = [System.IO.File]::ReadAllText($SkillSrc, [System.Text.UTF8Encoding]::new($false))
$skillContent = $skillContent.Replace("{{SWARM_ROOT}}", $Root)
[System.IO.File]::WriteAllText($SkillDst, $skillContent, [System.Text.UTF8Encoding]::new($false))
Write-Output "Installed skill: $SkillDst"

# 2. Register [mcp_servers.swarm_board] in %USERPROFILE%\.codex\config.toml
$CodexDir = Join-Path $env:USERPROFILE ".codex"
$CfgPath = Join-Path $CodexDir "config.toml"
New-Item -ItemType Directory -Force -Path $CodexDir | Out-Null

if (Test-Path $CfgPath) {
    $BakPath = Join-Path $CodexDir "config.toml.bak"
    if (-not (Test-Path $BakPath)) {
        Copy-Item $CfgPath $BakPath
        Write-Output "Backed up config.toml to $BakPath"
    }
    $raw = [System.IO.File]::ReadAllText($CfgPath, [System.Text.UTF8Encoding]::new($false))
} else {
    $raw = ""
}

if ($raw -match '\[mcp_servers\.swarm_board\]') {
    Write-Output "[mcp_servers.swarm_board] already configured in $CfgPath"
} else {
    $block = @"
[mcp_servers.swarm_board]
url = "http://${HostAddr}:${Port}/mcp"
tool_timeout_sec = 300
startup_timeout_sec = 15
default_tools_approval_mode = "approve"
"@
    $prefix = if ($raw.TrimEnd().Length -gt 0) { $raw.TrimEnd() + "`r`n`r`n" } else { "" }
    [System.IO.File]::WriteAllText($CfgPath, $prefix + $block.Trim() + "`r`n", [System.Text.UTF8Encoding]::new($false))
    Write-Output "Added [mcp_servers.swarm_board] to $CfgPath"
}

# 3. Optional Windows Desktop shortcut
if ($DesktopShortcut) {
    $Desktop = [Environment]::GetFolderPath("Desktop")
    if (Test-Path $Desktop) {
        $LnkPath = Join-Path $Desktop "Codex 蜂群看板.lnk"
        $VbsPath = Join-Path $Root "launch-dashboard-silent.vbs"
        $IconPath = Join-Path $Root "assets\swarm-icon.ico"
        $Wsh = New-Object -ComObject WScript.Shell
        $Sc = $Wsh.CreateShortcut($LnkPath)
        $Sc.TargetPath = "$env:SystemRoot\System32\wscript.exe"
        $Sc.Arguments = "`"$VbsPath`""
        $Sc.WorkingDirectory = $Root
        if (Test-Path $IconPath) {
            $Sc.IconLocation = "$IconPath,0"
        }
        $Sc.Description = "一键启动 Codex 蜂群后台服务并打开简体中文协作看板"
        $Sc.Save()
        Write-Output "Created Desktop shortcut: $LnkPath"
    }
}

Write-Output ""
Write-Output "Installation complete! Restart Codex Desktop App / CLI and run `$swarm <task>`."
