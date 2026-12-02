[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$repoRoot = Split-Path -Parent $scriptDir
$infraDir = Join-Path $repoRoot "infra"
$composeFile = Join-Path $infraDir "compose.yaml"
$infraEnv = Join-Path $infraDir ".env"

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker was not found. Install and start Docker Desktop first."
}

docker info *> $null
if ($LASTEXITCODE -ne 0) {
    throw "The Docker service is not running. Start Docker Desktop first."
}

if (-not (Test-Path -LiteralPath $infraEnv)) {
    $bytes = New-Object byte[] 24
    $generator = [Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $generator.GetBytes($bytes)
    }
    finally {
        $generator.Dispose()
    }
    $password = -join ($bytes | ForEach-Object { $_.ToString("x2") })
    $content = @(
        "POSTGRES_USER=ai_interviewer"
        "POSTGRES_PASSWORD=$password"
        "POSTGRES_DB=ai_interviewer"
        "POSTGRES_PORT=5432"
        "BACKEND_PORT=8000"
        ""
    ) -join [Environment]::NewLine
    [IO.File]::WriteAllText($infraEnv, $content, [Text.UTF8Encoding]::new($false))
    Write-Host "Created infra/.env with a random PostgreSQL password." -ForegroundColor Cyan
}

$infraSettings = @{}
foreach ($line in Get-Content -LiteralPath $infraEnv) {
    if ($line -match '^\s*([^#=]+)=(.*)$') {
        $infraSettings[$matches[1].Trim()] = $matches[2].Trim()
    }
}
foreach ($requiredName in @("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB")) {
    if (-not $infraSettings.ContainsKey($requiredName) -or -not $infraSettings[$requiredName]) {
        throw "$requiredName is missing from infra/.env."
    }
}
if ($infraSettings["POSTGRES_PASSWORD"] -eq "replace_with_a_long_random_password") {
    throw "Replace the example POSTGRES_PASSWORD in infra/.env before deployment."
}
if ($infraSettings["POSTGRES_PASSWORD"] -notmatch '^[A-Za-z0-9._~-]+$') {
    throw "POSTGRES_PASSWORD must use URL-safe characters: letters, numbers, dot, underscore, tilde or hyphen."
}

Write-Host "Building and starting PostgreSQL and the backend API..." -ForegroundColor Cyan
docker compose --project-directory $infraDir -f $composeFile up -d --build --wait
if ($LASTEXITCODE -ne 0) {
    throw "Docker Compose failed. Run docker compose -f infra/compose.yaml logs for details."
}

$backendPort = 8000
$portLine = $infraSettings["BACKEND_PORT"]
if ($portLine) {
    $candidate = 0
    if ([int]::TryParse($portLine, [ref]$candidate)) {
        $backendPort = $candidate
    }
}

$healthUrl = "http://127.0.0.1:$backendPort/health"
$health = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 10
Write-Host "Deployment is healthy: $healthUrl" -ForegroundColor Green
Write-Host "Storage=$($health.session_storage); LLM=$($health.llm_provider); STT=$($health.stt_provider); TTS=$($health.tts_provider)"
