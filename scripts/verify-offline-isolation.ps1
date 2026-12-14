<#
.SYNOPSIS
Authorized two-terminal offline isolation and kernel/DNS/file ETW verification for LearnoraAI (NFR-01, NFR-02, NFR-03).

.DESCRIPTION
Separates elevated monitoring (Windows Firewall + ETW) from the standard-user LearnoraAI workload so storage ACLs,
ownership checks (guard.py), Antigravity, unrelated applications, and personal browser sessions remain intact.

Modes:
  (default)    Non-elevated dry run: discovers executables, checks active conflicts, prints exact rules and steps.
  -Execute     Elevated monitoring mode: creates scoped IPv4/IPv6 outbound blocks and starts ETW, waits for the
               standard-user workload in a separate non-elevated terminal, then cleans up and verifies teardown.
  -Cleanup     Elevated recovery mode: unconditionally stops LearnoraAI-Offline-ETW and removes any leftover
               LearnoraAI-Temp-Offline-Verify firewall rules after an interrupted session.
#>
param(
    [string]$OutDir = (Join-Path $env:LOCALAPPDATA 'LearnoraAI-Audit'),
    [switch]$Execute,
    [switch]$Cleanup,
    [switch]$IncludeChrome,
    [switch]$ForceChrome,
    [ValidateRange(0, 3600)]
    [int]$DurationSeconds = 0
)

$ErrorActionPreference = 'Stop'
$script:RepoRoot = Split-Path -Parent $PSScriptRoot
$script:RuleGroup = 'LearnoraAI-Temp-Offline-Verify'
$script:TraceName = 'LearnoraAI-Offline-ETW'
$script:IPv4NonLoopback = @('0.0.0.0-126.255.255.255', '128.0.0.0-255.255.255.255')
$script:IPv6NonLoopback = @('::/128', '::2-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff')
$script:Providers = @(
    'Microsoft-Windows-DNS-Client',
    'Microsoft-Windows-Kernel-Network',
    'Microsoft-Windows-Kernel-File',
    'Microsoft-Windows-Winsock-AFD'
)

function Test-IsElevated {
    $principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Get-LearnoraTargetExecutables([bool]$WithChrome) {
    $targets = New-Object 'System.Collections.Generic.List[object]'
    $seen = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)

    function Add-Target([string]$Role, [string]$Path) {
        if (-not $Path -or -not (Test-Path -LiteralPath $Path -PathType Leaf)) { return }
        $full = [IO.Path]::GetFullPath($Path)
        if ($seen.Add($full)) {
            $targets.Add([pscustomobject]@{ Role = $Role; Path = $full })
        }
    }

    $venvPython = Join-Path $script:RepoRoot 'backend\.venv\Scripts\python.exe'
    Add-Target 'backend_venv_python' $venvPython
    if (Test-Path -LiteralPath $venvPython -PathType Leaf) {
        try {
            $basePy = (& $venvPython -B -c "import sys; print(sys._base_executable)" 2>$null | Select-Object -First 1).Trim()
            Add-Target 'worker_base_python' $basePy
        } catch { }
    }

    $ollamaExe = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
    if (-not (Test-Path -LiteralPath $ollamaExe -PathType Leaf)) {
        $cmd = Get-Command ollama.exe -ErrorAction SilentlyContinue
        if ($cmd) { $ollamaExe = $cmd.Source }
    }
    if (-not (Test-Path -LiteralPath $ollamaExe -PathType Leaf)) {
        $runningOllama = Get-CimInstance Win32_Process -Filter "Name = 'ollama.exe'" -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($runningOllama -and $runningOllama.ExecutablePath) { $ollamaExe = $runningOllama.ExecutablePath }
    }
    Add-Target 'ollama_service' $ollamaExe

    if ($ollamaExe -and (Test-Path -LiteralPath $ollamaExe -PathType Leaf)) {
        $ollamaRoot = Split-Path -Parent $ollamaExe
        foreach ($runner in @(Get-ChildItem -LiteralPath $ollamaRoot -Recurse -Filter 'llama-server.exe' -File -ErrorAction SilentlyContinue)) {
            Add-Target 'model_runner' $runner.FullName
        }
    }
    foreach ($runningRunner in @(Get-CimInstance Win32_Process -Filter "Name = 'llama-server.exe'" -ErrorAction SilentlyContinue)) {
        if ($runningRunner.ExecutablePath) { Add-Target 'model_runner' $runningRunner.ExecutablePath }
    }

    if ($WithChrome) {
        foreach ($candidate in @(
            (Join-Path ${env:ProgramFiles} 'Google\Chrome\Application\chrome.exe'),
            (Join-Path ${env:ProgramFiles(x86)} 'Google\Chrome\Application\chrome.exe'),
            (Join-Path $env:LOCALAPPDATA 'Google\Chrome\Application\chrome.exe')
        )) {
            if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf)) {
                Add-Target 'isolated_chrome' $candidate
                break
            }
        }
    }
    return $targets
}

function Get-RunningConflicts($Targets) {
    $conflicts = New-Object 'System.Collections.Generic.List[object]'
    $targetPaths = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    foreach ($t in $Targets) { [void]$targetPaths.Add($t.Path) }
    foreach ($proc in @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)) {
        if ($proc.ExecutablePath -and $targetPaths.Contains([IO.Path]::GetFullPath($proc.ExecutablePath))) {
            $conflicts.Add([pscustomobject]@{
                ProcessId = $proc.ProcessId
                Name = $proc.Name
                Path = $proc.ExecutablePath
            })
        }
    }
    return $conflicts
}

function Invoke-IsolationCleanup {
    $errors = New-Object 'System.Collections.Generic.List[string]'
    $traceStopped = $false
    try {
        $null = & logman.exe query $script:TraceName -ets 2>$null
        if ($LASTEXITCODE -eq 0) {
            $null = & logman.exe stop $script:TraceName -ets 2>&1
            if ($LASTEXITCODE -eq 0) { $traceStopped = $true }
            else { $errors.Add("Failed to stop ETW trace $script:TraceName (exit $LASTEXITCODE).") }
        }
    } catch {
        $errors.Add("ETW cleanup exception: $($_.Exception.Message)")
    }

    $rulesRemoved = 0
    try {
        $existing = @(Get-NetFirewallRule -Group $script:RuleGroup -ErrorAction SilentlyContinue)
        if ($existing.Count -gt 0) {
            Remove-NetFirewallRule -Group $script:RuleGroup -ErrorAction Stop
            $rulesRemoved = $existing.Count
        }
    } catch {
        $errors.Add("Firewall cleanup exception: $($_.Exception.Message)")
    }

    $remainingRules = @(Get-NetFirewallRule -Group $script:RuleGroup -ErrorAction SilentlyContinue)
    $null = & logman.exe query $script:TraceName -ets 2>$null
    $traceStillActive = ($LASTEXITCODE -eq 0)

    [pscustomobject]@{
        TraceStopped = $traceStopped
        TraceStillActive = $traceStillActive
        RulesRemoved = $rulesRemoved
        RemainingRules = $remainingRules.Count
        Errors = @($errors)
    }
}

$isAdmin = Test-IsElevated
$targets = Get-LearnoraTargetExecutables ([bool]$IncludeChrome)
$conflicts = Get-RunningConflicts $targets
$leftoverRules = @(Get-NetFirewallRule -Group $script:RuleGroup -ErrorAction SilentlyContinue)

if ($Cleanup) {
    if (-not $isAdmin) {
        throw "Administrator privileges are required to clean up firewall rules and ETW sessions."
    }
    $clean = Invoke-IsolationCleanup
    $clean | ConvertTo-Json -Depth 3
    if ($clean.TraceStillActive -or $clean.RemainingRules -gt 0 -or $clean.Errors.Count -gt 0) {
        exit 1
    }
    exit 0
}

if (-not $Execute) {
    Write-Output "=== LearnoraAI Offline Isolation Dry Run ==="
    Write-Output "Elevated session: $isAdmin"
    Write-Output "Firewall rule group: $script:RuleGroup (IPv4 + IPv6 non-loopback block; 127.0.0.1 and ::1 allowed)"
    Write-Output "ETW trace name: $script:TraceName"
    Write-Output "ETW providers: $($script:Providers -join ', ')"
    Write-Output "ETW output directory (outside private root and repo): $OutDir"
    Write-Output "Leftover firewall rules currently present: $($leftoverRules.Count)"
    Write-Output ""
    Write-Output "Discovered target executables ($($targets.Count)):"
    foreach ($t in $targets) {
        Write-Output "  - [$($t.Role)] $($t.Path)"
    }
    if (-not $IncludeChrome) {
        Write-Output "  - [browser] chrome.exe NOT blocked globally by default so personal browser sessions are undisturbed;"
        Write-Output "    m11_privacy_audit.py launches isolated headless Chrome with --host-resolver-rules='MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'."
        Write-Output "    Pass -IncludeChrome only when no personal Chrome windows are open."
    }
    if ($conflicts.Count -gt 0) {
        Write-Output ""
        Write-Output "Currently running processes matching target executables:"
        foreach ($c in $conflicts) {
            Write-Output "  - PID $($c.ProcessId) ($($c.Name)): $($c.Path)"
        }
    }
    Write-Output ""
    Write-Output "Two-terminal execution procedure (preserves standard-user storage ACLs):"
    Write-Output "  1. Elevated Admin PowerShell: powershell -ExecutionPolicy Bypass -File scripts/verify-offline-isolation.ps1 -Execute"
    Write-Output "  2. Standard-User PowerShell:  backend/.venv/Scripts/python.exe -B -u scripts/benchmarks/m11_privacy_audit.py"
    Write-Output "  3. Return to Admin PowerShell and press Enter to stop ETW, remove temporary rules, and verify cleanup."
    Write-Output "Interrupted recovery command (Admin PowerShell):"
    Write-Output "  powershell -ExecutionPolicy Bypass -File scripts/verify-offline-isolation.ps1 -Cleanup"
    exit 0
}

if (-not $isAdmin) {
    throw "Administrator privileges are required for -Execute. Run dry-run without -Execute to inspect safely."
}
if ($targets.Count -eq 0) {
    throw "No Learnora target executables were discovered under $script:RepoRoot or Ollama."
}
if ($IncludeChrome -and -not $ForceChrome) {
    $chromeRunning = @(Get-Process chrome -ErrorAction SilentlyContinue)
    if ($chromeRunning.Count -gt 0) {
        throw "Personal Chrome processes are running ($($chromeRunning.Count)). Close Chrome first or omit -IncludeChrome (pass -ForceChrome to override)."
    }
}
if ($leftoverRules.Count -gt 0) {
    throw "Leftover rules exist in group $script:RuleGroup. Run with -Cleanup first."
}
$null = & logman.exe query $script:TraceName -ets 2>$null
if ($LASTEXITCODE -eq 0) {
    throw "ETW session $script:TraceName is already active. Run with -Cleanup first."
}

$resolvedOut = [IO.Path]::GetFullPath($OutDir)
$privateRoot = [IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA 'LearnoraAI'))
if ($resolvedOut.StartsWith($privateRoot, [StringComparison]::OrdinalIgnoreCase) -or
    $resolvedOut.StartsWith([IO.Path]::GetFullPath($script:RepoRoot), [StringComparison]::OrdinalIgnoreCase)) {
    throw "OutDir must stay outside both %LOCALAPPDATA%\LearnoraAI and the repository."
}

New-Item -ItemType Directory -Path $resolvedOut -Force | Out-Null
$etlPath = Join-Path $resolvedOut 'learnora-etw.etl'
$summaryPath = Join-Path $resolvedOut 'etw-summary.txt'

try {
    foreach ($t in $targets) {
        New-NetFirewallRule -DisplayName "$script:RuleGroup-$($t.Role)-IPv4" -Group $script:RuleGroup `
            -Direction Outbound -Action Block -Profile Any -Program $t.Path -RemoteAddress $script:IPv4NonLoopback -ErrorAction Stop | Out-Null
        New-NetFirewallRule -DisplayName "$script:RuleGroup-$($t.Role)-IPv6" -Group $script:RuleGroup `
            -Direction Outbound -Action Block -Profile Any -Program $t.Path -RemoteAddress $script:IPv6NonLoopback -ErrorAction Stop | Out-Null
    }
    $activeRules = @(Get-NetFirewallRule -Group $script:RuleGroup -ErrorAction Stop)
    if ($activeRules.Count -ne ($targets.Count * 2)) {
        throw "Expected $($targets.Count * 2) scoped firewall rules, found $($activeRules.Count)."
    }

    $logmanArgs = @('create', 'trace', $script:TraceName)
    foreach ($p in $script:Providers) { $logmanArgs += @('-p', $p) }
    $logmanArgs += @('-o', $etlPath, '-ets')
    $traceOut = & logman.exe @logmanArgs 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to start ETW session $($script:TraceName): $traceOut"
    }

    Write-Output "Elevated monitoring active ($($activeRules.Count) firewall rules, ETW session $script:TraceName)."
    Write-Output "In a SEPARATE NON-ELEVATED standard-user terminal, run:"
    Write-Output "  backend/.venv/Scripts/python.exe -B -u scripts/benchmarks/m11_privacy_audit.py"
    if ($DurationSeconds -gt 0) {
        Write-Output "Waiting $DurationSeconds seconds for standard-user workload..."
        Start-Sleep -Seconds $DurationSeconds
    } else {
        Read-Host "Press Enter after the standard-user workload completes"
    }
}
finally {
    $cleanupResult = Invoke-IsolationCleanup
    Write-Output "Cleanup result: TraceStillActive=$($cleanupResult.TraceStillActive), RulesRemoved=$($cleanupResult.RulesRemoved), RemainingRules=$($cleanupResult.RemainingRules)"
    if ($cleanupResult.Errors.Count -gt 0) {
        Write-Warning ($cleanupResult.Errors -join '; ')
    }
}

if (Test-Path -LiteralPath $etlPath -PathType Leaf) {
    $evts = @(Get-WinEvent -Path $etlPath -Oldest -ErrorAction SilentlyContinue)
    $byProvider = $evts | Group-Object ProviderName | Select-Object Name, Count
    @(
        "Captured ETW file: $etlPath"
        "Total events: $($evts.Count)"
        ($byProvider | Format-Table -AutoSize | Out-String)
    ) | Set-Content -LiteralPath $summaryPath -Encoding UTF8
    Write-Output "Wrote ETW summary to: $summaryPath (events: $($evts.Count))"
}
