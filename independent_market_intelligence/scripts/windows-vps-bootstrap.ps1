# IMI Windows VPS bootstrap — SHADOW RESEARCH ONLY
# Run in elevated Windows PowerShell 5.1 or later.
# Installs only the IMI subfolder; does not open inbound ports or enable trading.
$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Root = "C:\IMI-Research"
$App = Join-Path $Root "independent_market_intelligence"
$Stage = Join-Path $Root "stage-imi"
$Logs = Join-Path $Root "logs"
$PyInstaller = Join-Path $Root "python-installer.exe"
$Zip = Join-Path $Root "source.zip"
$Python = "C:\Python311\python.exe"
$TaskName = "IMI-Research-Shadow"
$PinnedCommit = "26f0f625d4504cd4636347e617ac7bff5f0adba4"
$ArchiveUrl = "https://github.com/yahea365/forex-signal-app/archive/$PinnedCommit.zip"

New-Item -ItemType Directory -Force -Path $Root,$Logs | Out-Null
Write-Host "[1/8] Checking elevation, disk and HTTPS..."
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "Run this script as Administrator (elevated PowerShell)."
}
$drive = Get-PSDrive -Name C
if ($drive.Free -lt 3GB) { throw "At least 3 GB free on C: is required." }
try { Invoke-WebRequest -Uri "https://github.com" -UseBasicParsing -TimeoutSec 20 | Out-Null }
catch { throw "HTTPS to GitHub failed. Check VPS outbound network/proxy/DNS: $($_.Exception.Message)" }

Write-Host "[2/8] Downloading pinned IMI source and Python 3.11..."
Invoke-WebRequest -Uri $ArchiveUrl -OutFile $Zip -UseBasicParsing -TimeoutSec 180
if (!(Test-Path $Python)) {
    Invoke-WebRequest -Uri "https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe" -OutFile $PyInstaller -UseBasicParsing -TimeoutSec 180
    $signature = Get-AuthenticodeSignature -FilePath $PyInstaller
    if ($signature.Status -ne "Valid") { throw "Python installer Authenticode signature is not valid: $($signature.Status)" }
    $install = Start-Process -FilePath $PyInstaller -ArgumentList "/quiet InstallAllUsers=1 Include_pip=1 Include_launcher=1 TargetDir=C:\Python311" -Wait -PassThru
    if ($install.ExitCode -ne 0) { throw "Python installer exit code: $($install.ExitCode)" }
}
if (!(Test-Path $Python)) { throw "Python installation did not create $Python" }
& $Python --version
if ($LASTEXITCODE -ne 0) { throw "Python check failed." }

Write-Host "[3/8] Extracting and verifying app source..."
if (Test-Path $Stage) { Remove-Item $Stage -Recurse -Force }
$Extract = Join-Path $Root "extract"
if (Test-Path $Extract) { Remove-Item $Extract -Recurse -Force }
Expand-Archive -Path $Zip -DestinationPath $Extract -Force
$Repo = Get-ChildItem $Extract -Directory | Select-Object -First 1
if (!$Repo) { throw "Archive extraction produced no repository folder." }
$Source = Join-Path $Repo.FullName "independent_market_intelligence"
if (!(Test-Path (Join-Path $Source "app\main.py")) -or !(Test-Path (Join-Path $Source "requirements-runtime.txt"))) {
    throw "IMI app entrypoint or runtime requirements missing in pinned archive."
}
New-Item -ItemType Directory -Force -Path $Stage | Out-Null
Copy-Item (Join-Path $Source "*") $Stage -Recurse -Force

Write-Host "[4/8] Preserving local environment and SQLite research data..."
if (Test-Path (Join-Path $App ".env")) { Copy-Item (Join-Path $App ".env") (Join-Path $Stage ".env") -Force }
if (Test-Path (Join-Path $App "data")) { Copy-Item (Join-Path $App "data") (Join-Path $Stage "data") -Recurse -Force }
if (!(Test-Path (Join-Path $Stage ".env"))) {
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
"@ | Set-Content (Join-Path $Stage ".env") -Encoding ASCII
}
icacls (Join-Path $Stage ".env") /inheritance:r /grant:r "*S-1-5-32-544:F" "*S-1-5-18:F" | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Could not restrict .env ACL." }

Write-Host "[5/8] Creating isolated Python environment and installing runtime..."
& $Python -m venv (Join-Path $Stage ".venv")
if ($LASTEXITCODE -ne 0) { throw "venv creation failed." }
$Vpy = Join-Path $Stage ".venv\Scripts\python.exe"
& $Vpy -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }
& $Vpy -m pip install -r (Join-Path $Stage "requirements-runtime.txt")
if ($LASTEXITCODE -ne 0) { throw "Runtime dependency installation failed." }
& $Vpy -c "import fastapi, uvicorn, pydantic; print('Runtime imports OK')"
if ($LASTEXITCODE -ne 0) { throw "Runtime import smoke test failed." }

Write-Host "[6/8] Replacing application files safely..."
# Stop a prior IMI task first; do not let an old listener satisfy the new health check.
$ExistingTask = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($ExistingTask) { Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue }
for ($i = 0; $i -lt 6; $i++) {
    $Listener = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
    if (!$Listener) { break }
    Start-Sleep -Seconds 5
}
$Listener = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($Listener) { throw "Port 8000 is still occupied after stopping the previous IMI task; refusing to replace files or accept a false health check." }
$Backup = Join-Path $Root ("backup-imi-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
if (Test-Path $App) { Move-Item $App $Backup }
Move-Item $Stage $App
$Vpy = Join-Path $App ".venv\Scripts\python.exe"
$Cmd = Join-Path $Root "run-imi.cmd"
@"
@echo off
cd /d "$App"
"$Vpy" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 >> "$Logs\imi.log" 2>&1
"@ | Set-Content $Cmd -Encoding ASCII

Write-Host "[7/8] Registering restricted localhost-only scheduled task..."
$Action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c $Cmd"
$Trigger = New-ScheduledTaskTrigger -AtStartup
$Principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$Settings = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Force | Out-Null
Start-ScheduledTask -TaskName $TaskName

Write-Host "[8/8] Waiting for local health check..."
$Healthy = $false
for ($i = 0; $i -lt 18; $i++) {
    Start-Sleep -Seconds 5
    try {
        $response = Invoke-WebRequest -Uri "http://127.0.0.1:8000/health" -UseBasicParsing -TimeoutSec 5
        if ($response.StatusCode -eq 200) { $Healthy = $true; break }
    } catch { }
}
if (!$Healthy) {
    Write-Host "Health check FAILED. Recent log output:" -ForegroundColor Red
    if (Test-Path (Join-Path $Logs "imi.log")) { Get-Content (Join-Path $Logs "imi.log") -Tail 80 }
    if ($Backup -and (Test-Path $Backup)) {
        Write-Host "Rolling back to the previous app backup..." -ForegroundColor Yellow
        Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        $FailedApp = Join-Path $Root ("failed-imi-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
        if (Test-Path $App) { Move-Item $App $FailedApp }
        Move-Item $Backup $App
        Start-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        Write-Host "Previous app restored. Failed staged app preserved at: $FailedApp"
    }
    throw "IMI did not become healthy. Previous app backup: $Backup"
}
Write-Host "IMI SHADOW RESEARCH is healthy at http://127.0.0.1:8000/ ." -ForegroundColor Green
Write-Host "No inbound firewall port was opened. Provider feeds are unconfigured and trading remains disabled."
Write-Host "Backup of prior installation (if any): $Backup"
