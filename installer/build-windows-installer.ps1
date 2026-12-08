$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$buildRoot = Join-Path $env:TEMP ('AIJobHunterIExpress-' + [guid]::NewGuid().ToString('N'))
$sourceRoot = Join-Path $buildRoot 'source'
$payloadRoot = Join-Path $buildRoot 'payload'
$distRoot = Join-Path $repoRoot 'outputs'
$targetExe = Join-Path $distRoot 'AI-Job-Hunter-v1.1.0-Setup.exe'

New-Item -ItemType Directory -Path $sourceRoot,$payloadRoot,$distRoot -Force | Out-Null
$exclude = @('outputs','work','.git','node_modules','dist','__pycache__','.env')
Get-ChildItem -LiteralPath $repoRoot -Force | Where-Object { $exclude -notcontains $_.Name -and $_.Name -ne 'installer' } | ForEach-Object {
  Copy-Item -LiteralPath $_.FullName -Destination $payloadRoot -Recurse -Force
}
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'start.ps1') -Destination $payloadRoot
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'start.cmd') -Destination $payloadRoot
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'stop.cmd') -Destination $payloadRoot
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'uninstall.ps1') -Destination $payloadRoot
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'README-WINDOWS.md') -Destination $payloadRoot
Compress-Archive -Path (Join-Path $payloadRoot '*') -DestinationPath (Join-Path $sourceRoot 'ai-job-hunter-payload.zip') -CompressionLevel Optimal
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'setup.cmd') -Destination $sourceRoot
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'install.ps1') -Destination $sourceRoot

$sedPath = Join-Path $buildRoot 'AI-Job-Hunter-v1.1.0-Setup.sed'
$sed = @"
[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=1
HideExtractAnimation=0
UseLongFileName=1
InsideCompressed=0
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=%InstallPrompt%
DisplayLicense=%DisplayLicense%
FinishMessage=%FinishMessage%
TargetName=%TargetName%
FriendlyName=%FriendlyName%
AppLaunched=%AppLaunched%
PostInstallCmd=%PostInstallCmd%
AdminQuietInstCmd=%AdminQuietInstCmd%
UserQuietInstCmd=%UserQuietInstCmd%
SourceFiles=SourceFiles
[SourceFiles]
SourceFiles0=$sourceRoot\
[SourceFiles0]
%FILE0%=
%FILE1%=
%FILE2%=
[Strings]
InstallPrompt=
DisplayLicense=
FinishMessage=AI Job Hunter has been installed. A shortcut is available on the Desktop and Start Menu.
TargetName="$targetExe"
FriendlyName=AI Job Hunter v1.1.0 Setup
AppLaunched=setup.cmd
PostInstallCmd=<None>
AdminQuietInstCmd=
UserQuietInstCmd=
FILE0="setup.cmd"
FILE1="install.ps1"
FILE2="ai-job-hunter-payload.zip"
"@
[IO.File]::WriteAllText($sedPath,$sed,[Text.Encoding]::ASCII)
Write-Host "IExpress source: $sedPath"
$iexpress = Start-Process -FilePath "$env:WINDIR\System32\iexpress.exe" -ArgumentList @('/N','/Q',$sedPath) -Wait -PassThru
Write-Host "IExpress exit code: $($iexpress.ExitCode)"
if (-not (Test-Path -LiteralPath $targetExe)) { throw 'IExpress did not create the installer executable.' }
Write-Host "Created $targetExe"
Write-Host "Size: $([Math]::Round((Get-Item -LiteralPath $targetExe).Length / 1MB,2)) MB"
