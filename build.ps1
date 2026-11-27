# Builds release\PCCaseMonitor-Setup.exe
#   1) PCCaseMonitor.exe (folder build: starts fast, fewer antivirus false alarms)
#   2) installer exe that carries that folder inside it
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

python -m PyInstaller --noconfirm --clean --windowed --name PCCaseMonitor --icon "$PSScriptRoot\icon.ico" `
    --version-file "$PSScriptRoot\version_app.txt" --workpath build\work --distpath build\dist --specpath build monitor.py
if ($LASTEXITCODE) { throw "app build failed" }

$app = 'build\dist\PCCaseMonitor'
Copy-Item config.json, icon.ico, setup_lhm.ps1 $app -Force

python -m PyInstaller --noconfirm --clean --onefile --windowed --name PCCaseMonitor-Setup `
    --icon "$PSScriptRoot\icon.ico" --add-data "$PSScriptRoot\$app;app" `
    --version-file "$PSScriptRoot\version_setup.txt" --workpath build\work-setup --distpath release --specpath build installer.py
if ($LASTEXITCODE) { throw "setup build failed" }

$f = Get-Item release\PCCaseMonitor-Setup.exe
"Built {0} ({1:N1} MB)" -f $f.FullName, ($f.Length / 1MB)
