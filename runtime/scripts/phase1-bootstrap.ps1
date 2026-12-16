param(
    [string]$BaseUrl = 'http://127.0.0.1:8081',
    [string]$Root = 'E:\aizsk\enterprise-local-kb'
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$secretsDir = Join-Path $Root 'secrets'
$secretFile = Join-Path $secretsDir 'phase1-secrets.json'
New-Item -ItemType Directory -Path $secretsDir -Force | Out-Null

function Invoke-JsonApi {
    param(
        [string]$Method,
        [string]$Path,
        [object]$Body = $null,
        [string]$Bearer = '',
        [string]$ApiKey = ''
    )
    $headers = @{}
    if ($Bearer) { $headers['Authorization'] = "Bearer $Bearer" }
    if ($ApiKey) { $headers['X-API-Key'] = $ApiKey }
    $requestParams = @{
        Uri = "$BaseUrl$Path"
        Method = $Method
        Headers = $headers
        UseBasicParsing = $true
        TimeoutSec = 60
    }
    if ($null -ne $Body) {
        $json = $Body | ConvertTo-Json -Depth 15 -Compress
        $requestParams['ContentType'] = 'application/json; charset=utf-8'
        $requestParams['Body'] = [Text.Encoding]::UTF8.GetBytes($json)
    }
    $response = Invoke-WebRequest @requestParams
    if (-not $response.Content) { return $null }
    return $response.Content | ConvertFrom-Json
}

function Save-Secrets {
    param([object]$State)
    $State.UpdatedAt = (Get-Date).ToString('o')
    $State | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $secretFile -Encoding UTF8
}

function New-StrongPassword {
    param([int]$Length = 24)
    $sets = @(
        'ABCDEFGHJKLMNPQRSTUVWXYZ',
        'abcdefghijkmnopqrstuvwxyz',
        '23456789',
        '!@#$%*-_=+'
    )
    $all = ($sets -join '')
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $picked = foreach ($set in $sets) {
        $b = New-Object byte[] 1
        $rng.GetBytes($b)
        $set[$b[0] % $set.Length]
    }
    while ($picked.Count -lt $Length) {
        $b = New-Object byte[] 1
        $rng.GetBytes($b)
        $picked += $all[$b[0] % $all.Length]
    }
    $rng.Dispose()
    return -join ($picked | Sort-Object { Get-Random })
}

if (Test-Path -LiteralPath $secretFile) {
    $loaded = Get-Content -LiteralPath $secretFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $state = [ordered]@{}
    foreach ($property in $loaded.PSObject.Properties) {
        $state[$property.Name] = $property.Value
    }
} else {
    $state = [ordered]@{
        Version = 1
        BaseUrl = $BaseUrl
        AdminEmail = 'admin@weknora.test'
        AdminUsername = 'admin'
        AdminPassword = (New-StrongPassword)
        WebUrl = 'http://127.0.0.1:8080'
        ApiUrl = $BaseUrl
        CreatedAt = (Get-Date).ToString('o')
    }
    Save-Secrets $state
}

$health = Invoke-JsonApi -Method GET -Path '/health'
if ($health.status -ne 'ok') { throw 'WeKnora /health 未返回 ok' }
Write-Host 'HEALTH ok'

if (-not $state.Contains('Jwt') -or -not $state.Jwt) {
    $login = $null
    try {
        $loginBody = @{ email = $state.AdminEmail; password = $state.AdminPassword }
        $login = Invoke-JsonApi -Method POST -Path '/api/v1/auth/login' -Body $loginBody
    } catch {
        $login = $null
    }
    if (-not $login) {
        $registration = @{
            username = $state.AdminUsername
            email = $state.AdminEmail
            password = $state.AdminPassword
        }
        try {
            $registered = Invoke-JsonApi -Method POST -Path '/api/v1/auth/register' -Body $registration
            if (-not $registered.success) { throw '注册响应未包含 success=true' }
            Write-Host 'ADMIN_REGISTERED'
        } catch {
            # 请求可能已被服务端处理但响应丢失；接着用已保存的口令登录一次。
            Write-Host 'REGISTER_RETRY_VIA_LOGIN'
        }
        $loginBody = @{ email = $state.AdminEmail; password = $state.AdminPassword }
        $login = Invoke-JsonApi -Method POST -Path '/api/v1/auth/login' -Body $loginBody
    }
    if (-not $login.token) { throw '管理员登录未返回 token；请核对 secrets 文件或服务日志' }
    $state.Jwt = $login.token
    $state.RefreshToken = $login.refresh_token
    $state.AdminUserId = $login.user.id
    $state.TenantId = $login.active_tenant.id
    $state.TenantName = $login.active_tenant.name
    Save-Secrets $state
    Write-Host 'ADMIN_LOGIN ok'
}

$me = Invoke-JsonApi -Method GET -Path '/api/v1/auth/me' -Bearer $state.Jwt
if ($me.data.user) {
    $meUser = $me.data.user
} elseif ($me.data) {
    $meUser = $me.data
} else {
    $meUser = $me
}
if (-not ($meUser.is_system_admin -eq $true -or $meUser.is_system_admin -eq 'true')) {
    throw '当前账号不是系统管理员；不继续关闭注册'
}
if (-not $state.TenantId) {
    $state.TenantId = if ($meUser.tenant_id) { $meUser.tenant_id } else { $meUser.tenant_id }
    Save-Secrets $state
}
Write-Host "ADMIN_VERIFIED is_system_admin=true tenant_id=$($state.TenantId)"

$setting = Invoke-JsonApi -Method PUT -Path '/api/v1/system/admin/settings/auth.registration_mode' -Bearer $state.Jwt -Body @{ value = 'invite_only' }
$authConfig = Invoke-JsonApi -Method GET -Path '/api/v1/auth/config'
if ($authConfig.registration_mode -ne 'invite_only') {
    throw "公开注册未成功关闭，当前模式=$($authConfig.registration_mode)"
}
Write-Host 'REGISTRATION_CLOSED invite_only'

$ollama = Invoke-JsonApi -Method GET -Path '/api/v1/initialization/ollama/status' -Bearer $state.Jwt
if (-not $ollama.success -or -not $ollama.data.available) {
    throw "WeKnora 无法连接本地 Ollama：$($ollama | ConvertTo-Json -Depth 5 -Compress)"
}
Write-Host "OLLAMA_FROM_CONTAINER available=true version=$($ollama.data.version)"

if (-not $state.Contains('KbId') -or -not $state.KbId) {
    $kbBody = @{
        name = '企业知识库本地验收（演示）'
        description = '仅存放部署验收自编的虚构文档，用于验证本地向量化、检索与中文问答。'
        type = 'document'
    }
    $kb = Invoke-JsonApi -Method POST -Path '/api/v1/knowledge-bases' -Bearer $state.Jwt -Body $kbBody
    if (-not $kb.success -or -not $kb.data.id) { throw '创建知识库失败' }
    $state.KbId = $kb.data.id
    $state.KbName = $kbBody.name
    Save-Secrets $state
    Write-Host "KB_CREATED id=$($state.KbId)"
}

if (-not $state.Contains('ModelsInitialized') -or -not $state.ModelsInitialized) {
    $initBody = @{
        llm = @{ source = 'local'; modelName = 'qwen3:4b' }
        embedding = @{ source = 'local'; modelName = 'bge-m3'; dimension = 1024 }
        rerank = @{ enabled = $false }
        multimodal = @{ enabled = $false }
        documentSplitting = @{
            chunkSize = 512
            chunkOverlap = 50
            separators = @("`n`n", "`n", '。')
        }
        nodeExtract = @{ enabled = $false }
        questionGeneration = @{ enabled = $false }
    }
    $init = Invoke-JsonApi -Method POST -Path "/api/v1/initialization/initialize/$($state.KbId)" -Bearer $state.Jwt -Body $initBody
    if (-not $init.success) { throw '知识库初始化失败' }
    $state.ModelsInitialized = $true
    Save-Secrets $state
    Write-Host "KB_INITIALIZE_RETURNED models=$($init.data.models.Count)"
}

$models = $null
for ($attempt = 1; $attempt -le 45; $attempt++) {
    $models = Invoke-JsonApi -Method GET -Path '/api/v1/models' -Bearer $state.Jwt
    $ours = @($models.data | Where-Object { $_.name -in @('qwen3:4b', 'bge-m3') -and $_.source -eq 'local' })
    $active = @($ours | Where-Object { $_.status -eq 'active' }).Count
    if ($ours.Count -ge 2 -and $active -eq $ours.Count) { break }
    Start-Sleep -Seconds 2
}
$ours = @($models.data | Where-Object { $_.name -in @('qwen3:4b', 'bge-m3') -and $_.source -eq 'local' })
if ($ours.Count -lt 2 -or @($ours | Where-Object { $_.status -eq 'active' }).Count -ne $ours.Count) {
    $statuses = ($ours | ForEach-Object { "$($_.name)=$($_.status)" }) -join ', '
    throw "模型尚未全部 active：$statuses"
}
$state.Models = @($ours | ForEach-Object { [ordered]@{ id = $_.id; name = $_.name; type = $_.type; status = $_.status } })
$state.LlmModelId = ($ours | Where-Object { $_.name -eq 'qwen3:4b' }).id
$state.EmbeddingModelId = ($ours | Where-Object { $_.name -eq 'bge-m3' }).id

# 验收时发现 qwen3:4b 会把思考过程混入 answer 事件；改用已安装的非思考
# qwen2.5:3b 承担问答。bge-m3 保持不变，已有向量无需重建。
$nonThinking = @($models.data | Where-Object { $_.name -eq 'qwen2.5:3b' -and $_.type -eq 'KnowledgeQA' -and $_.source -eq 'local' }) | Select-Object -First 1
if (-not $nonThinking) {
    $qaBody = @{
        name = 'qwen2.5:3b'
        display_name = '千问2.5 3B（本地非思考问答）'
        type = 'KnowledgeQA'
        source = 'local'
        description = '本地 Ollama 非思考中文问答模型，避免思考过程混入答案。'
        parameters = @{}
    }
    $createdQa = Invoke-JsonApi -Method POST -Path '/api/v1/models' -Bearer $state.Jwt -Body $qaBody
    if (-not $createdQa.success) { throw '注册本地 qwen2.5:3b 问答模型失败' }
    for ($attempt = 1; $attempt -le 30; $attempt++) {
        $models = Invoke-JsonApi -Method GET -Path '/api/v1/models' -Bearer $state.Jwt
        $nonThinking = @($models.data | Where-Object { $_.name -eq 'qwen2.5:3b' -and $_.type -eq 'KnowledgeQA' }) | Select-Object -First 1
        if ($nonThinking -and $nonThinking.status -eq 'active') { break }
        Start-Sleep -Seconds 1
    }
}
if (-not $nonThinking -or $nonThinking.status -ne 'active') { throw 'qwen2.5:3b 尚未 active，暂不能切换问答模型' }

# ParadeDB 0.25.11 无法规划问题生成关闭时的 NOT 复合排除谓词，导致关键词检索报
# Unsupported query shape。启用该可选项使排除列表为空；仅影响之后新增文档。
$kbPatch = @{
    summary_model_id = $nonThinking.id
    question_generation_config = @{ enabled = $true; question_count = 1 }
}
$patched = Invoke-JsonApi -Method PATCH -Path "/api/v1/knowledge-bases/$($state.KbId)" -Bearer $state.Jwt -Body $kbPatch
if (-not $patched.success) { throw '更新问答模型或问题生成配置失败' }
$state.LlmModelId = $nonThinking.id
$state.QaModel = 'qwen2.5:3b'
$state.QuestionGeneration = @{ enabled = $true; question_count = 1 }
$state.Models = @($ours | ForEach-Object { [ordered]@{ id = $_.id; name = $_.name; type = $_.type; status = $_.status } }) + @([ordered]@{ id = $nonThinking.id; name = $nonThinking.name; type = $nonThinking.type; status = $nonThinking.status })
Save-Secrets $state
Write-Host 'MODELS_ACTIVE qwen3:4b,bge-m3,qwen2.5:3b'
Write-Host "QA_MODEL_ACTIVE qwen2.5:3b id=$($nonThinking.id); QUESTION_GENERATION enabled=true count=1"

if (-not $state.Contains('ApiKey') -or -not $state.ApiKey) {
    $keyBody = @{
        name = 'dsh-weknora-readonly'
        full_access = $false
        knowledge_base_ids = @($state.KbId)
        capabilities = @('retrieve', 'chat')
    }
    $key = Invoke-JsonApi -Method POST -Path "/api/v1/tenants/$($state.TenantId)/api-keys" -Bearer $state.Jwt -Body $keyBody
    # 创建响应中的 api_key 是用于展示的掩码；仅 token 字段是可用的明文凭据。
    if (-not $key.success -or -not $key.data.token) { throw '创建最小权限 API Key 失败' }
    $state.ApiKey = $key.data.token
    $state.ApiKeyId = $key.data.id
    $state.ApiKeyName = $keyBody.name
    $state.ApiKeyCapabilities = @('retrieve', 'chat')
    Save-Secrets $state
    Write-Host "API_KEY_CREATED id=$($state.ApiKeyId) scoped=true capabilities=retrieve,chat"
}

$keys = Invoke-JsonApi -Method GET -Path "/api/v1/tenants/$($state.TenantId)/api-keys" -Bearer $state.Jwt
$ourKey = $keys.data | Where-Object { $_.id -eq $state.ApiKeyId } | Select-Object -First 1
if (-not $ourKey -or $ourKey.full_access -ne $false -or ($ourKey.capabilities -join ',') -ne 'retrieve,chat') {
    throw 'API Key 权限与最小权限预期不一致'
}
if (@($ourKey.knowledge_base_ids).Count -ne 1 -or @($ourKey.knowledge_base_ids)[0] -ne $state.KbId) {
    throw 'API Key 知识库白名单与预期不一致'
}

$denied = $false
try {
    $null = Invoke-JsonApi -Method GET -Path '/api/v1/system/admin/settings' -ApiKey $state.ApiKey
} catch {
    $statusCode = [int]$_.Exception.Response.StatusCode
    if ($statusCode -in @(401, 403)) { $denied = $true }
}
if (-not $denied) { throw '最小权限 API Key 意外获得了系统管理设置访问权限' }
Write-Host 'API_KEY_VERIFIED scoped=true admin_settings_denied=true'

$acl = Get-Acl -LiteralPath $secretsDir
if (-not $acl.AreAccessRulesProtected) {
    $acl.SetAccessRuleProtection($true, $false)
    $identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    $rules = @(
        (New-Object System.Security.AccessControl.FileSystemAccessRule($identity, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')),
        (New-Object System.Security.AccessControl.FileSystemAccessRule('NT AUTHORITY\SYSTEM', 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')),
        (New-Object System.Security.AccessControl.FileSystemAccessRule('BUILTIN\Administrators', 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow'))
    )
    $acl.AddAccessRule($rules[0])
    $acl.AddAccessRule($rules[1])
    $acl.AddAccessRule($rules[2])
    Set-Acl -LiteralPath $secretsDir -AclObject $acl
}
Write-Host "BOOTSTRAP_COMPLETE tenant_id=$($state.TenantId) kb_id=$($state.KbId) secrets_dir_restricted=true"
