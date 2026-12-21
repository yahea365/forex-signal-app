# راهنمای استقرار مستقل IMI روی VPS — Docker

**هدف:** آماده‌سازی استقرار Shadow Research بلافاصله پس از خرید VPS.  
**وضعیت:** فایل‌های استقرار آماده‌اند؛ هیچ سروری provision یا deploy نشده است.

## 1) فایل‌های آماده

- `Dockerfile`: تصویر Python 3.11، کاربر غیر root، healthcheck.
- `requirements-runtime.txt`: وابستگی‌های runtime بدون pytest.
- `compose.yaml`: یک نمونه app، داده پایدار SQLite، محدودیت سطح دسترسی کانتینر.
- `.dockerignore`: جلوگیری از ورود secrets، دیتابیس‌ها، تست‌ها و cache به build context.

## 2) مشخصات پیشنهادی VPS

- شروع سبک: 1 vCPU و 1 GB RAM فقط برای API، SQLite و فراخوانی مدل‌های خارجی؛ بک‌تست/کار سنگین باید صف‌بندی شود.
- ترجیح پایدارتر: 2 vCPU و 2 GB RAM یا بیشتر.
- فضای دیسک: حداقل 20 GB SSD برای سیستم، image و داده پژوهشی؛ retention و رشد واقعی باید پایش شود.
- یک instance فقط: برنامه از SQLite و scheduler درون‌پردازه‌ای استفاده می‌کند. چند replica یا چند worker می‌تواند باعث رقابت DB و اجرای چندباره scheduler شود.
- اجرای مدل زبانی محلی در این پلن هدف نیست؛ مدل‌ها از gateway خارجی فراخوانی می‌شوند.

این اعداد تخمین آغازین‌اند، نه benchmark یا تضمین ظرفیت. پس از خرید، load test و پایش RAM/CPU/IO باید انجام شود.

## 3) قبل از اجرای دستورات

1. VPS با Linux پشتیبانی‌شده و دسترسی root/SSH تهیه شود.
2. SSH key نصب و ورود با کلید آزمایش شود؛ قبل از اطمینان از ورود جایگزین، password login را غیرفعال نکنید.
3. دامنه‌ای که مالک کنترل می‌کند به IP سرور اشاره کند (A و در صورت استفاده AAAA).
4. Docker Engine و Docker Compose plugin از مستندات رسمی همان توزیع نصب شوند.
5. فقط پورت‌های موردنیاز SSH، HTTP و HTTPS در firewall باز بمانند؛ پورت 8000 عمومی نشود.

## 4) آماده‌سازی secretها

از پوشه `independent_market_intelligence`:

```bash
cp .env.example .env
chmod 600 .env
openssl rand -hex 32
```

خروجی فرمان آخر را به‌عنوان `IMI_API_TOKEN` در فایل محلی `.env` قرار دهید. مقدار را در Git، issue، log یا پیام عمومی ثبت نکنید.

مقادیر provider، API key هوش خارجی، dataset/license و هزینه‌ها فقط بعد از انتخاب vendor و دریافت مجوز واقعی تکمیل شوند. برای راه‌اندازی اولیه، کلیدهای خالی بمانند؛ برنامه باید fail-closed بماند.

## 5) ساخت و راه‌اندازی

```bash
docker compose -f compose.yaml config
docker compose -f compose.yaml build --pull
docker compose -f compose.yaml up -d
docker compose -f compose.yaml ps
docker compose -f compose.yaml logs --tail=100 imi
curl --fail http://127.0.0.1:8000/health
```

health فقط زنده‌بودن process را نشان می‌دهد. readiness عملیاتی را با Bearer token بررسی کنید:

```bash
curl --fail \
  -H "Authorization: Bearer $IMI_API_TOKEN" \
  http://127.0.0.1:8000/api/operations/readiness
```

برای اجرای فرمان دوم، متغیر `IMI_API_TOKEN` را در shell به‌صورت امن بارگذاری کنید؛ از قرار دادن token واقعی در history یا خروجی ترمینال خودداری کنید.

## 6) TLS و reverse proxy

Compose عمداً سرویس را فقط روی `127.0.0.1:8000` میزبان bind می‌کند. پس از تعیین دامنه، reverse proxy روی خود میزبان نصب شود و TLS معتبر بگیرد. نمونه Caddyfile:

```caddy
research.example.com {
    encode zstd gzip
    reverse_proxy 127.0.0.1:8000
}
```

نام دامنه نمونه است و باید با دامنه واقعی جایگزین شود. در firewall پورت 8000 را باز نکنید. Uvicorn فقط proxy محلی `127.0.0.1` را trusted می‌داند.

## 7) پس از بالا آمدن

- بررسی `/health`، readiness، logs، restart و reboot.
- تأیید مالکیت و ماندگاری volume با restart کانتینر.
- تست backup/restore قبل از ورود داده واقعی.
- پایش فضای دیسک، WAL، CPU، RAM، latency و هزینه gateway.
- تست egress در سطح firewall/DNS؛ allowlist در برنامه به‌تنهایی DNS pinning یا firewall نیست.
- قبل از اتصال feed، مجوز استفاده، retention، replay و نوع داده هر vendor ثبت شود.
- قبل از اتصال AI، provider/model/version، سقف هزینه و privacy terms تأیید شود.

## 8) Backup و rollback

برای backup سازگار با SQLite، ابتدا برنامه را متوقف کنید، سپس volume را archive کنید و دوباره بالا بیاورید:

```bash
docker compose -f compose.yaml stop imi
mkdir -p backups
docker run --rm \
  -v imi-research-data:/data:ro \
  -v "$PWD/backups:/backup" \
  alpine:3.20 \
  sh -c 'tar -czf /backup/imi-data-backup.tgz -C /data .'
docker compose -f compose.yaml start imi
```

بازیابی فقط در downtime برنامه و پس از نگهداری یک نسخه پشتیبان از volume فعلی انجام شود. فرمان `docker compose down -v` اجرا نشود؛ حذف volume، داده پژوهشی را از بین می‌برد.

## 9) مرزهای عملیاتی

- این استقرار فقط Shadow Research است.
- broker، order routing، auto-trading و live strategy promotion وجود ندارد و نباید با این راهنما فعال شود.
- هیچ داده synthetic یا fallback ساختگی مجاز نیست.
- کلیدها و رمزها وارد مخزن نمی‌شوند.
- یک replica و یک scheduler فعال بماند.
- اگر منبع داده/هوش خارجی تنظیم نشده باشد، نبود داده باید به WAIT/NO_DATA منتهی شود.

**معیار پایان استقرار پایه:** کانتینر non-root سالم، پورت عمومی 8000 بسته، TLS معتبر، token قوی، volume پایدار، backup/restore آزمایش‌شده و readiness صادقانه. این معیار، تأیید علمی یا مجوز سیگنال اجرایی نیست.
