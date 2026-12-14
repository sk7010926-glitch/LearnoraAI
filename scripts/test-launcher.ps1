$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'launcher-lib.ps1')
$count = 0
function Assert-Equal($Expected, $Actual, [string]$Name) {
    if ($Expected -ne $Actual) { throw "$Name failed: expected $Expected, got $Actual" }
    $script:count++
}

$paths = Get-LearnoraPaths
Assert-Equal 'ready' (Get-LauncherPreflight $paths) 'installed files'
Assert-Equal 'missing_python' (Get-LauncherPreflight ([pscustomobject]@{ Python = (Join-Path $PSScriptRoot 'missing-python.exe'); Index = $paths.Index })) 'missing Python'
Assert-Equal 'missing_assets' (Get-LauncherPreflight ([pscustomobject]@{ Python = $paths.Python; Index = (Join-Path $PSScriptRoot 'missing-index.html') })) 'missing build'
Assert-Equal 'limited' (Get-OllamaAction 'missing' $false) 'missing Ollama'
Assert-Equal 'start' (Get-OllamaAction 'missing' $true) 'installed Ollama'
Assert-Equal 'limited' (Get-OllamaAction 'model_missing' $true) 'missing model'
Assert-Equal 'reuse' (Get-OllamaAction 'verified' $true) 'verified reuse'
Assert-Equal 'refuse' (Get-OllamaAction 'unsafe_binding' $true) 'unsafe binding'
Assert-Equal 'refuse' (Get-OllamaAction 'unverified_process' $true) 'foreign process'
Assert-Equal $false (Test-ModelIdentity @([pscustomobject]@{ name = 'gemma3:1b'; digest = 'wrong' })) 'wrong model digest'
Assert-Equal $true (Test-ModelIdentity @([pscustomobject]@{ name = 'gemma3:1b'; digest = $script:ModelDigest })) 'pinned model digest'
Assert-Equal $true (Test-CurrentUserProcess $PID) 'same-user process'
Write-Output "$count launcher checks passed."
