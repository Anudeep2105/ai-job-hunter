$ErrorActionPreference = 'Stop'
$installRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $installRoot
function Test-PortBusy([int]$port) { return [bool](Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) }

if (-not (Get-Command docker.exe -ErrorAction SilentlyContinue)) {
  Add-Type -AssemblyName PresentationFramework
  [System.Windows.MessageBox]::Show('Docker Desktop is required. Install Docker Desktop for Windows, start it, then try AI Job Hunter again.','AI Job Hunter') | Out-Null
  exit 1
}

docker info *> $null
if ($LASTEXITCODE -ne 0) {
  Add-Type -AssemblyName PresentationFramework
  [System.Windows.MessageBox]::Show('Docker Desktop is installed but not running. Start Docker Desktop, wait until it is ready, then try again.','AI Job Hunter') | Out-Null
  exit 1
}

$envFile=Join-Path $installRoot '.env'
$configuredPort=(Get-Content -LiteralPath $envFile | Where-Object {$_ -match '^APP_PORT='} | Select-Object -First 1) -replace '^APP_PORT=',''
if ($configuredPort -eq '8080' -and (Test-PortBusy 8080)) {
  (Get-Content -LiteralPath $envFile) -replace '^APP_PORT=8080$','APP_PORT=8081' | Set-Content -LiteralPath $envFile -Encoding utf8
  $configuredPort='8081'
}
if (-not $configuredPort) { $configuredPort='8080' }

docker compose --project-directory $installRoot --env-file (Join-Path $installRoot '.env') up -d --build
if ($LASTEXITCODE -ne 0) {
  Add-Type -AssemblyName PresentationFramework
  [System.Windows.MessageBox]::Show('AI Job Hunter could not start. Run docker compose logs from the installation folder for details.','AI Job Hunter') | Out-Null
  exit 1
}
Start-Process "http://localhost:$configuredPort"
