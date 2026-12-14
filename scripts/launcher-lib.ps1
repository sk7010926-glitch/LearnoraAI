# Local launcher helpers. No document data or credentials are written to disk.
Add-Type -AssemblyName System.Net.Http
$script:LearnoraPort = 8000
$script:OllamaPort = 11434
$script:ModelName = 'gemma3:1b'
$script:ModelDigest = '97558784bdc9175075a72655bf360b15da17df6b3b9e5182af9f8c0c8e58ba7c'

function Get-LearnoraPaths {
    $root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
    [pscustomobject]@{
        Root = $root
        Python = Join-Path $root 'backend\.venv\Scripts\python.exe'
        Index = Join-Path $root 'frontend\dist\index.html'
        Ollama = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
    }
}

function Get-LauncherPreflight($Paths) {
    if (-not (Test-Path -LiteralPath $Paths.Python -PathType Leaf)) { return 'missing_python' }
    if (-not (Test-Path -LiteralPath $Paths.Index -PathType Leaf)) { return 'missing_assets' }
    return 'ready'
}

function Get-OllamaAction([string]$State, [bool]$ExecutableExists) {
    if ($State -in @('unsafe_binding', 'unverified_process')) { return 'refuse' }
    if ($State -eq 'missing') { return $(if ($ExecutableExists) { 'start' } else { 'limited' }) }
    if ($State -eq 'verified') { return 'reuse' }
    return 'limited'
}

function Get-LoopbackPortState([int]$Port) {
    $listeners = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
    if (-not $listeners.Count) { return [pscustomobject]@{ Found = $false; Safe = $true; OwnerPid = 0 } }
    $owners = @($listeners | Select-Object -ExpandProperty OwningProcess -Unique)
    $safe = $owners.Count -eq 1 -and @($listeners | Where-Object { $_.LocalAddress -ne '127.0.0.1' }).Count -eq 0
    [pscustomobject]@{ Found = $true; Safe = $safe; OwnerPid = $(if ($safe) { [int]$owners[0] } else { 0 }) }
}

function Get-ProcessExecutable([int]$ProcessId) {
    try { return [Diagnostics.Process]::GetProcessById($ProcessId).MainModule.FileName } catch { return $null }
}

function Test-CurrentUserProcess([int]$ProcessId) {
    try {
        $process = Get-CimInstance Win32_Process -Filter "ProcessId = $ProcessId" -ErrorAction Stop
        $owner = Invoke-CimMethod -InputObject $process -MethodName GetOwner -ErrorAction Stop
        $name = "$($owner.Domain)\$($owner.User)"
        return $owner.ReturnValue -eq 0 -and [string]::Equals($name, [Security.Principal.WindowsIdentity]::GetCurrent().Name, [StringComparison]::OrdinalIgnoreCase)
    } catch { return $false }
}

function Test-OwnedBackendListener([int]$LauncherPid, [int]$ListenerPid) {
    try {
        $process = Get-CimInstance Win32_Process -Filter "ProcessId = $ListenerPid" -ErrorAction Stop
        return $null -ne $process -and $process.ParentProcessId -eq $LauncherPid -and
            $process.ExecutablePath -like '*\python.exe' -and
            $process.CommandLine -like '*-m backend.app.main --production*'
    } catch { return $false }
}

function Invoke-LocalHttp([int]$Port, [string]$Path, [string]$Method = 'GET', [hashtable]$Headers = @{}) {
    $handler = [System.Net.Http.HttpClientHandler]::new()
    $handler.UseProxy = $false
    $handler.AllowAutoRedirect = $false
    $client = [System.Net.Http.HttpClient]::new($handler)
    $client.Timeout = [TimeSpan]::FromSeconds(3)
    $request = [System.Net.Http.HttpRequestMessage]::new([System.Net.Http.HttpMethod]::new($Method), "http://127.0.0.1:$Port$Path")
    foreach ($name in $Headers.Keys) { [void]$request.Headers.TryAddWithoutValidation($name, [string]$Headers[$name]) }
    try {
        $response = $client.SendAsync($request).GetAwaiter().GetResult()
        try {
            $body = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
            if ($body.Length -gt 262144) { throw 'Local response exceeded the verification limit.' }
            [pscustomobject]@{ Code = [int]$response.StatusCode; Body = $body; Headers = $response.Headers }
        } finally { $response.Dispose() }
    } finally { $request.Dispose(); $client.Dispose(); $handler.Dispose() }
}

function Test-ModelIdentity($Models) {
    foreach ($item in @($Models)) {
        if (($item.name -eq $script:ModelName -or $item.model -eq $script:ModelName) -and $item.digest -eq $script:ModelDigest) { return $true }
    }
    return $false
}

function Get-OllamaStatus([string]$ExpectedExecutable) {
    $port = Get-LoopbackPortState $script:OllamaPort
    if (-not $port.Found) { return [pscustomobject]@{ State = 'missing'; OwnerPid = 0 } }
    if (-not $port.Safe) { return [pscustomobject]@{ State = 'unsafe_binding'; OwnerPid = 0 } }
    $actual = Get-ProcessExecutable $port.OwnerPid
    if (-not $actual -or -not (Test-CurrentUserProcess $port.OwnerPid) -or -not [string]::Equals([IO.Path]::GetFullPath($actual), [IO.Path]::GetFullPath($ExpectedExecutable), [StringComparison]::OrdinalIgnoreCase)) {
        return [pscustomobject]@{ State = 'unverified_process'; OwnerPid = $port.OwnerPid }
    }
    try {
        $reply = Invoke-LocalHttp $script:OllamaPort '/api/tags'
        if ($reply.Code -ne 200) { return [pscustomobject]@{ State = 'service_error'; OwnerPid = $port.OwnerPid } }
        $payload = $reply.Body | ConvertFrom-Json
        $state = if (Test-ModelIdentity $payload.models) { 'verified' } else { 'model_missing' }
        return [pscustomobject]@{ State = $state; OwnerPid = $port.OwnerPid }
    } catch { return [pscustomobject]@{ State = 'service_error'; OwnerPid = $port.OwnerPid } }
}

function Get-BackendReadiness {
    try {
        $root = Invoke-LocalHttp $script:LearnoraPort '/'
        if ($root.Code -ne 200 -or -not (@($root.Headers.GetValues('X-Learnora-App')) -contains '1')) { return $null }
        $headers = @{ Origin = 'http://127.0.0.1:8000'; 'Sec-Fetch-Site' = 'same-origin'; 'X-Learnora-Bootstrap' = '1' }
        $session = Invoke-LocalHttp $script:LearnoraPort '/api/v1/session' 'POST' $headers
        if ($session.Code -ne 200) { return $null }
        $token = ($session.Body | ConvertFrom-Json).token
        $headers.Remove('X-Learnora-Bootstrap')
        $headers['Authorization'] = "Bearer $token"
        $state = Invoke-LocalHttp $script:LearnoraPort '/api/v1/readiness' 'GET' $headers
        if ($state.Code -ne 200) { return $null }
        return ($state.Body | ConvertFrom-Json)
    } catch { return $null }
}

function Start-OwnedProcess([string]$Executable, [string]$Arguments, [string]$WorkingDirectory, [bool]$RedirectInput, [hashtable]$Environment = @{}) {
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName = $Executable
    $info.Arguments = $Arguments
    $info.WorkingDirectory = $WorkingDirectory
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardInput = $RedirectInput
    foreach ($name in $Environment.Keys) { $info.EnvironmentVariables[$name] = [string]$Environment[$name] }
    $process = [Diagnostics.Process]::new()
    $process.StartInfo = $info
    if (-not $process.Start()) { throw 'The local service could not start.' }
    return $process
}

function Stop-OwnedProcess($Process, [bool]$Graceful) {
    if ($null -eq $Process) { return }
    try {
        if (-not $Process.HasExited) {
            if ($Graceful) {
                try { $Process.StandardInput.WriteLine('stop'); $Process.StandardInput.Flush() } catch { }
                if (-not $Process.WaitForExit(5000)) { $Process.Kill(); [void]$Process.WaitForExit(3000) }
            } else { $Process.Kill(); [void]$Process.WaitForExit(3000) }
        }
    } finally { $Process.Dispose() }
}

function Get-LearnoraSignalNames {
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    [pscustomobject]@{ Mutex = "Local\LearnoraAI-$sid"; Stop = "Local\LearnoraAI-Stop-$sid" }
}
