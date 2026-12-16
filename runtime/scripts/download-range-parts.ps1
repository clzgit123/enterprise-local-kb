param(
    [Parameter(Mandatory = $true)][string]$Url,
    [Parameter(Mandatory = $true)][string]$OutFile,
    [Parameter(Mandatory = $true)][string]$Sha256,
    [Parameter(Mandatory = $true)][long]$Size,
    [int]$Workers = 8,
    [long]$ChunkSize = 67108864,
    [int]$MaxRetries = 8,
    [Parameter(Mandatory = $true)][string]$StatusFile
)

$ErrorActionPreference = 'Stop'
$OutFile = [IO.Path]::GetFullPath($OutFile)
$StatusFile = [IO.Path]::GetFullPath($StatusFile)
$expectedHash = $Sha256.ToLowerInvariant()

function Write-DownloadStatus {
    param([string]$State, [string]$Note = '')
    $bytes = [int64]0
    foreach ($part in $script:parts) {
        try {
            if (Test-Path -LiteralPath $part.Path) {
                $bytes += (Get-Item -LiteralPath $part.Path -ErrorAction Stop).Length
            }
        } catch { }
    }
    $line = '{0} state={1} parts={2}/{3} bytes={4} total={5} active={6} speedBps={7} note={8}' -f `
        (Get-Date -Format o), $State, $script:doneCount, $script:parts.Count, $bytes, $Size, `
        $script:active.Count, [math]::Round($script:lastSpeed), $Note
    try {
        [IO.File]::WriteAllText($StatusFile, $line, [Text.Encoding]::UTF8)
    } catch { }
}

$script:parts = @()
$script:doneCount = 0
$script:active = @()
$script:lastSpeed = 0.0

if ((Test-Path -LiteralPath $OutFile) -and ((Get-Item -LiteralPath $OutFile).Length -eq $Size)) {
    $existingHash = (Get-FileHash -LiteralPath $OutFile -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($existingHash -eq $expectedHash) {
        $script:doneCount = 1
        Write-DownloadStatus 'DONE_ALREADY_PRESENT' 'existing file matched SHA256'
        Write-Output 'DONE_ALREADY_PRESENT'
        exit 0
    }
}

$parent = [IO.Path]::GetDirectoryName($OutFile)
New-Item -ItemType Directory -Path $parent -Force | Out-Null
$partDir = $OutFile + '.parts'
New-Item -ItemType Directory -Path $partDir -Force | Out-Null

$index = 0
for ([int64]$start = 0; $start -lt $Size; $start += $ChunkSize) {
    [int64]$end = [Math]::Min($start + $ChunkSize - 1, $Size - 1)
    $partPath = Join-Path $partDir ('part-{0:D4}.bin' -f $index)
    $script:parts += [pscustomobject]@{
        Index = $index
        Start = $start
        End = $end
        Length = $end - $start + 1
        Path = $partPath
    }
    $index++
}

$queue = [System.Collections.Generic.Queue[object]]::new()
foreach ($part in $script:parts) {
    if ((Test-Path -LiteralPath $part.Path) -and ((Get-Item -LiteralPath $part.Path).Length -eq $part.Length)) {
        $script:doneCount++
    } else {
        if (Test-Path -LiteralPath $part.Path) { Remove-Item -LiteralPath $part.Path -Force }
        $queue.Enqueue($part)
    }
}

$failCounts = @{}
$lastSample = Get-Date
$lastBytes = [int64]0
Write-DownloadStatus 'STARTING' "workers=$Workers chunks=$($script:parts.Count)"

try {
    while ($queue.Count -gt 0 -or $script:active.Count -gt 0) {
        while ($script:active.Count -lt $Workers -and $queue.Count -gt 0) {
            $part = $queue.Dequeue()
            $errPath = $part.Path + '.err'
            $outPath = $part.Path + '.out'
            $curlArgs = @(
                '-sS', '-L', '--fail', '--connect-timeout', '15', '--max-time', '900',
                '--speed-time', '45', '--speed-limit', '10000',
                '-r', ("{0}-{1}" -f $part.Start, $part.End),
                '-o', $part.Path, $Url
            )
            $proc = Start-Process -FilePath 'curl.exe' -ArgumentList $curlArgs -PassThru -WindowStyle Hidden `
                -RedirectStandardError $errPath -RedirectStandardOutput $outPath
            $script:active += [pscustomobject]@{ Part = $part; Proc = $proc; Err = $errPath; Out = $outPath }
        }

        Start-Sleep -Milliseconds 350
        $stillActive = @()
        foreach ($job in $script:active) {
            if (-not $job.Proc.HasExited) {
                $stillActive += $job
                continue
            }
            $part = $job.Part
            # The redirected Process object can report a null ExitCode on Windows
            # PowerShell 5.1; an exact-length part is the reliable success signal.
            $ok = (Test-Path -LiteralPath $part.Path) -and
                ((Get-Item -LiteralPath $part.Path).Length -eq $part.Length)
            if ($ok) {
                $script:doneCount++
                Remove-Item -LiteralPath $job.Err, $job.Out -Force -ErrorAction SilentlyContinue
            } else {
                $attempt = 1 + [int]$failCounts[$part.Index]
                $failCounts[$part.Index] = $attempt
                $errDetail = ''
                try { $errDetail = (Get-Content -LiteralPath $job.Err -Raw -ErrorAction SilentlyContinue) -replace '\s+', ' ' } catch { }
                if ($attempt -ge $MaxRetries) {
                    $exitCode = $null
                    try { $exitCode = $job.Proc.ExitCode } catch { }
                    throw "part $($part.Index) failed after $attempt attempts; curl exit=$exitCode; $errDetail"
                }
                if (Test-Path -LiteralPath $part.Path) { Remove-Item -LiteralPath $part.Path -Force }
                $queue.Enqueue($part)
            }
        }
        $script:active = $stillActive

        $now = Get-Date
        $sampleSeconds = ($now - $lastSample).TotalSeconds
        if ($sampleSeconds -ge 1.5) {
            [int64]$bytesNow = 0
            foreach ($part in $script:parts) {
                try {
                    if (Test-Path -LiteralPath $part.Path) {
                        $bytesNow += (Get-Item -LiteralPath $part.Path -ErrorAction Stop).Length
                    }
                } catch { }
            }
            $script:lastSpeed = ($bytesNow - $lastBytes) / $sampleSeconds
            $lastSample = $now
            $lastBytes = $bytesNow
            Write-DownloadStatus 'DOWNLOADING' ''
        }
    }

    Write-DownloadStatus 'ASSEMBLING' 'all parts complete; concatenating'
    $assembling = $OutFile + '.assembling'
    if (Test-Path -LiteralPath $assembling) { Remove-Item -LiteralPath $assembling -Force }
    $outStream = [IO.File]::Open($assembling, [IO.FileMode]::Create, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try {
        foreach ($part in $script:parts) {
            $inStream = [IO.File]::OpenRead($part.Path)
            try { $inStream.CopyTo($outStream, 1048576) } finally { $inStream.Dispose() }
        }
    } finally {
        $outStream.Dispose()
    }

    Write-DownloadStatus 'VERIFYING' 'computing SHA256'
    $actualHash = (Get-FileHash -LiteralPath $assembling -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actualHash -ne $expectedHash) {
        Write-DownloadStatus 'HASH_MISMATCH' "actual=$actualHash expected=$expectedHash"
        throw "SHA256 mismatch: actual=$actualHash expected=$expectedHash"
    }
    Move-Item -LiteralPath $assembling -Destination $OutFile -Force
    Write-DownloadStatus 'DONE' "sha256=$actualHash"
    if ($partDir.StartsWith($parent, [StringComparison]::OrdinalIgnoreCase) -and $partDir.EndsWith('.parts')) {
        Remove-Item -LiteralPath $partDir -Recurse -Force -ErrorAction SilentlyContinue
    }
    Write-Output "DONE $OutFile bytes=$Size sha256=$actualHash"
} catch {
    Write-DownloadStatus 'ERROR' $_.Exception.Message
    throw
} finally {
    foreach ($job in $script:active) {
        if ($null -ne $job.Proc -and -not $job.Proc.HasExited) {
            Stop-Process -Id $job.Proc.Id -Force -ErrorAction SilentlyContinue
        }
    }
}
