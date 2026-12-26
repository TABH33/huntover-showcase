# Toggle: start HuntOver at Windows login. Usage: HuntOver-autostart.ps1 -Enable | -Disable
param([switch]$Enable, [switch]$Disable)
if ($Enable -eq $Disable) { Write-Output 'Use -Enable or -Disable.'; exit 1 }
& (Join-Path $PSScriptRoot 'Install-Shortcuts.ps1') -Autostart $(if ($Enable) { 'On' } else { 'Off' })
