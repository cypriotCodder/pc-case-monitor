# Installs LibreHardwareMonitor, turns on its web server (port 8085),
# and makes it start hidden & elevated at logon (no UAC prompt each boot).
# Run via setup_lhm.bat (it asks for admin once).
$ErrorActionPreference = 'Stop'

function Find-Lhm {
    $roots = @("$env:LOCALAPPDATA\Microsoft\WinGet\Packages", "$env:ProgramFiles", "${env:ProgramFiles(x86)}")
    foreach ($r in $roots) {
        if (Test-Path $r) {
            $hit = Get-ChildItem $r -Recurse -Filter LibreHardwareMonitor.exe -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($hit) { return $hit.FullName }
        }
    }
}

$exe = Find-Lhm
if (-not $exe) {
    Write-Host "Installing LibreHardwareMonitor with winget..."
    winget install --id LibreHardwareMonitor.LibreHardwareMonitor -e --accept-package-agreements --accept-source-agreements
    $exe = Find-Lhm
}
if (-not $exe) { throw "LibreHardwareMonitor.exe not found after install." }
Write-Host "Found: $exe"

Get-Process LibreHardwareMonitor -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep 1

# LHM keeps its settings in LibreHardwareMonitor.config next to the exe.
$cfgPath = Join-Path (Split-Path $exe) 'LibreHardwareMonitor.config'
$want = @{
    'runWebServerMenuItem' = 'true'; 'listenerPort' = '8085'
    'startMinMenuItem' = 'true'; 'minTrayMenuItem' = 'true'; 'minCloseMenuItem' = 'true'
}
if (Test-Path $cfgPath) { [xml]$xml = Get-Content $cfgPath -Raw }
else { [xml]$xml = '<?xml version="1.0" encoding="utf-8"?><configuration><appSettings /></configuration>' }
$app = $xml.configuration.SelectSingleNode('appSettings')
if (-not $app) { $app = $xml.configuration.AppendChild($xml.CreateElement('appSettings')) }
foreach ($k in $want.Keys) {
    $node = $app.SelectSingleNode("add[@key='$k']")
    if (-not $node) { $node = $app.AppendChild($xml.CreateElement('add')); $node.SetAttribute('key', $k) }
    $node.SetAttribute('value', $want[$k])
}
$xml.Save($cfgPath)
Write-Host "Web server enabled in $cfgPath"

# Scheduled task: start elevated at logon, no UAC prompt.
$action = New-ScheduledTaskAction -Execute $exe
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -RunLevel Highest -LogonType Interactive
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit 0
Register-ScheduledTask -TaskName 'LibreHardwareMonitor (PC Case Monitor)' -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings -Force | Out-Null
Write-Host "Autostart task registered."

Start-ScheduledTask -TaskName 'LibreHardwareMonitor (PC Case Monitor)'
Start-Sleep 5
try {
    $null = Invoke-WebRequest http://localhost:8085/data.json -UseBasicParsing -TimeoutSec 5
    Write-Host "`nOK - CPU temperature source is running on port 8085." -ForegroundColor Green
} catch {
    Write-Host "`nLHM started but web server didn't answer yet. Open LHM from the tray and check Options > Remote Web Server > Run." -ForegroundColor Yellow
}
