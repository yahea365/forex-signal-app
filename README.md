# ELIA 98

نرم‌افزار مستقل اندروید برای تحلیل بازار و ارائه هشدارهای معاملاتی. ELIA 98 از نسخه مرجع مستقل است و سفارش معاملاتی اجرا نمی‌کند.

## هویت مستقل
- Android release applicationId: `app.elia98.signal`
- Android debug applicationId: `app.elia98.signal.debug`
- نام نمایشی Android و PWA: `ELIA 98`
- کانال اعلان و شناسه اعلان‌ها مستقل هستند.
- داده‌ها و نشست‌ها باید روی سرویس و پایگاه داده مستقل ELIA 98 ذخیره شوند.

## استقرار Railway
این شاخه برای سرویس اختصاصی ELIA 98 آماده می‌شود؛ آن را به سرویس نسخه مرجع متصل نکنید.

**Build command**
```bash
pip install -r requirements.txt
```

**Start command**
```bash
uvicorn main:app --host 0.0.0.0 --port $PORT
```

**Persistent volume**
- یک Volume مستقل به سرویس ELIA 98 متصل کنید.
- Mount path: `/data`
- متغیر `FX_DATABASE_PATH=/data/elia98.sqlite3`

**Variables**
- `FX_ADMIN_USERNAME`: نام کاربری مدیر مستقل
- `FX_ADMIN_PASSWORD`: گذرواژه قوی؛ فقط در Railway Variables
- `FX_TOKEN_SECRET`: مقدار تصادفی محرمانه و مستقل
- `FX_DATABASE_PATH`: مسیر پایگاه داده روی Volume
- `FX_ALLOWED_ORIGINS`: مبدأهای مجاز
- `FX_DATA_PROVIDER=disabled` تا زمان اتصال و اعتبارسنجی منبع داده

Health check: `/healthz` یا `/api/health`.

## ساخت APK
Workflow ساخت آنلاین فقط با اجرای دستی فعال می‌شود و URL سرور اختصاصی ELIA 98 را می‌خواهد. آدرس سرور نسخه مرجع رد می‌شود. برای CI از `https://ci.invalid` فقط جهت کامپایل و ممیزی شناسه بسته استفاده می‌شود؛ این آدرس سرور واقعی نیست.

## وضعیت فعلی
- جداسازی شناسه نصب، نام رابط، PWA و اعلان‌ها: پیاده‌سازی شده.
- API مستقل با نام سرویس ELIA 98 و مسیر health check: پیاده‌سازی شده.
- مسیر پایگاه داده مستقل و قابل اتصال به Volume: پیاده‌سازی شده.
- آزمون‌های Backend و ساخت Android در GitHub Actions: در حال اجرا/اعتبارسنجی.
- سرویس Railway اختصاصی، Volume، داده زنده و موتورهای سیگنال: هنوز راه‌اندازی و تأیید نشده‌اند.

تا پیش از اتصال منبع قیمت معتبر و آزمون آن، API عمداً سیگنال صادر نمی‌کند. داده مصنوعی یا خروجی آزمایشی به‌عنوان سیگنال واقعی نمایش داده نمی‌شود.
