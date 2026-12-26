# Stops the HuntOver containers (data stays in the data folder).
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'HuntOver-common.ps1')

try {
    Set-Location $RepoFolder
    & (Get-DockerPath) compose stop
    if ($LASTEXITCODE -ne 0) { throw 'docker compose stop failed.' }
} catch {
    Show-Problem $_.Exception.Message
    exit 1
}
