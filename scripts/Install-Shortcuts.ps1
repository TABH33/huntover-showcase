# Creates the "HuntOver" Desktop and Start menu shortcut (starts HuntOver if needed, then opens the dashboard)
# and removes the old "Stop HuntOver" shortcuts; stopping now lives in the tray menu.
# Run again after moving the repo folder.
# -Autostart On|Off adds or removes a Startup-folder shortcut that starts the tray icon at Windows login.
# An existing Startup shortcut is kept (and pointed at the tray icon) when -Autostart is left out.
param([ValidateSet('On', 'Off', 'Unchanged')][string]$Autostart = 'Unchanged')
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'HuntOver-common.ps1')

$Icon = Join-Path $RepoFolder 'assets\huntover.ico'
$Shell = New-Object -ComObject WScript.Shell

function New-Launcher([string]$Folder, [string]$Name, [string]$ScriptArguments) {
    $link = $Shell.CreateShortcut((Join-Path $Folder "$Name.lnk"))
    $link.TargetPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $link.Arguments = "-WindowStyle Hidden -ExecutionPolicy Bypass -File $ScriptArguments"
    $link.WorkingDirectory = $RepoFolder
    $link.IconLocation = $Icon
    $link.WindowStyle = 7
    $link.Save()
}

$startName = ConvertTo-LauncherName ''
$stopName = ConvertTo-LauncherName 'Stop '
$startMenu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
$startScript = '"' + (Join-Path $PSScriptRoot 'HuntOver.ps1') + '"'
foreach ($folder in @([Environment]::GetFolderPath('Desktop'), $startMenu)) {
    New-Launcher $folder $startName $startScript
    $oldStopLink = Join-Path $folder "$stopName.lnk"
    if (Test-Path $oldStopLink) { Remove-Item $oldStopLink }
}

$startupLink = Get-StartupShortcutPath
if ($Autostart -eq 'Unchanged' -and (Test-Path $startupLink)) { $Autostart = 'On' }
if ($Autostart -eq 'On') {
    $trayScript = '"' + (Join-Path $PSScriptRoot 'HuntOver-tray.ps1') + '" -AtLogin'
    New-Launcher ([Environment]::GetFolderPath('Startup')) $startName $trayScript
}
if ($Autostart -eq 'Off' -and (Test-Path $startupLink)) { Remove-Item $startupLink }
Write-Output ('Autostart at login: ' + (Test-Path $startupLink))
