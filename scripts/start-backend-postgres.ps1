param(
    [switch]$NoDocker,
    [switch]$NoReload
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$infraEnv = Join-Path $repoRoot "infra\.env"
$composeFile = Join-Path $repoRoot "infra\compose.yaml"
$backendDir = Join-Path $repoRoot "backend"

if (-not (Test-Path -LiteralPath $infraEnv)) {
    throw "infra/.env is missing. Copy infra/.env.example and configure PostgreSQL first."
}

$postgres = @{}
Get-Content -LiteralPath $infraEnv | ForEach-Object {
    if ($_ -match '^([^#=]+)=(.*)$') {
        $postgres[$matches[1].Trim()] = $matches[2].Trim()
    }
}

foreach ($name in "POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB") {
    if (-not $postgres[$name]) {
        throw "$name is missing from infra/.env."
    }
}

if (-not $NoDocker) {
    docker compose -f $composeFile up -d --wait postgres
    if ($LASTEXITCODE -ne 0) {
        throw "PostgreSQL container did not become ready."
    }
}

$user = [uri]::EscapeDataString($postgres["POSTGRES_USER"])
$password = [uri]::EscapeDataString($postgres["POSTGRES_PASSWORD"])
$database = [uri]::EscapeDataString($postgres["POSTGRES_DB"])
$env:SESSION_STORAGE = "postgres"
$env:DATABASE_URL = "postgresql://${user}:${password}@127.0.0.1:5432/${database}"

Push-Location $backendDir
try {
    $arguments = @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000")
    if (-not $NoReload) {
        $arguments += "--reload"
    }
    & python @arguments
}
finally {
    Pop-Location
}
