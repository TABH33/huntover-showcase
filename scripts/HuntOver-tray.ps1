# System tray icon for HuntOver: open the dashboard, pause/resume autopilot, stop/start the containers.
# -AtLogin (used by the Startup shortcut) also brings HuntOver up if it is stopped, without opening a browser.
param([switch]$AtLogin)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'HuntOver-common.ps1')
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$RefreshMilliseconds = 10000
$TooltipLimit = 63
$Name = ConvertTo-LauncherName ''

$firstInstance = $false
$script:Guard = New-Object System.Threading.Mutex($true, 'Local\HuntOverTray', [ref]$firstInstance)
if (-not $firstInstance) { exit 0 }

$script:Working = $null
$script:WorkingLabel = ''

function Start-Work([string]$Label, [string]$Script, [string[]]$Arguments = @()) {
    $script:WorkingLabel = $Label
    $script:Working = Start-HiddenScript $Script $Arguments
}

function Get-DisplayState {
    if ($script:Working -and -not $script:Working.HasExited) { return $script:WorkingLabel }
    $script:Working = $null
    return (Get-HuntOverState)
}

function Open-Dashboard {
    if ((Get-DisplayState) -eq 'Stopped') { Start-Work 'Starting' 'HuntOver.ps1' } else { Start-Process $DashboardUrl }
}

$menu = New-Object System.Windows.Forms.ContextMenuStrip
$openItem = $menu.Items.Add("Open $Name")
$openItem.Font = New-Object System.Drawing.Font($openItem.Font, [System.Drawing.FontStyle]::Bold)
$pauseItem = $menu.Items.Add('Pause autopilot')
$menu.Items.Add('-') | Out-Null
$stopItem = $menu.Items.Add('Stop')
$startItem = $menu.Items.Add('Start')
$menu.Items.Add('-') | Out-Null
$loginItem = New-Object System.Windows.Forms.ToolStripMenuItem('Start at login')
$loginItem.CheckOnClick = $false
$menu.Items.Add($loginItem) | Out-Null
$quitItem = $menu.Items.Add('Quit tray')

$notify = New-Object System.Windows.Forms.NotifyIcon
$notify.Icon = New-Object System.Drawing.Icon (Join-Path $RepoFolder 'assets\huntover.ico')
$notify.ContextMenuStrip = $menu
$notify.Visible = $true

function Update-Tray {
    $state = Get-DisplayState
    $text = "${Name}: $state"
    $notify.Text = $text.Substring(0, [Math]::Min($text.Length, $TooltipLimit))
    $idle = ($null -eq $script:Working)
    $pauseItem.Text = if ($state -eq 'Paused') { 'Resume autopilot' } else { 'Pause autopilot' }
    $pauseItem.Enabled = $idle -and ($state -eq 'Running' -or $state -eq 'Paused')
    $stopItem.Enabled = $idle -and ($state -eq 'Running' -or $state -eq 'Paused')
    $startItem.Enabled = $idle -and ($state -eq 'Stopped')
    $loginItem.Checked = Test-Path (Get-StartupShortcutPath)
}

$openItem.add_Click({ Open-Dashboard })
$notify.add_DoubleClick({ Open-Dashboard })
$pauseItem.add_Click({
    try { Set-AutopilotPaused ((Get-HuntOverState) -eq 'Running') } catch { Show-Problem $_.Exception.Message }
    Update-Tray
})
$stopItem.add_Click({ Start-Work 'Stopping' 'HuntOver-stop.ps1'; Update-Tray })
$startItem.add_Click({ Start-Work 'Starting' 'HuntOver.ps1' @('-NoBrowser'); Update-Tray })
$loginItem.add_Click({
    $mode = if ($loginItem.Checked) { 'Off' } else { 'On' }
    & (Join-Path $PSScriptRoot 'Install-Shortcuts.ps1') -Autostart $mode | Out-Null
    Update-Tray
})
$menu.add_Opening({ Update-Tray })
$quitItem.add_Click({
    $notify.Visible = $false
    $notify.Dispose()
    [System.Windows.Forms.Application]::Exit()
})

$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = $RefreshMilliseconds
$timer.add_Tick({ Update-Tray })
$timer.Start()

if ($AtLogin -and (Get-HuntOverState) -eq 'Stopped') { Start-Work 'Starting' 'HuntOver.ps1' @('-NoBrowser') }
Update-Tray
[System.Windows.Forms.Application]::Run()
$script:Guard.ReleaseMutex()
