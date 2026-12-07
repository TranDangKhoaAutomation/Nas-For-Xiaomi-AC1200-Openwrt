# My Nas - Copyright (c) Trần Đăng Khoa
param(
    [switch]$Restore,
    [switch]$Inspect,
    [string]$StateDirectory = (Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'MyNas\ExplorerSMB')
)
$ErrorActionPreference = 'Stop'
$nasWork = $StateDirectory
$backupPath = Join-Path $nasWork 'before.json'
$resultPath = Join-Path $nasWork 'result.json'
$fields = @('EnableBandwidthThrottling','FileInfoCacheEntriesMax','DirectoryCacheEntriesMax','DirectoryCacheEntrySizeMax','FileInfoCacheLifetime','DirectoryCacheLifetime','FileNotFoundCacheLifetime','EnableLargeMtu','EnableMultiChannel','RequireSecuritySignature','EnableSecuritySignature')
$old = $null
$modified = $false
if ($Restore -and $Inspect) { throw 'Choose either -Inspect or -Restore.' }
if ($Inspect) {
    [ordered]@{action='inspect'; current=(Get-SmbClientConfiguration | Select-Object -Property $fields); state_directory=$StateDirectory} | ConvertTo-Json -Depth 4
    return
}
try {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Windows requires administrator rights for SMB client performance settings.'
    }
    [IO.Directory]::CreateDirectory($nasWork) | Out-Null
    $old = Get-SmbClientConfiguration | Select-Object -Property $fields
    if ($Restore -and -not (Test-Path -LiteralPath $backupPath)) {
        throw 'No original SMB settings backup exists in the selected state directory.'
    }
    if (-not $Restore -and -not (Test-Path -LiteralPath $backupPath)) {
        $old | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $backupPath -Encoding UTF8
    }
    $target = @{
        EnableBandwidthThrottling = $false
        FileInfoCacheEntriesMax = [uint32]4096
        DirectoryCacheEntriesMax = [uint32]128
        DirectoryCacheEntrySizeMax = [uint32]262144
    }
    if ($Restore) {
        $baseline = Get-Content -LiteralPath $backupPath -Raw | ConvertFrom-Json
        foreach ($name in @($target.Keys)) { $target[$name] = $baseline.$name }
    }
    $modified = $true
    Set-SmbClientConfiguration @target -Confirm:$false -ErrorAction Stop
    $after = Get-SmbClientConfiguration | Select-Object -Property $fields
    foreach ($name in $target.Keys) {
        if ($after.$name -ne $target[$name]) { throw "SMB setting was not applied: $name" }
    }
    foreach ($name in @('FileInfoCacheLifetime','DirectoryCacheLifetime','FileNotFoundCacheLifetime','EnableLargeMtu','EnableMultiChannel','RequireSecuritySignature','EnableSecuritySignature')) {
        if ($old.$name -ne $after.$name) { throw "An unrelated SMB setting changed: $name" }
    }
    $action = 'apply'
    if ($Restore) { $action = 'restore' }
    $result = [ordered]@{success=$true; action=$action; at=(Get-Date).ToString('o'); before=$old; after=$after; restarted_services=$false}
    $result | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $resultPath -Encoding UTF8
    $result | ConvertTo-Json -Depth 5 | Write-Output
} catch {
    $message = $_.Exception.Message
    $rolledBack = $false
    if ($modified -and $null -ne $old) {
        try {
            Set-SmbClientConfiguration -EnableBandwidthThrottling $old.EnableBandwidthThrottling -FileInfoCacheEntriesMax $old.FileInfoCacheEntriesMax -DirectoryCacheEntriesMax $old.DirectoryCacheEntriesMax -DirectoryCacheEntrySizeMax $old.DirectoryCacheEntrySizeMax -Confirm:$false -ErrorAction Stop
            $rolledBack = $true
        } catch { }
    }
    try {
        [IO.Directory]::CreateDirectory($nasWork) | Out-Null
        [ordered]@{success=$false; at=(Get-Date).ToString('o'); error=$message; rolled_back=$rolledBack} | ConvertTo-Json | Set-Content -LiteralPath $resultPath -Encoding UTF8
    } catch { Write-Warning 'Could not save the diagnostic result file.' }
    Write-Error $message
    exit 1
}
