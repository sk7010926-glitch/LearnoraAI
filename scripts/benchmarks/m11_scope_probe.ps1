param([int]$Seconds = 30)
# Read-only, sampled evidence. This is not an attempted-connection or process-attributed file trace.
$ErrorActionPreference = 'Stop'
$ports = @(8000, 11434)
$listeners = @(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in $ports })
$owners = @($listeners | Select-Object -ExpandProperty OwningProcess -Unique)
$external = New-Object 'System.Collections.Generic.List[object]'
$connections = 0
$samples = 0
$root = Join-Path $env:LOCALAPPDATA 'LearnoraAI'
$before = @(Get-ChildItem -LiteralPath $root -Force -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName.Substring($root.Length) })
$end = (Get-Date).AddSeconds($Seconds)
while ((Get-Date) -lt $end) {
    $rows = @(Get-NetTCPConnection -ErrorAction SilentlyContinue | Where-Object { $_.OwningProcess -in $owners -and $_.State -ne 'Listen' })
    foreach ($row in $rows) {
        $connections++
        if ($row.RemoteAddress -notin @('127.0.0.1', '::1', '0.0.0.0', '::', '')) {
            $external.Add([pscustomobject]@{Pid=$row.OwningProcess; RemoteAddress=$row.RemoteAddress; RemotePort=$row.RemotePort; State=$row.State})
        }
    }
    $samples++
    Start-Sleep -Milliseconds 250
}
$after = @(Get-ChildItem -LiteralPath $root -Force -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName.Substring($root.Length) })
[pscustomobject]@{
    Seconds=$Seconds; Samples=$samples; ListenerPids=$owners; ObservedConnections=$connections
    ObservedExternal=@($external | Select-Object -Unique Pid,RemoteAddress,RemotePort,State)
    AddedPrivateRootFiles=@($after | Where-Object { $_ -notin $before })
    RemovedPrivateRootFiles=@($before | Where-Object { $_ -notin $after })
    Method='read-only sampled TCP table and private-root filename snapshot; misses attempts between samples, DNS, file writes and child PIDs'
} | ConvertTo-Json -Depth 4
