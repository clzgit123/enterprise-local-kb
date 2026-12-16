$ErrorActionPreference = 'Stop'
$root = 'E:\aizsk\enterprise-local-kb'
$downloads = Join-Path $root 'runtime\downloads'
$logDir = Join-Path $root 'runtime\logs'
$log = Join-Path $logDir 'bootstrap-apps.log'
$status = Join-Path $logDir 'bootstrap-apps.status'
New-Item -ItemType Directory -Path $logDir -Force | Out-Null
New-Item -ItemType Directory -Path 'E:\Software' -Force | Out-Null

function Write-Log([string]$text) {
    $line = '[{0}] {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $text
    Add-Content -LiteralPath $log -Value $line -Encoding UTF8
}
function Get-Sha256([string]$path) {
    return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLower()
}
function Invoke-Installer([string]$label, [string]$file, [string[]]$arguments, [int[]]$okCodes) {
    Write-Log "START $label : $file"
    $p = Start-Process -FilePath $file -ArgumentList $arguments -Wait -PassThru
    Write-Log "END $label exit=$($p.ExitCode)"
    if ($okCodes -notcontains $p.ExitCode) {
        throw "$label failed with exit code $($p.ExitCode)"
    }
}

Set-Content -LiteralPath $log -Value '' -Encoding UTF8
Set-Content -LiteralPath $status -Value 'RUNNING' -Encoding ASCII
Write-Log 'Elevated bootstrap app phase started.'

try {
    Write-Log '=== Stopping the previous slow WSL web-download if still running ==='
    $oldWsl = Get-Process -Name wsl -ErrorAction SilentlyContinue | Where-Object { $_.Id -eq 25104 }
    if ($oldWsl) {
        Stop-Process -Id 25104 -Force -ErrorAction Stop
        Write-Log 'Stopped wsl.exe pid=25104.'
        Start-Sleep -Seconds 3
    } else {
        Write-Log 'Previous wsl.exe pid=25104 is not running.'
    }

    Write-Log '=== Ensuring required Windows optional features ==='
    foreach ($feature in @('Microsoft-Windows-Subsystem-Linux','VirtualMachinePlatform','HypervisorPlatform')) {
        $before = Get-WindowsOptionalFeature -Online -FeatureName $feature
        Write-Log "$feature before=$($before.State)"
        if ($before.State -ne 'Enabled') {
            $enabled = Enable-WindowsOptionalFeature -Online -FeatureName $feature -All -NoRestart
            Write-Log "$feature enable RestartNeeded=$($enabled.RestartNeeded)"
        }
        $after = Get-WindowsOptionalFeature -Online -FeatureName $feature
        Write-Log "$feature after=$($after.State)"
    }
    Write-Log "Component Based Servicing RebootPending=$(Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending')"

    $files = @{
        Git = @{ Path = Join-Path $downloads 'Git-2.56.1.2-64-bit.exe'; Hash = '4666c08263a3d9e2b2631cc27a4b4b4fac67ce9815470b8fe10219dc09bd8b1f' }
        Node = @{ Path = Join-Path $downloads 'node-v26.15.0-x64.msi'; Hash = '602cbdabc96eee5791ce5240c335d93932787ce746d35a48016ac16ddd734ca4' }
    }
    Write-Log '=== Verifying installers ==='
    foreach ($name in $files.Keys) {
        $path = $files[$name].Path
        if (-not (Test-Path -LiteralPath $path)) { throw "Missing installer: $path" }
        $actual = Get-Sha256 $path
        $expected = $files[$name].Hash
        Write-Log "$name SHA256=$actual expected=$expected"
        if ($actual -ne $expected) { throw "$name installer hash mismatch" }
    }

    $ollamaModels = Join-Path $root 'runtime\models\ollama'
    New-Item -ItemType Directory -Path $ollamaModels -Force | Out-Null
    [Environment]::SetEnvironmentVariable('OLLAMA_MODELS', $ollamaModels, 'User')
    [Environment]::SetEnvironmentVariable('OLLAMA_HOST', '127.0.0.1:11434', 'User')
    Write-Log "Ollama user configuration: OLLAMA_MODELS=$ollamaModels OLLAMA_HOST=127.0.0.1:11434"

    Write-Log '=== Git for Windows 2.56.1.2 ==='
    Invoke-Installer 'Git' $files.Git.Path @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/NOCANCEL','/SP-','/DIR=E:\Software\Git') @(0)
    Write-Log "Git executable exists: $(Test-Path -LiteralPath 'E:\Software\Git\cmd\git.exe')"

    Write-Log '=== Node.js LTS 26.15.0 ==='
    $msiLog = Join-Path $logDir 'node-install.log'
    $nodeArgs = "/i `"$($files.Node.Path)`" /qn /norestart /L*v `"$msiLog`" INSTALLDIR=`"E:\Software\nodejs`" ALLUSERS=1"
    Invoke-Installer 'Node' "$env:SystemRoot\System32\msiexec.exe" @($nodeArgs) @(0,3010,1641)
    Write-Log "Node executable exists: $(Test-Path -LiteralPath 'E:\Software\nodejs\node.exe')"

    Set-Content -LiteralPath $status -Value 'DONE' -Encoding ASCII
    Write-Log 'Git and Node installation finished; WSL features ensured.'
} catch {
    Write-Log "ERROR: $($_.Exception.Message)"
    Set-Content -LiteralPath $status -Value "ERROR $($_.Exception.Message)" -Encoding ASCII
}
