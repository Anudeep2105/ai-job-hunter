$ErrorActionPreference = 'Stop'
$installRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
docker compose --project-directory $installRoot --env-file (Join-Path $installRoot '.env') down
Remove-Item -LiteralPath (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\AI Job Hunter') -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath (Join-Path ([Environment]::GetFolderPath('Desktop')) 'AI Job Hunter.lnk') -Force -ErrorAction SilentlyContinue
Write-Host "Services stopped. Files remain in $installRoot so the PostgreSQL volume and configuration are recoverable."
