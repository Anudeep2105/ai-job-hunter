$ErrorActionPreference = 'Stop'
$appRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $appRoot
function Test-PortBusy([int]$port) {
  if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) { return $true }
  $dockerPorts = @(docker ps --format '{{.Ports}}' 2>$null)
  if ($LASTEXITCODE -eq 0 -and ($dockerPorts -match ":$port->")) { return $true }
  return $false
}
function Find-FreePort {
  foreach ($candidate in 8080..8099) {
    if (-not (Test-PortBusy $candidate)) { return $candidate }
  }
  throw 'No free application port was found in 8080-8099. Stop another service and try again.'
}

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
  $dbPassword = [Convert]::ToBase64String((1..32 | ForEach-Object { Get-Random -Maximum 256 })).TrimEnd('=').Replace('+','-').Replace('/','_')
  $jwtSecret = [Convert]::ToBase64String((1..48 | ForEach-Object { Get-Random -Maximum 256 }))
  $appPort = Find-FreePort
  @"
POSTGRES_DB=jobhunter
POSTGRES_USER=jobhunter
POSTGRES_PASSWORD=$dbPassword
JWT_SECRET=$jwtSecret
APP_PORT=$appPort
CORS_ORIGINS=http://localhost:$appPort,http://localhost:5173
GREENHOUSE_BOARDS=
LEVER_SITES=
"@ | Set-Content -LiteralPath $envFile -Encoding utf8
}

$configuredPort=(Get-Content -LiteralPath $envFile | Where-Object {$_ -match '^APP_PORT='} | Select-Object -First 1) -replace '^APP_PORT=',''
 $parsedPort = 0
 $hasValidPort = [int]::TryParse($configuredPort, [ref]$parsedPort)
if (-not $hasValidPort -or (Test-PortBusy $parsedPort)) {
  $newPort = Find-FreePort
  $envLines = Get-Content -LiteralPath $envFile
  $envLines = $envLines -replace '^APP_PORT=.*$',"APP_PORT=$newPort"
  $envLines = $envLines -replace '^CORS_ORIGINS=.*$',"CORS_ORIGINS=http://localhost:$newPort,http://localhost:5173"
  $envLines | Set-Content -LiteralPath $envFile -Encoding utf8
  $configuredPort=$newPort
}
if (-not $configuredPort) { $configuredPort=Find-FreePort }

docker compose --project-directory $appRoot --env-file $envFile up -d --build
if ($LASTEXITCODE -ne 0) { exit 1 }
Start-Process "http://localhost:$configuredPort"

