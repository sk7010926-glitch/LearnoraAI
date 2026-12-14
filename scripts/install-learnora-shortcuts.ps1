param([switch]$Quiet)
$ErrorActionPreference = 'Stop'
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop -PathType Container)) { throw 'The current user Desktop is unavailable.' }
$shell = New-Object -ComObject WScript.Shell
$powershell = (Get-Command powershell.exe -ErrorAction Stop).Source
if (-not (Test-Path -LiteralPath $powershell -PathType Leaf)) { throw 'Windows PowerShell is unavailable.' }
$items = @(
    @{ Name = 'Learnora AI.lnk'; Script = 'start-learnora.ps1' },
    @{ Name = 'Exit Learnora AI.lnk'; Script = 'stop-learnora.ps1' }
)
foreach ($item in $items) {
    $scriptPath = Join-Path $PSScriptRoot $item.Script
    if (-not (Test-Path -LiteralPath $scriptPath -PathType Leaf)) { throw 'A launcher script is missing.' }
    $shortcutPath = Join-Path $desktop $item.Name
    if (Test-Path -LiteralPath $shortcutPath) { throw "A Desktop shortcut named '$($item.Name)' already exists. Rename it before installing Learnora shortcuts." }
}
foreach ($item in $items) {
    $scriptPath = Join-Path $PSScriptRoot $item.Script
    $shortcutPath = Join-Path $desktop $item.Name
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = $powershell
    $shortcut.Arguments = "-NoProfile -STA -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$scriptPath`""
    $shortcut.WorkingDirectory = (Split-Path -Parent $PSScriptRoot)
    $shortcut.Description = if ($item.Script -eq 'start-learnora.ps1') { 'Open local Learnora AI for synthetic documents' } else { 'Close only this Learnora AI launch' }
    $shortcut.Save()
}
if (-not $Quiet) { Write-Output 'Learnora AI and Exit Learnora AI shortcuts are ready on this user Desktop.' }
