# IMI Windows Server bootstrap - SHADOW RESEARCH ONLY
# Run once in elevated PowerShell. Does not open firewall or enable trading.
$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Root = "C:\IMI-Research"
$App = "$Root\independent_market_intelligence"
$Logs = "$Root\logs"
$PyInstaller = "$Root\python-installer.exe"
$Zip = "$Root\source.zip"
$BranchZip = "https://github.com/yahea365/forex-signal-app/archive/refs/heads/independent-market-intelligence/bootstrap.zip"
New-Item -ItemType Directory -Force -Path $Root,$Logs | Out-Null
Write-Host "Downloading Python 3.11 and the isolated IMI research branch..."
Invoke-WebRequest -Uri "https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe" -OutFile $PyInstaller
Invoke-WebRequest -Uri $BranchZip -OutFile $Zip
$P = Start-Process $PyInstaller -ArgumentList "/quiet InstallAllUsers=1 Include_pip=1 Include_launcher=1 TargetDir=C:\Python311" -Wait -PassThru
if ($P.ExitCode -ne 0) { throw "Python installation failed: $($P.ExitCode)" }
$Extract = "$Root\extract"
Remove-Item $Extract -Recurse -Force -ErrorAction SilentlyContinue
Expand-Archive $Zip $Extract -Force
$Repo = Get-ChildItem $Extract -Directory | Select-Object -First 1
$Source = "$($Repo.FullName)\independent_market_intelligence"
if (!(Test-Path "$Source\app\main.py")) { throw "Research app was not found in branch archive." }
if (Test-Path $App) { Copy-Item $App "$Root\backup-$(Get-Date -Format yyyyMMdd-HHmmss)" -Recurse }
New-Item -ItemType Directory -Force -Path $App | Out-Null
Copy-Item "$Source\*" $App -Recurse -Force
$Python = "C:\Python311\python.exe"
& $Python -m venv "$App\.venv"
$Vpy = "$App\.venv\Scripts\python.exe"
& $Vpy -m pip install --upgrade pip
& $Vpy -m pip install -r "$App\requirements-runtime.txt"
$Api = [BitConverter]::ToString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32)).Replace("-", "")
$Chief = [BitConverter]::ToString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32)).Replace("-", "")
@"
IMI_ENV=production
IMI_API_TOKEN=$Api
IMI_CHIEF_REVIEW_TOKEN=$Chief
IMI_ENABLE_SCHEDULER=true
IMI_TIMEZONE=Europe/Berlin
IMI_AUDIT_HOUR=22
IMI_AUDIT_MINUTE=30
IMI_WEEKLY_QUALITY_HOUR=20
IMI_WEEKLY_QUALITY_MINUTE=0
IMI_APPROVED_DATA_SOURCES=
IMI_APPROVED_SPECIALIST_PROVIDERS=
IMI_MARKET_SCAN_ENABLED=false
IMI_SPREAD_BPS=
IMI_COMMISSION_BPS=
IMI_SLIPPAGE_BPS=
IMI_SWAP_BPS=
"@ | Set-Content "$App\.env" -Encoding ASCII
icacls "$App\.env" /inheritance:r /grant:r "Administrators:F" "SYSTEM:F" | Out-Null
$Cmd = "$Root\run-imi.cmd"
@"
@echo off
cd /d "$App"
"$Vpy" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 >> "$Logs\imi.log" 2>&1
"@ | Set-Content $Cmd -Encoding ASCII
$Action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c $Cmd"
$Trigger = New-ScheduledTaskTrigger -AtStartup
$Principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$Settings = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName "IMI-Research-Shadow" -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Force | Out-Null
Start-ScheduledTask -TaskName "IMI-Research-Shadow"
Start-Sleep -Seconds 10
Invoke-WebRequest -Uri "http://127.0.0.1:8000/health" -UseBasicParsing -TimeoutSec 10
Write-Host "IMI SHADOW RESEARCH is running at http://127.0.0.1:8000/ . No public firewall port was opened." -ForegroundColor Green
Write-Host "Provider feeds and external AI are not configured; trading remains disabled."
