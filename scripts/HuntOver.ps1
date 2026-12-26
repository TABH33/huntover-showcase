# Starts Docker Desktop if needed, brings HuntOver up, waits for the API, shows the tray icon and
# opens the dashboard (-NoBrowser skips the last step).
param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'HuntOver-common.ps1')

$DockerStartSeconds = 240
$ApiStartSeconds = 180

function Test-ApiHealthy {
    try {
        return (Invoke-WebRequest -Uri 'http://localhost:8000/health' -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200
    } catch { return $false }
}

try {
    if (-not (Test-DockerReady)) {
        if (-not (Test-Path $DockerDesktop)) { throw "Docker Desktop was not found at $DockerDesktop." }
        if (-not (Get-Process 'Docker Desktop' -ErrorAction SilentlyContinue)) { Start-Process $DockerDesktop }
        if (-not (Wait-Until { Test-DockerReady } $DockerStartSeconds)) {
            throw 'Docker Desktop did not become ready in time. Open it once and check that it is running.'
        }
    }
    Set-Location $RepoFolder
    & (Get-DockerPath) compose up -d
    if ($LASTEXITCODE -ne 0) { throw 'docker compose up failed.' }
    if (-not (Wait-Until { Test-ApiHealthy } $ApiStartSeconds)) {
        throw 'HuntOver did not answer on http://localhost:8000/health in time.'
    }
    Start-HiddenScript 'HuntOver-tray.ps1' | Out-Null
    if (-not $NoBrowser) { Start-Process $DashboardUrl }
} catch {
    Show-Problem $_.Exception.Message
    exit 1
}
