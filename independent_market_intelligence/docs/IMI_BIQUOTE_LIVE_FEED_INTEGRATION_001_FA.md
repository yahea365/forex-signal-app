# اتصال موقت و فقط‌خواندنی BiQuote — IMI-BIQUOTE-LIVE-001

تاریخ: 2026-12-23  
شاخه: `imi/biquote-live-market-terminal`

## دامنه

این تغییر یک adapter محدود و فقط‌خواندنی برای quoteهای EURUSD، GBPUSD، USDJPY و DXY اضافه می‌کند و آن‌ها را در صفحهٔ «قیمت زنده» ترمینال حرفه‌ای IMI نمایش می‌دهد.

- Provider: https://biquote.io
- مستندات: https://api.biquote.io/docs/
- Endpoint: `GET /api/{symbol}`
- بدون API key یا ثبت‌نام برای read endpointها.
- سقف anonymous اعلام‌شده: 15,000 درخواست در دقیقه/IP؛ پاسخ 429 باید رعایت شود.
- داده‌ها از feedهای MT5/CFD هستند؛ indicative، نه قیمت رسمی بورس و نه تضمین fill بروکر.
- بروزرسانی رابط کاربر هر 30 ثانیه؛ درخواست‌ها فقط هنگام بازبودن صفحه انجام می‌شوند.

## اعتبار و رفتار fail-closed

هر quote باید symbol مورد انتظار، JSON معتبر، Bid/Ask/Mid مثبت و finite، Bid ≤ Ask و timestamp دارای timezone داشته باشد. سن quote از timestamp و quoteAgeSeconds محاسبه می‌شود.

- FRESH: marketState=open، stale=false و age ≤ 180s.
- CLOSED: بازار بسته؛ آخرین قیمت فقط با برچسب بسته نمایش داده می‌شود.
- STALE: quote کهنه یا provider آن را stale اعلام کرده است.
- پاسخ نامعتبر/خطا هرگز با قیمت ساختگی یا دادهٔ قبلی به‌عنوان live جایگزین نمی‌شود.
- فقط نمادهای allowlist شده پذیرفته می‌شوند.

## مرزهای عملیاتی

این تغییر صرفاً دریافت و نمایش quote را فعال می‌کند. این feed به‌تنهایی:
- سیگنال BUY/SELL صادر نمی‌کند؛
- مجوز ورود به موتورهای عملیاتی یا ارتقای علمی نیست؛
- دادهٔ کافی برای ادعای win-rate، کیفیت اجرا یا سودآوری فراهم نمی‌کند؛
- به broker، MT4، حساب demo یا order-routing وصل نمی‌شود.

وضعیت فعلی signal emission و trading همچنان DISABLED است. خروجی‌های موجود در بخش research candidates تشخیصی‌اند و نه سیگنال معاملاتی. فعال‌سازی directional signal نیازمند کندل‌های معتبر، replay و اعتبارسنجی مستقل با spread/commission/slippage/swap و holdout واقعی است.

## وضعیت آزمون

این سند مشخصات تغییر را ثبت می‌کند؛ اتصال شبکه‌ای واقعی، آزمون end-to-end روی VPS و تأیید Terms/مجوز هنوز باید در CI و محیط مستقر اثبات شوند. CI سبز به‌تنهایی تأیید کیفیت بازار یا مجوز بازتوزیع نیست.
