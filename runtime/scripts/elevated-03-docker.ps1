$ErrorActionPreference = 'Stop'
$root = 'E:\aizsk\enterprise-local-kb'
$downloads = Join-Path $root 'runtime\downloads'
$logDir = Join-Path $root 'runtime\logs'
$log = Join-Path $logDir 'docker-install.log'
$status = Join-Path $logDir 'docker-install.status'
New-Item -ItemType Directory -Path $logDir -Force | Out-Null

function Write-Log([string]$text) {
    $line = '[{0}] {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $text
    Add-Content -LiteralPath $log -Value $line -Encoding UTF8
}
function Get-Sha256([string]$path) {
    return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLower()
}

Set-Content -LiteralPath $log -Value '' -Encoding UTF8
Set-Content -LiteralPath $status -Value 'RUNNING' -Encoding ASCII
Write-Log 'Elevated Docker Desktop install started.'

try {
    $installer = Join-Path $downloads 'Docker Desktop Installer.exe'
    $expectedHash = 'f4466956220afa71a3faaba6ee37b695dba9ec5e26f8e59081556f107dd9f81a'
    if (-not (Test-Path -LiteralPath $installer)) { throw "Missing installer: $installer" }
    $actualHash = Get-Sha256 $installer
    Write-Log "Docker SHA256=$actualHash expected=$expectedHash"
    if ($actualHash -ne $expectedHash) { throw 'Docker installer hash mismatch' }

    $installDir = 'E:\Software\Docker\DockerDesktop'
    $dataRoot = 'E:\Software\Docker\data'
    New-Item -ItemType Directory -Path $installDir -Force | Out-Null
    New-Item -ItemType Directory -Path $dataRoot -Force | Out-Null

    $arguments = @(
        'install',
        '--quiet',
        '--accept-license',
        '--backend=wsl-2',
        '--always-run-service',
        "--installation-dir=$installDir",
        "--wsl-default-data-root=$dataRoot",
        '--no-windows-containers',
        '--disable-analytics'
    )
    Write-Log ('Installer arguments: ' + ($arguments -join ' '))
    $outLog = Join-Path $logDir 'docker-install-output.log'
    $errLog = Join-Path $logDir 'docker-install-error.log'
    $p = Start-Process -FilePath $installer -ArgumentList $arguments -Wait -PassThru -RedirectStandardOutput $outLog -RedirectStandardError $errLog
    Write-Log "Installer exit=$($p.ExitCode)"
    if ($p.ExitCode -ne 0) { throw "Docker installer failed with exit code $($p.ExitCode)" }

    $desktopCandidates = @(
        (Join-Path $installDir 'Docker Desktop.exe'),
        (Join-Path $installDir 'frontend\Docker Desktop.exe')
    )
    foreach ($candidate in $desktopCandidates) {
        Write-Log "Candidate $candidate exists=$(Test-Path -LiteralPath $candidate)"
    }
    Get-Process | Where-Object { $_.ProcessName -match 'Docker|com\.docker' } |
        Select-Object Id, ProcessName, Path |
        ForEach-Object { Write-Log "Process $($_.Id) $($_.ProcessName) $($_.Path)" }
    Get-Service -Name 'com.docker.service' -ErrorAction SilentlyContinue |
        ForEach-Object { Write-Log "Service $($_.Name) status=$($_.Status)" }
    Set-Content -LiteralPath $status -Value 'DONE' -Encoding ASCII
    Write-Log 'Docker Desktop installation finished.'
} catch {
    Write-Log "ERROR: $($_.Exception.Message)"
    Set-Content -LiteralPath $status -Value "ERROR $($_.Exception.Message)" -Encoding ASCII
}
