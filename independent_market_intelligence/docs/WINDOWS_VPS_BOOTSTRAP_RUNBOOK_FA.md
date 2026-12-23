# راهنمای نصب IMI روی Windows VPS

## محدوده و ایمنی
- این نصب فقط پوشهٔ `independent_market_intelligence` را اجرا می‌کند؛ فایل‌ها و سرویس ELIA QUANT/ELIA98 را تغییر نمی‌دهد.
- IMI در حالت `SHADOW_RESEARCH_ONLY` می‌ماند؛ معامله، اتصال بروکر و بازکردن پورت ورودی فعال نمی‌شود.
- نصب‌کنندهٔ Windows در `scripts/windows-vps-bootstrap.ps1` است؛ در ریشهٔ مخزن یا پوشهٔ app نیست.
- اسکریپت فعلاً از commit پایهٔ تأییدشدهٔ `26f0f625d4504cd4636347e617ac7bff5f0adba4` منبع می‌گیرد. تغییرات bootstrap در شاخهٔ hardening هستند؛ این commit pin شده تا دانلود از شاخهٔ متغیر/نیمه‌کاره رخ ندهد.

## پیش‌نیاز
Windows Server 2019/2022، PowerShell 5.1، دسترسی Administrator، حداقل 3GB فضای خالی، خروجی HTTPS به GitHub و python.org. Git و winget لازم نیست.

## اجرا از پنل VPS / Console
PowerShell را با Run as Administrator باز کن. دستورها از نسخهٔ hardening ثابت‌شده روی commit `44a90ba31f1c7fb2df9a66fa44b5b6e48d6c9bd3` دریافت می‌شوند؛ این اسکریپت خودِ برنامه را از commit پایهٔ `26f0f625d4504cd4636347e617ac7bff5f0adba4` نصب می‌کند تا سورس برنامه قابل بازتولید بماند.

```powershell
New-Item -ItemType Directory -Force C:\IMI-Research | Out-Null
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$u = "https://raw.githubusercontent.com/yahea365/forex-signal-app/44a90ba31f1c7fb2df9a66fa44b5b6e48d6c9bd3/independent_market_intelligence/scripts/windows-vps-bootstrap.ps1"
Invoke-WebRequest -Uri $u -OutFile C:\IMI-Research\windows-vps-bootstrap.ps1 -UseBasicParsing
Unblock-File C:\IMI-Research\windows-vps-bootstrap.ps1
Set-ExecutionPolicy -Scope Process Bypass -Force
C:\IMI-Research\windows-vps-bootstrap.ps1
```

قبل اجرا، متن اسکریپت را بازبینی کن. این نصب به دسترسی Administrator نیاز دارد و فقط برای محیط پژوهش سایه است.

## کارهای اسکریپت
1. کنترل Administrator، فضای دیسک و HTTPS.
2. دانلود سورس IMI از commit ثابت و Python 3.11.9 در صورت نبود آن؛ فایل نصب Python قبل از اجرا با Authenticode بررسی می‌شود و فقط امضای معتبر پذیرفته می‌شود.
3. بررسی وجود `app/main.py` و `requirements-runtime.txt`.
4. حفظ `.env` و داده‌های SQLite قبلی و ساخت backup برنامهٔ قبلی؛ ACL فایل `.env` با SIDهای ثابت Windows تنظیم می‌شود تا به نام گروه‌های محلی/زبان وابسته نباشد.
5. ساخت venv، نصب runtime dependencies و تست import.
6. ثبت Scheduled Task با اجرا تحت SYSTEM و bind فقط روی `127.0.0.1:8000`.
7. انتظار تا 90 ثانیه و بررسی `/health`؛ در شکست، نمایش آخر log و توقف با خطا.

## بررسی پس از نصب
- `http://127.0.0.1:8000/health` باید HTTP 200 بدهد.
- `http://127.0.0.1:8000/api/operations/readiness` فقط گزارش تشخیصی است؛ وضعیت live/trading نباید Ready شود.
- Log: `C:\IMI-Research\logs\imi.log`
- Scheduled Task: `IMI-Research-Shadow`
- اجرای دستی: `C:\IMI-Research\run-imi.cmd`

## RDP و خطای 0x7
Bootstrap نصب IMI است و RDP را تعمیر نمی‌کند. اگر اتصال Remote Desktop خطا می‌دهد، از پنل ارائه‌دهنده Console/VNC را باز کن و داخل Windows بررسی کن:
```powershell
Get-Service TermService
Get-NetTCPConnection -LocalPort 3389 -State Listen
Get-NetFirewallRule -DisplayGroup "Remote Desktop" | Select DisplayName,Enabled,Profile,Action
```
اگر Console هم باز نشود، مشکل در سطح VPS/پنل/شبکهٔ میزبان است و باید از پشتیبانی ارائه‌دهنده پیگیری شود. از نصب مجدد Windows یا حذف VPS به‌عنوان قدم اول استفاده نکن.

## عیب‌یابی نصب
- GitHub یا python.org unreachable: خروجی HTTPS، DNS، proxy و ساعت سیستم را بررسی کن.
- Python installer fail: log خطای installer و فضای دیسک را بررسی کن.
- pip fail: اتصال HTTPS و log نصب را بررسی کن؛ اسکریپت با exit code خطا متوقف می‌شود.
- Health fail: `C:\IMI-Research\logs\imi.log` را ببین؛ نصب قبلی در `C:\IMI-Research\backup-imi-<timestamp>` باقی می‌ماند.
- این اسکریپت Windows Server را reboot نمی‌کند، فایروال ورودی را تغییر نمی‌دهد و هیچ provider credential یا trading key نمی‌سازد.
