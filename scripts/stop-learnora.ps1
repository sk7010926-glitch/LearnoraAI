param([switch]$Quiet)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'launcher-lib.ps1')
$names = Get-LearnoraSignalNames
$signal = $null
try {
    $signal = [Threading.EventWaitHandle]::OpenExisting($names.Stop)
    [void]$signal.Set()
    if (-not $Quiet) { Write-Output 'Learnora AI is closing. This leaves any pre-existing Ollama instance running.' }
} catch [Threading.WaitHandleCannotBeOpenedException] {
    if (-not $Quiet) { Write-Output 'Learnora AI is not running.' }
} finally {
    if ($signal) { $signal.Dispose() }
}
