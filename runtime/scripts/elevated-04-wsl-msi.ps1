$ErrorActionPreference = 'Stop'
$root = 'E:\aizsk\enterprise-local-kb'
$downloads = Join-Path $root 'runtime\downloads'
$logDir = Join-Path $root 'runtime\logs'
$log = Join-Path $logDir 'wsl-msi-install.log'
$status = Join-Path $logDir 'wsl-msi-install.status'
New-Item -ItemType Directory -Path $logDir -Force | Out-Null

function Write-Log([string]$text) {
    $line = '[{0}] {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $text
    Add-Content -LiteralPath $log -Value $line -Encoding UTF8
}

Set-Content -LiteralPath $log -Value '' -Encoding UTF8
Set-Content -LiteralPath $status -Value 'RUNNING' -Encoding ASCII
Write-Log 'Elevated WSL MSI install started.'

try {
    $msi = Join-Path $downloads 'wsl.3.0.5.0.x64.msi'
    $expectedHash = '2313efc5873e3f8552f42e77f950fabd913c0289078fa89d2100f3421a525eaa'
    if (-not (Test-Path -LiteralPath $msi)) { throw "Missing installer: $msi" }
    $actualHash = (Get-FileHash -LiteralPath $msi -Algorithm SHA256).Hash.ToLower()
    Write-Log "WSL MSI SHA256=$actualHash expected=$expectedHash"
    if ($actualHash -ne $expectedHash) { throw 'WSL MSI hash mismatch' }

    $msiLog = Join-Path $logDir 'wsl-msi-installer-msiexec.log'
    $arguments = @('/i', ('"' + $msi + '"'), '/qn', '/norestart', '/l*v', ('"' + $msiLog + '"'))
    Write-Log ('msiexec arguments: ' + ($arguments -join ' '))
    $p = Start-Process -FilePath (Join-Path $env:SystemRoot 'System32\msiexec.exe') -ArgumentList $arguments -Wait -PassThru
    $code = $p.ExitCode
    Write-Log "msiexec exit=$code"
    if ($code -eq 3010) {
        Write-Log 'Install succeeded; Windows reports restart required.'
        Set-Content -LiteralPath $status -Value 'DONE_RESTART_REQUIRED' -Encoding ASCII
    } elseif ($code -eq 0) {
        Write-Log 'Install succeeded with exit code 0.'
        Set-Content -LiteralPath $status -Value 'DONE' -Encoding ASCII
    } else {
        throw "WSL MSI install failed with exit code $code"
    }

    $newWsl = 'C:\Program Files\WSL\wsl.exe'
    Write-Log "New WSL executable exists=$(Test-Path -LiteralPath $newWsl)"
    if (Test-Path -LiteralPath $newWsl) {
        # Version output is diagnostic only; failure before a reboot is recorded, not hidden.
        $versionOut = Join-Path $logDir 'wsl-version-after-install.log'
        & $newWsl --version *> $versionOut
        Write-Log "wsl --version exit=$LASTEXITCODE"
    }
} catch {
    Write-Log "ERROR: $($_.Exception.Message)"
    Set-Content -LiteralPath $status -Value "ERROR $($_.Exception.Message)" -Encoding ASCII
}
