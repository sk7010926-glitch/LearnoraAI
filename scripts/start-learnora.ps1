param(
    [switch]$NoBrowser,
    [switch]$NoTray,
    [int]$StartupTimeoutSeconds = 30
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'launcher-lib.ps1')
$paths = Get-LearnoraPaths
$names = Get-LearnoraSignalNames
$url = 'http://127.0.0.1:8000/'
$ownedOllama = $null
$backend = $null
$backendLauncherPid = 0
$backendWorkerPid = 0
$tray = $null
$stopSignal = $null
$mutex = $null
$acquired = $false
$exitCode = 0

function Show-LaunchMessage([string]$Text, [bool]$Failure) {
    if ($NoTray) { if ($Failure) { [Console]::Error.WriteLine($Text) } else { Write-Output $Text }; return }
    Add-Type -AssemblyName System.Windows.Forms
    $icon = if ($Failure) { [Windows.Forms.MessageBoxIcon]::Error } else { [Windows.Forms.MessageBoxIcon]::Information }
    [void][Windows.Forms.MessageBox]::Show($Text, 'Learnora AI', [Windows.Forms.MessageBoxButtons]::OK, $icon)
}

function Wait-LearnoraReady([int]$Seconds, [int]$ExpectedPid = 0, [bool]$RequireInference = $false) {
    $deadline = [DateTime]::UtcNow.AddSeconds($Seconds)
    $lastState = $null
    do {
        $port = Get-LoopbackPortState 8000
        if ($port.Found -and -not $port.Safe) { throw 'Port 8000 is not bound only to 127.0.0.1. Close the conflicting service and try again.' }
        if ($ExpectedPid -and $port.Found) {
            if (-not (Test-OwnedBackendListener $ExpectedPid $port.OwnerPid)) { throw 'Another program took port 8000. Close it and try again.' }
            $script:backendWorkerPid = $port.OwnerPid
        }
        if ($backend -and $backend.HasExited) { throw 'The Learnora service stopped during startup. Check the local Python environment and build, then retry.' }
        if ($port.Found) {
            $state = Get-BackendReadiness
            if ($state -and $state.storage -eq 'ready') {
                $lastState = $state
                if (-not $RequireInference -or $state.inference -eq 'ready') { return $state }
            }
            if ($state -and $state.storage -eq 'blocked') { throw 'Local storage is unavailable. Check the Learnora storage location and retry.' }
        }
        Start-Sleep -Milliseconds 250
    } while ([DateTime]::UtcNow -lt $deadline)
    if ($lastState) { return $lastState }
    throw 'Learnora did not become ready in time. Check local storage and the installed Python environment, then retry.'
}

try {
    if ($StartupTimeoutSeconds -lt 5 -or $StartupTimeoutSeconds -gt 120) { throw 'Use a startup timeout between 5 and 120 seconds.' }
    $mutex = [Threading.Mutex]::new($false, $names.Mutex)
    try { $acquired = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $acquired = $true }
    if (-not $acquired) {
        $state = Wait-LearnoraReady $StartupTimeoutSeconds
        if (-not $NoBrowser) { Start-Process -FilePath $url }
        if ($NoTray) { Show-LaunchMessage 'Learnora AI is already running. The existing local application is ready.' $false }
    } else {
        $preflight = Get-LauncherPreflight $paths
        if ($preflight -eq 'missing_python') { throw 'The local Python environment is missing. Restore the approved backend environment and try again.' }
        if ($preflight -eq 'missing_assets') { throw 'The production interface is missing. Run the approved frontend build and try again.' }
        $busy = Get-LoopbackPortState 8000
        if ($busy.Found) { throw 'Port 8000 is occupied by another process. Close that process before starting Learnora AI.' }
        $stopSignal = [Threading.EventWaitHandle]::new($false, [Threading.EventResetMode]::ManualReset, $names.Stop)
        [void]$stopSignal.Reset()

        $ollama = Get-OllamaStatus $paths.Ollama
        $ollamaAction = Get-OllamaAction $ollama.State (Test-Path -LiteralPath $paths.Ollama -PathType Leaf)
        if ($ollamaAction -eq 'refuse') {
            throw 'The Ollama port is owned by an unverified or non-loopback process. Close it before starting Learnora AI.'
        }
        if ($ollamaAction -eq 'start') {
            $ownedOllama = Start-OwnedProcess $paths.Ollama 'serve' (Split-Path -Parent $paths.Ollama) $false @{
                OLLAMA_NO_CLOUD = '1'; OLLAMA_HOST = '127.0.0.1:11434'
            }
            $end = [DateTime]::UtcNow.AddSeconds(15)
            do {
                Start-Sleep -Milliseconds 250
                $ollama = Get-OllamaStatus $paths.Ollama
            } while ($ollama.State -in @('missing', 'service_error') -and -not $ownedOllama.HasExited -and [DateTime]::UtcNow -lt $end)
            if ($ollama.State -in @('unsafe_binding', 'unverified_process')) {
                throw 'Ollama did not start with the approved local binding and executable. Close the conflicting service and retry.'
            }
        }

        $backend = Start-OwnedProcess $paths.Python '-B -m backend.app.main --production' $paths.Root $true @{
            LEARNORA_DEV_ORIGIN = '0'; PYTHONDONTWRITEBYTECODE = '1'
        }
        $backendLauncherPid = $backend.Id
        $waitForModel = $ollamaAction -in @('start', 'reuse') -and $ollama.State -ne 'model_missing'
        $state = Wait-LearnoraReady $StartupTimeoutSeconds $backend.Id $waitForModel
        if (-not $NoBrowser) { Start-Process -FilePath $url }
        if ($state.inference -ne 'ready') {
            Show-LaunchMessage 'Learnora AI is ready for synthetic document reading. Study tools are unavailable. Check the local Ollama service and the pinned Gemma 3 1B model; no download will start automatically.' $false
        } elseif ($NoTray) { Write-Output 'Learnora AI is ready on loopback.' }

        if (-not $NoTray) {
            Add-Type -AssemblyName System.Windows.Forms
            Add-Type -AssemblyName System.Drawing
            $tray = [Windows.Forms.NotifyIcon]::new()
            $tray.Icon = [Drawing.SystemIcons]::Application
            $tray.Text = 'Learnora AI - synthetic documents only'
            $menu = [Windows.Forms.ContextMenuStrip]::new()
            $openItem = [Windows.Forms.ToolStripMenuItem]::new('Open Learnora AI')
            $exitItem = [Windows.Forms.ToolStripMenuItem]::new('Exit Learnora AI')
            $openItem.Add_Click({ Start-Process -FilePath 'http://127.0.0.1:8000/' })
            $exitItem.Add_Click({ [void]$stopSignal.Set() })
            [void]$menu.Items.Add($openItem)
            [void]$menu.Items.Add($exitItem)
            $tray.ContextMenuStrip = $menu
            $tray.Visible = $true
        }
        while (-not $stopSignal.WaitOne(250)) {
            if ($backend.HasExited) { throw 'The Learnora service stopped unexpectedly. Start Learnora AI again to recover.' }
            if ($tray) { [Windows.Forms.Application]::DoEvents() }
        }
    }
} catch {
    $exitCode = 1
    Show-LaunchMessage $_.Exception.Message $true
} finally {
    if ($tray) { $tray.Visible = $false; $tray.Dispose() }
    Stop-OwnedProcess $backend $true
    if ($backendWorkerPid) {
        $remaining = Get-LoopbackPortState 8000
        if ($remaining.Found -and $remaining.OwnerPid -eq $backendWorkerPid -and (Test-OwnedBackendListener $backendLauncherPid $backendWorkerPid)) {
            Stop-Process -Id $backendWorkerPid -Force -ErrorAction SilentlyContinue
        }
    }
    Stop-OwnedProcess $ownedOllama $false
    if ($stopSignal) { $stopSignal.Dispose() }
    if ($acquired) { $mutex.ReleaseMutex() }
    if ($mutex) { $mutex.Dispose() }
}
exit $exitCode
