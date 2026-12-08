$ErrorActionPreference = 'Stop'
$appRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $appRoot
function Test-PortBusy([int]$port) { return [bool](Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) }

if (-not (Get-Command docker.exe -ErrorAction SilentlyContinue)) {
  Write-Error 'Docker Desktop for Windows is required. Install it, start it, and run start.cmd again.'
  exit 1
}
docker info *> $null
if ($LASTEXITCODE -ne 0) {
  Write-Error 'Docker Desktop is installed but not running. Start Docker Desktop and try again.'
  exit 1
}

$envFile = Join-Path $appRoot '.env'
if (-not (Test-Path -LiteralPath $envFile)) {
  $dbPassword = [Convert]::ToBase64String((1..32 | ForEach-Object { Get-Random -Maximum 256 }))
  $jwtSecret = [Convert]::ToBase64String((1..48 | ForEach-Object { Get-Random -Maximum 256 }))
  @"
POSTGRES_DB=jobhunter
POSTGRES_USER=jobhunter
POSTGRES_PASSWORD=$dbPassword
JWT_SECRET=$jwtSecret
APP_PORT=$(if (Test-PortBusy 8080) { 8081 } else { 8080 })
CORS_ORIGINS=http://localhost:8080,http://localhost:5173
GREENHOUSE_BOARDS=
LEVER_SITES=
"@ | Set-Content -LiteralPath $envFile -Encoding utf8
}

$configuredPort=(Get-Content -LiteralPath $envFile | Where-Object {$_ -match '^APP_PORT='} | Select-Object -First 1) -replace '^APP_PORT=',''
if ($configuredPort -eq '8080' -and (Test-PortBusy 8080)) {
  (Get-Content -LiteralPath $envFile) -replace '^APP_PORT=8080$','APP_PORT=8081' | Set-Content -LiteralPath $envFile -Encoding utf8
  $configuredPort='8081'
}
if (-not $configuredPort) { $configuredPort='8080' }

docker compose --project-directory $appRoot --env-file $envFile up -d --build
if ($LASTEXITCODE -ne 0) { exit 1 }
Start-Process "http://localhost:$configuredPort"
