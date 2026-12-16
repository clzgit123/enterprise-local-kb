param(
    [string]$BaseUrl = 'http://127.0.0.1:8081',
    [string]$WebUrl = 'http://127.0.0.1:8080',
    [string]$Root = 'E:\aizsk\enterprise-local-kb'
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$utf8 = New-Object System.Text.UTF8Encoding($false)
$secretFile = Join-Path $Root 'secrets\phase1-secrets.json'
$planFile = Join-Path $Root 'runtime\test-data\acceptance-plan.json'
$outDir = Join-Path $Root 'acceptance'
New-Item -ItemType Directory -Path $outDir -Force | Out-Null

function Read-Utf8Json {
    param([string]$Path)
    return [IO.File]::ReadAllText($Path, $utf8) | ConvertFrom-Json
}

function Write-Utf8Text {
    param([string]$Path, [string]$Text)
    [IO.File]::WriteAllText($Path, $Text, $utf8)
}

function Invoke-JsonApi {
    param(
        [string]$Method,
        [string]$Path,
        [object]$Body = $null,
        [string]$Bearer = '',
        [string]$ApiKey = '',
        [int]$TimeoutSec = 60
    )
    $headers = @{}
    if ($Bearer) { $headers['Authorization'] = "Bearer $Bearer" }
    if ($ApiKey) { $headers['X-API-Key'] = $ApiKey }
    $requestParams = @{
        Uri = "$BaseUrl$Path"
        Method = $Method
        Headers = $headers
        UseBasicParsing = $true
        TimeoutSec = $TimeoutSec
    }
    if ($null -ne $Body) {
        $json = $Body | ConvertTo-Json -Depth 15 -Compress
        $requestParams['ContentType'] = 'application/json; charset=utf-8'
        $requestParams['Body'] = $utf8.GetBytes($json)
    }
    $response = Invoke-WebRequest @requestParams
    if (-not $response.Content) { return $null }
    return $response.Content | ConvertFrom-Json
}

function Save-State {
    param([object]$State)
    $State.UpdatedAt = (Get-Date).ToString('o')
    Write-Utf8Text $secretFile ($State | ConvertTo-Json -Depth 12)
}

if (-not (Test-Path -LiteralPath $secretFile)) { throw 'Missing secrets file; run phase1-bootstrap.ps1 first' }
$loaded = Read-Utf8Json $secretFile
$state = [ordered]@{}
foreach ($property in $loaded.PSObject.Properties) { $state[$property.Name] = $property.Value }
$plan = Read-Utf8Json $planFile

$health = Invoke-JsonApi -Method GET -Path '/health'
if ($health.status -ne 'ok') { throw 'API health check failed' }
$web = Invoke-WebRequest -Uri $WebUrl -UseBasicParsing -TimeoutSec 30
if ($web.StatusCode -ne 200) { throw "Frontend HTTP status $($web.StatusCode)" }
Write-Host 'HTTP_UI_AND_API ok'

foreach ($doc in $plan.documents) {
    $stateKey = "KnowledgeId_$($doc.key)"
    if ($state.Contains($stateKey) -and $state[$stateKey]) { continue }
    $filePath = Join-Path $Root "runtime\test-data\$($doc.file)"
    if (-not (Test-Path -LiteralPath $filePath)) { throw "Missing test document $($doc.file)" }
    $tmp = Join-Path $outDir "upload-$($doc.key).json"
    $curlArgs = @(
        '-sS', '--max-time', '120', '-o', $tmp, '-w', '%{http_code}',
        '-X', 'POST', "$BaseUrl/api/v1/knowledge-bases/$($state.KbId)/knowledge/file",
        '-H', "Authorization: Bearer $($state.Jwt)",
        '-F', "file=@$filePath"
    )
    $code = & curl.exe @curlArgs
    if ($LASTEXITCODE -ne 0) { throw "Upload curl failed for $($doc.file), exit=$LASTEXITCODE" }
    if ([int]$code -notin @(200, 201, 409)) { throw "Upload HTTP $code for $($doc.file)" }
    $upload = Read-Utf8Json $tmp
    if (-not $upload.data.id) { throw "Upload response missing knowledge id for $($doc.file)" }
    $state[$stateKey] = $upload.data.id
    Save-State $state
    Write-Host "UPLOADED $($doc.file) knowledge_id=$($upload.data.id) http=$code"
}

$pending = [ordered]@{}
foreach ($doc in $plan.documents) { $pending[$doc.key] = $state["KnowledgeId_$($doc.key)"] }
$deadline = (Get-Date).AddMinutes(8)
$lastPrint = [datetime]::MinValue
while ((Get-Date) -lt $deadline) {
    $allDone = $true
    foreach ($doc in $plan.documents) {
        if (-not $pending.Contains($doc.key)) { continue }
        $detail = Invoke-JsonApi -Method GET -Path "/api/v1/knowledge/$($pending[$doc.key])" -Bearer $state.Jwt
        $status = $detail.data.parse_status
        if ($status -eq 'completed') {
            Write-Host "PARSED $($doc.file) status=completed"
            $pending.Remove($doc.key)
        } elseif ($status -eq 'failed') {
            $failure = $detail.data.last_error | ConvertTo-Json -Depth 6 -Compress
            throw "Parsing failed for $($doc.file): $failure"
        } else {
            $allDone = $false
            if (((Get-Date) - $lastPrint).TotalSeconds -ge 12) {
                Write-Host "PARSING $($doc.file) status=$status"
            }
        }
    }
    if ($allDone -and $pending.Count -eq 0) { break }
    $lastPrint = Get-Date
    Start-Sleep -Seconds 3
}
if ($pending.Count -ne 0) { throw "Timed out waiting for document parsing: $($pending.Keys -join ',')" }

$retrievalReports = @()
foreach ($case in $plan.retrieval) {
    $body = @{
        query = $case.query
        knowledge_base_ids = @($state.KbId)
        match_count = 8
        rerank = @{ enabled = $false }
    }
    if ($case.mode -eq 'vector') {
        $body['disable_keywords_match'] = $true
        $body['vector_threshold'] = 0.05
    } elseif ($case.mode -eq 'keyword') {
        $body['disable_vector_match'] = $true
    }
    $res = Invoke-JsonApi -Method POST -Path '/api/v1/knowledge-search' -ApiKey $state.ApiKey -Body $body
    if (-not $res.success) { throw "Search failed: $($case.name)" }
    $rows = @()
    $joined = ''
    foreach ($row in @($res.data)) {
        if ($null -eq $row) { continue }
        $content = [string]$row.content
        if ($content.Length -gt 320) { $snippet = $content.Substring(0, 320) } else { $snippet = $content }
        $rows += [ordered]@{
            knowledge_id = [string]$row.knowledge_id
            knowledge_title = [string]$row.knowledge_title
            score = $row.score
            snippet = $snippet
        }
        $joined += "`n$content"
    }
    $targetId = [string]$state["KnowledgeId_$($case.source_key)"]
    $hasTarget = @($rows | Where-Object { $_.knowledge_id -eq $targetId }).Count -gt 0
    $matched = @()
    foreach ($term in $case.expected_any) { if ($joined.Contains($term)) { $matched += $term } }
    $ok = [bool]$res.success -and ($rows.Count -gt 0) -and $hasTarget -and ($matched.Count -gt 0)
    $report = [ordered]@{
        name = $case.name
        mode = $case.mode
        query = $case.query
        ok = $ok
        result_count = $rows.Count
        target_document_returned = $hasTarget
        expected_terms_matched = $matched
        top_results = @($rows | Select-Object -First 3)
    }
    $retrievalReports += $report
    Write-Host "RETRIEVAL $($case.name) mode=$($case.mode) hits=$($rows.Count) target=$hasTarget terms=$($matched.Count) ok=$ok"
}
Write-Utf8Text (Join-Path $outDir 'retrieval-results.json') ($retrievalReports | ConvertTo-Json -Depth 10)
if (@($retrievalReports | Where-Object { -not $_.ok }).Count -gt 0) { throw 'One or more retrieval checks failed; inspect retrieval-results.json' }

$chatReportFile = Join-Path $outDir 'chat-result.json'
if (-not (Test-Path -LiteralPath $chatReportFile)) {
    $session = Invoke-JsonApi -Method POST -Path '/api/v1/sessions' -ApiKey $state.ApiKey -Body @{ title = '部署验收：本地知识库问答' }
    if (-not $session.success -or -not $session.data.id) { throw 'Could not create acceptance chat session' }
    $state.AcceptanceSessionId = $session.data.id
    Save-State $state
    $chatBody = @{
        query = $plan.chat.query
        knowledge_base_ids = @($state.KbId)
        reasoning_effort = 'off'
        disable_title = $true
    }
    $requestFile = Join-Path $outDir 'chat-request.json'
    Write-Utf8Text $requestFile ($chatBody | ConvertTo-Json -Depth 8 -Compress)
    $sseFile = Join-Path $outDir 'chat-sse.txt'
    $curlArgs = @(
        '-sS', '-N', '--max-time', '360', '-o', $sseFile, '-w', '%{http_code}',
        '-X', 'POST', "$BaseUrl/api/v1/knowledge-chat/$($state.AcceptanceSessionId)",
        '-H', "X-API-Key: $($state.ApiKey)",
        '-H', 'Content-Type: application/json; charset=utf-8',
        '--data-binary', "@$requestFile"
    )
    $code = & curl.exe @curlArgs
    if ($LASTEXITCODE -ne 0) { throw "Chat curl failed, exit=$LASTEXITCODE" }
    if ([int]$code -ne 200) { throw "Chat HTTP $code" }
    $raw = [IO.File]::ReadAllText($sseFile, $utf8)
    $answer = ''
    $complete = $false
    $errorEvent = ''
    $references = @()
    $eventCount = 0
    foreach ($line in ($raw -split "`r?`n")) {
        if (-not $line.StartsWith('data:')) { continue }
        $payloadText = $line.Substring(5).Trim()
        if (-not $payloadText -or $payloadText -eq '[DONE]') { continue }
        try { $evt = $payloadText | ConvertFrom-Json } catch { continue }
        $eventCount++
        switch ($evt.response_type) {
            'answer' { $answer += [string]$evt.content }
            'references' {
                foreach ($ref in @($evt.knowledge_references)) {
                    if ($null -ne $ref) {
                        $references += [ordered]@{
                            knowledge_id = [string]$ref.knowledge_id
                            knowledge_title = [string]$ref.knowledge_title
                            score = $ref.score
                        }
                    }
                }
            }
            'complete' { $complete = $true }
            'error' { $errorEvent = [string]$evt.content }
        }
    }
    Write-Utf8Text (Join-Path $outDir 'chat-answer.txt') $answer
    $matched = @()
    foreach ($term in $plan.chat.expected_any) { if ($answer.Contains($term)) { $matched += $term } }
    $forbiddenMatched = @()
    foreach ($term in @($plan.chat.forbidden_any)) { if ($answer.Contains([string]$term)) { $forbiddenMatched += [string]$term } }
    $ok = $complete -and (-not $errorEvent) -and ($matched.Count -gt 0) -and ($answer.Trim().Length -gt 0) -and ($forbiddenMatched.Count -eq 0) -and (@($references).Count -gt 0)
    $report = [ordered]@{
        ok = $ok
        complete_event = $complete
        error_event = $errorEvent
        event_count = $eventCount
        answer_length = $answer.Length
        expected_terms_matched = $matched
        forbidden_terms_matched = $forbiddenMatched
        reference_count = @($references).Count
        references = @($references | Select-Object -Unique knowledge_id, knowledge_title)
        answer = $answer
        checked_at = (Get-Date).ToString('o')
    }
    Write-Utf8Text $chatReportFile ($report | ConvertTo-Json -Depth 10)
    Write-Host "CHAT complete=$complete terms=$($matched.Count) forbidden=$($forbiddenMatched.Count) refs=$(@($references).Count) answer_chars=$($answer.Length) ok=$ok"
} else {
    $report = Read-Utf8Json $chatReportFile
    Write-Host "CHAT_REPORT_REUSED ok=$($report.ok) answer_chars=$($report.answer_length)"
}
$report = Read-Utf8Json $chatReportFile
if (-not $report.ok) { throw 'Chat acceptance check failed; inspect chat-result.json and chat-sse.txt' }

$summary = [ordered]@{
    checked_at = (Get-Date).ToString('o')
    api_health = 'ok'
    web_http_status = 200
    kb_id = $state.KbId
    tenant_id = $state.TenantId
    documents_parsed = @($plan.documents | ForEach-Object { $_.file })
    retrieval_checks = @($retrievalReports | ForEach-Object { [ordered]@{ name = $_.name; mode = $_.mode; ok = $_.ok; target_document_returned = $_.target_document_returned; result_count = $_.result_count; expected_terms_matched = $_.expected_terms_matched } })
    chat_ok = $report.ok
    chat_complete_event = $report.complete_event
    chat_answer_length = $report.answer_length
    chat_expected_terms_matched = $report.expected_terms_matched
    chat_forbidden_terms_matched = $report.forbidden_terms_matched
    chat_reference_count = @($report.references).Count
}
Write-Utf8Text (Join-Path $outDir 'phase1-verification.json') ($summary | ConvertTo-Json -Depth 10)
Write-Host 'VERIFICATION_COMPLETE'
