# EA محدود به Alpari MT4 Demo — آماده‌سازی کد ۰۰۱

- مسیر: `mt4/Experts/IMI_Alpari_Demo_Only_EA.mq4`
- وضعیت: source موجود و static CI checks سبز؛ **کامپایل MetaEditor و آزمون ترمینال انجام نشده**
- مدل: single-shot manual-input؛ نه دریافت‌کننده خودکار سیگنال از API

## حفاظ‌ها

- `EnableDemoOrders=false` به‌صورت پیش‌فرض.
- `IsDemo()` باید true باشد.
- `AccountCompany()` باید Alpari را نشان دهد.
- نام سرور ترمینال باید دقیقاً با `AllowedDemoServer` غیرخالی که اپراتور وارد می‌کند برابر باشد.
- نماد باید در allowlist صریح باشد.
- حجم با min/max/step ترمینال کنترل می‌شود؛ tick value/size و spread باید معتبر باشند.
- حداقل فاصله SL/TP، margin و اجازه معامله ترمینال بررسی می‌شوند.
- SignalId یک‌بارمصرف است و باید ۱۲ تا ۲۰ نویسه امن باشد؛ زمان تولید و انقضای سیگنال الزامی است و عمر پیش‌فرض بیش از ۱۲۰ ثانیه رد می‌شود. spread، هویت حساب و هندسه SL/TP بلافاصله پیش از OrderSend دوباره کنترل می‌شوند. Global Variable پیش از تنها تلاش OrderSend ثبت می‌شود؛ ambiguous/failure به retry خودکار منجر نمی‌شود.
- هیچ Live mode، شبکه خارجی، OrderClose یا fallback به سرور دیگر وجود ندارد.

## محدودیت‌ها و Gateهای باز

این EA فعلاً از inputهای دستی استفاده می‌کند و هنوز به API سازمان یا feed سیگنال متصل نیست. این محدودیت عمدی است تا هیچ candidate پژوهشی بدون دروازه علمی و اجرایی به فرمان بروکر تبدیل نشود.

CI فقط تست ایستای متن MQL4 را اجرا می‌کند. کامپایل واقعی، Strategy Tester، بررسی رفتار سرور و آزمون read-only حساب Alpari Demo نیازمند MT4/MetaEditor روی Windows و حساب Demo واقعی است. تا آن زمان EA نباید روی ترمینال نصب یا EnableDemoOrders فعال شود. اجرای سفارش Demo نیز به تأیید جداگانه پس از تکمیل Gateهای امنیت و ریسک نیاز دارد.

هیچ credential در کد یا Git ثبت نشده است.
