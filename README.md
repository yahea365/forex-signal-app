# ELIA 98

نرم‌افزار مستقل اندروید برای تحلیل بازار و ارائه هشدارهای معاملاتی. ELIA 98 از ELIA QUANT مستقل است و سفارش معاملاتی اجرا نمی‌کند.

## هویت مستقل
- Android release applicationId: `app.elia98.signal`
- Android debug applicationId: `app.elia98.signal.debug`
- نام نمایشی Android و PWA: `ELIA 98`
- کانال اعلان و شناسه اعلان‌ها مستقل هستند.
- داده‌ها، نشست‌ها، تاریخچه و تنظیمات روی سرویس و پایگاه داده مستقل ELIA 98 ذخیره می‌شوند.

## معماری داده بازار
- ELIA 98 مستقیماً از endpointهای عمومی و فقط‌خواندنی BiQuote استفاده می‌کند؛ همان خانواده feed که در کد ELIA QUANT برای Quoteهای Bid/Ask و DXY استفاده شده است.
- Quoteها: `https://biquote.io/api/EURUSD` و `https://biquote.io/api/GBPUSD`.
- کندل‌ها: endpointهای `/api/{SYMBOL}/ohlc` برای M5، M15، H1، H4 و D1.
- DXY و تقویم اقتصادی نیز مستقیماً از endpointهای BiQuote خوانده می‌شوند.
- برای دریافت قیمت عمومی BiQuote حساب Dukascopy/JForex لازم نیست.
- هیچ وابستگی‌ای به ELIA TRADE حذف‌شده وجود ندارد.
- ELIA QUANT تغییر نمی‌کند؛ ELIA 98 مصرف‌کننده مستقل و فقط‌خواندنی provider است.
- تا وقتی دریافت واقعی، تازگی، Bid/Ask، کندل بسته و منبع داده در اجرای Railway تأیید نشده‌اند، موتورهای تحلیل باید WAIT بمانند.
- در نبود داده معتبر، قیمت یا کندل ساختگی تولید نمی‌شود.

## استقرار Railway
این برنامه باید روی سرویس مستقل ELIA 98 مستقر بماند؛ آن را به سرویس ELIA QUANT متصل یا جایگزین نکنید.

**Build command**
```bash
pip install -r requirements.txt
```

**Start command**
```bash
uvicorn main:app --host 0.0.0.0 --port $PORT
```

**Persistent volume**
- یک Volume مستقل به سرویس ELIA 98 متصل باشد.
- Mount path: `/data`
- `FX_DATABASE_PATH=/data/elia98.sqlite3`

**Variables**
- `FX_ADMIN_USERNAME`: نام کاربری مدیر مستقل
- `FX_ADMIN_PASSWORD`: گذرواژه قوی؛ فقط در Railway Variables
- `FX_TOKEN_SECRET`: مقدار تصادفی محرمانه و مستقل
- `FX_DATABASE_PATH`: مسیر پایگاه داده روی Volume
- `FX_ALLOWED_ORIGINS`: مبدأهای مجاز
- `FX_DATA_PROVIDER=biquote`

Health check: `/healthz` یا `/api/health`.

## ساخت APK
Workflow ساخت آنلاین فقط با اجرای دستی فعال می‌شود و URL سرور اختصاصی ELIA 98 را می‌خواهد. آدرس سرور ELIA QUANT رد می‌شود. برای CI از `https://ci.invalid` فقط جهت کامپایل و ممیزی شناسه بسته استفاده می‌شود؛ این آدرس سرور واقعی نیست.

## ایمنی
- هیچ مسیر سفارش‌گذاری یا اجرای معامله وجود ندارد.
- فقط درخواست‌های GET به provider ارسال می‌شوند.
- کلید یا رمز provider در APK یا مخزن قرار نمی‌گیرد.
- داده کهنه، بازار بسته، Bid/Ask نامعتبر یا کندل ناقص رد می‌شود.
- وضعیت DXY/اخبار ناقص به‌عنوان وضعیت سالم یا «بدون خبر» نمایش داده نمی‌شود.
