# ELIA 98 — معماری مستقل و اتصال داده فقط‌خواندنی

## اصل استقلال
- ELIA QUANT باید بدون تغییر باقی بماند.
- ELIA 98 Backend، Railway service، Volume، پایگاه داده، تاریخچه، تنظیمات، نشست‌ها و اعلان‌های مستقل دارد.
- هر دو نرم‌افزار می‌توانند هم‌زمان نصب و اجرا شوند.
- ELIA 98 هیچ درخواست نوشتن، تنظیمات یا فرمانی به ELIA QUANT ارسال نمی‌کند.

## منبع داده
- ELIA 98 مستقیماً از endpointهای عمومی BiQuote استفاده می‌کند؛ همان خانواده منبعی که در کد ELIA QUANT برای Quoteهای زنده Bid/Ask و DXY استفاده شده است.
- Quoteها برای EURUSD و GBPUSD با timestamp، وضعیت بازار، Bid، Ask و source اعتبارسنجی می‌شوند.
- کندل‌های بسته M5/M15/H1/H4/D1 از endpointهای BiQuote OHLC دریافت می‌شوند؛ کندل باز، ناقص، تکراری یا نامعتبر حذف می‌شود.
- DXY و تقویم اقتصادی از endpointهای مستقل BiQuote خوانده می‌شوند.
- Dukascopy/JForex برای این مسیر نیاز نیست و حساب کاربری جدیدی درخواست نمی‌شود.
- ELIA TRADE حذف شده است؛ هیچ آدرس، توکن یا endpoint متعلق به آن نباید استفاده شود.
- کد ELIA QUANT صرفاً برای شناسایی قرارداد provider بررسی شده؛ هیچ commit، deploy، variable change یا restart روی آن انجام نمی‌شود.

## قرارداد Snapshot
هر snapshot شامل provider، snapshot_id، as_of_ms، received_at_ms، quotes، bars، dxy، news و data_valid است.
- Quote باید از نظر timestamp تازه، بازار باز، Bid/Ask مثبت و Ask بزرگ‌تر یا مساوی Bid باشد.
- کندل باید بسته و از نظر OHLC معتبر باشد.
- برای هر جفت‌ارز و هر تایم‌فریم حداقل ۶۰ کندل معتبر لازم است.
- اگر quote یا کندل الزامی در دسترس نباشد، Snapshot به‌عنوان کامل معرفی نمی‌شود.
- وضعیت ناقص DXY یا اخبار صریحاً unknown/partial می‌ماند.

## تحلیل و ریسک
- موتورهای ELIA 98 مستقل هستند.
- دو جفت‌ارز: EURUSD و GBPUSD.
- سه افق: SCALP، SWING و MULTI_DAY.
- نبود داده معتبر باید WAIT تولید کند؛ هیچ fallback ساختگی مجاز نیست.
- هیچ سفارش یا معامله خودکاری اجرا نمی‌شود.
