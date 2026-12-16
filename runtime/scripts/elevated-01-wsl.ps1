$ErrorActionPreference = 'Continue'
$logDir = 'E:\aizsk\enterprise-local-kb\runtime\logs'
New-Item -ItemType Directory -Path $logDir -Force | Out-Null
$log = Join-Path $logDir 'wsl-install.log'
$status = Join-Path $logDir 'wsl-install.status'
$env:WSL_UTF8 = '1'

function Write-Log([string]$text) {
    $line = '[{0}] {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $text
    Add-Content -LiteralPath $log -Value $line -Encoding UTF8
}

Set-Content -LiteralPath $log -Value '' -Encoding UTF8
Write-Log 'Elevated WSL installation started.'

try {
    Write-Log '=== Feature state before ==='
    foreach ($f in @('Microsoft-Windows-Subsystem-Linux','VirtualMachinePlatform','HypervisorPlatform')) {
        $state = (Get-WindowsOptionalFeature -Online -FeatureName $f -ErrorAction Stop).State
        Write-Log "$f = $state"
    }

    Write-Log '=== Running: wsl.exe --install --no-distribution --web-download ==='
    $outFile = Join-Path $logDir 'wsl-install-command.txt'
    & "$env:SystemRoot\System32\wsl.exe" --install --no-distribution --web-download *> $outFile
    $code = $LASTEXITCODE
    Write-Log "wsl --install exit code = $code"
    if (Test-Path -LiteralPath $outFile) {
        Get-Content -LiteralPath $outFile -Encoding UTF8 | ForEach-Object { Write-Log "WSL: $_" }
    }

    Write-Log '=== Feature state after ==='
    foreach ($f in @('Microsoft-Windows-Subsystem-Linux','VirtualMachinePlatform','HypervisorPlatform')) {
        $state = (Get-WindowsOptionalFeature -Online -FeatureName $f -ErrorAction Stop).State
        Write-Log "$f = $state"
    }
    $pending = Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending'
    Write-Log "CBS RebootPending = $pending"
    Set-Content -LiteralPath $status -Value "DONE exit=$code rebootPending=$pending" -Encoding ASCII
} catch {
    Write-Log "ERROR: $($_.Exception.Message)"
    Set-Content -LiteralPath $status -Value "ERROR $($_.Exception.Message)" -Encoding ASCII
}
