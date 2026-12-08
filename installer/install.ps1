$ErrorActionPreference = 'Stop'
$installRoot = Join-Path $env:LOCALAPPDATA 'AI Job Hunter'
$payloadZip = Join-Path $PSScriptRoot 'ai-job-hunter-payload.zip'
$payloadRoot = Join-Path $env:TEMP ('AIJobHunterPayload-' + [guid]::NewGuid().ToString('N'))
$appScript = Join-Path $installRoot 'start.cmd'
function Test-PortBusy([int]$port) { return [bool](Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) }

New-Item -ItemType Directory -Path $installRoot -Force | Out-Null
New-Item -ItemType Directory -Path $payloadRoot -Force | Out-Null
Expand-Archive -LiteralPath $payloadZip -DestinationPath $payloadRoot -Force
Copy-Item -LiteralPath (Join-Path $payloadRoot '*') -Destination $installRoot -Recurse -Force

$envFile = Join-Path $installRoot '.env'
if (-not (Test-Path -LiteralPath $envFile)) {
  $dbPassword = [Convert]::ToBase64String((1..32 | ForEach-Object { Get-Random -Maximum 256 }))
  $jwtSecret = [Convert]::ToBase64String((1..48 | ForEach-Object { Get-Random -Maximum 256 }))
  $appPort = if (Test-PortBusy 8080) { 8081 } else { 8080 }
  @"
POSTGRES_DB=jobhunter
POSTGRES_USER=jobhunter
POSTGRES_PASSWORD=$dbPassword
JWT_SECRET=$jwtSecret
APP_PORT=$appPort
CORS_ORIGINS=http://localhost:8080,http://localhost:5173
GREENHOUSE_BOARDS=
LEVER_SITES=
"@ | Set-Content -LiteralPath $envFile -Encoding utf8
}

$shortcutDir = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\AI Job Hunter'
New-Item -ItemType Directory -Path $shortcutDir -Force | Out-Null
$shell = New-Object -ComObject WScript.Shell
foreach ($target in @(
  @{Path=(Join-Path $shortcutDir 'AI Job Hunter.lnk'); Working=$installRoot},
  @{Path=(Join-Path ([Environment]::GetFolderPath('Desktop')) 'AI Job Hunter.lnk'); Working=$installRoot}
)) {
  $shortcut = $shell.CreateShortcut($target.Path)
  $shortcut.TargetPath = $appScript
  $shortcut.WorkingDirectory = $target.Working
  $shortcut.Description = 'Start AI Job Hunter'
  $shortcut.IconLocation = "$env:SystemRoot\System32\SHELL32.dll,220"
  $shortcut.Save()
}

Remove-Item -LiteralPath $payloadRoot -Recurse -Force -ErrorAction SilentlyContinue
Start-Process -FilePath $appScript -WorkingDirectory $installRoot
Write-Host "AI Job Hunter installed to $installRoot"
Write-Host 'The app will start through Docker Desktop. The first launch may take a few minutes.'
