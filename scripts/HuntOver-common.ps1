# Shared helpers for the HuntOver launcher scripts (ASCII only: Windows PowerShell 5.1 reads BOM-less files as ANSI).
$RepoFolder = Split-Path -Parent $PSScriptRoot
$DockerBin = Join-Path $env:ProgramFiles 'Docker\Docker\resources\bin'
$DockerDesktop = Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'

function Get-DockerPath {
    $found = Get-Command docker.exe -ErrorAction SilentlyContinue
    if ($found) { return $found.Source }
    return (Join-Path $DockerBin 'docker.exe')
}

function Test-DockerReady {
    & (Get-DockerPath) info *> $null
    return ($LASTEXITCODE -eq 0)
}

function Wait-Until([scriptblock]$Condition, [int]$TimeoutSeconds, [int]$PauseSeconds = 3) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (& $Condition) { return $true }
        Start-Sleep -Seconds $PauseSeconds
    }
    return $false
}

function Show-Problem([string]$Message) {
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show($Message, 'HuntOver', 'OK', 'Warning') | Out-Null
}

function ConvertTo-LauncherName([string]$Prefix) {
    return $Prefix + 'Hunt' + [char]0x00D8 + 'ver'
}

$ApiRoot = 'http://localhost:8000'
$DashboardUrl = 'http://localhost:5173'

function Get-AutopilotStatus {
    # Returns the API's autopilot status, or $null when the API does not answer (stopped or starting).
    try {
        return Invoke-RestMethod -Uri "$ApiRoot/autopilot" -TimeoutSec 2
    } catch { return $null }
}

function Get-HuntOverState {
    $status = Get-AutopilotStatus
    if ($null -eq $status) { return 'Stopped' }
    if ($status.paused) { return 'Paused' }
    return 'Running'
}

function Set-AutopilotPaused([bool]$Paused) {
    $action = if ($Paused) { 'pause' } else { 'resume' }
    Invoke-RestMethod -Method Post -Uri "$ApiRoot/autopilot/$action" -TimeoutSec 5 | Out-Null
}

function Get-StartupShortcutPath {
    return (Join-Path ([Environment]::GetFolderPath('Startup')) ((ConvertTo-LauncherName '') + '.lnk'))
}

function Start-HiddenScript([string]$Script, [string[]]$Arguments = @()) {
    $path = Join-Path $PSScriptRoot $Script
    $list = @('-WindowStyle', 'Hidden', '-ExecutionPolicy', 'Bypass', '-File', "`"$path`"") + $Arguments
    return Start-Process -FilePath (Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe') `
        -ArgumentList $list -WindowStyle Hidden -PassThru
}
