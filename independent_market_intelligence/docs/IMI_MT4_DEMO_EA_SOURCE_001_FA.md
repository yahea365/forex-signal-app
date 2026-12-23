# EA محدود به Alpari MT4 Demo — آماده‌سازی کد ۰۰۱

- مسیر: `mt4/Experts/IMI_Alpari_Demo_Only_EA.mq4`
- وضعیت: source موجود و static CI checks سبز؛ **کامپایل MetaEditor و آزمون ترمینال انجام نشده**
- مدل: single-shot manual-input؛ نه دریافت‌کننده خودکار سیگنال از API

## حفاظ‌ها

- `EnableDemoOrders=false` به‌صورت پیش‌فرض.
- `IsDemo()` باید true باشد.
- `AccountCompany()` باید Alpari را نشان دهد.
- سرور پیش‌فرض `AllowedDemoServer` برابر `Alpari-Demo` تنظیم شده است؛ EA فقط در صورت تطابق دقیق نام گزارش‌شده توسط خود MT4 آن را می‌پذیرد.
- نماد باید در allowlist صریح باشد.
- حجم با min/max/step ترمینال کنترل می‌شود؛ tick value/size و spread باید معتبر باشند.
- حداقل فاصله SL/TP، margin و اجازه معامله ترمینال بررسی می‌شوند.
- SignalId یک‌بارمصرف است و باید ۱۲ تا ۲۰ نویسه امن باشد؛ زمان تولید و انقضای سیگنال الزامی است، باید بر اساس ساعت سرور بروکر (TimeCurrent) باشند نه UTC یا ساعت رایانه، و عمر پیش‌فرض بیش از ۱۲۰ ثانیه رد می‌شود. تازگی سیگنال، هویت حساب، spread، مجوز نماد، lot-step، margin و هندسه SL/TP بلافاصله پیش از OrderSend دوباره کنترل می‌شوند. claim موقت با Compare-and-Set برای جلوگیری از رقابت دو chart instance روی یک SignalId گرفته می‌شود و سپس marker پایدار قبل از تنها تلاش OrderSend نوشته می‌شود؛ پس از تثبیت marker پایدار، claim موقت آزاد می‌شود. اگر claim یا marker پایدار ساخته نشود، ارسال مسدود است. ambiguous/failure به retry خودکار منجر نمی‌شود.
- سقف ریسک پیش‌فرض ۰٫۵٪ از Equity است و برآورد ریسک stop، ذخیره slippage، commission و swap را در بر می‌گیرد. سه ذخیره هزینه commission، swap و gap به‌صورت پیش‌فرض `-1` هستند؛ تا زمانی که اپراتور آن‌ها را با مقادیر معتبر حساب Demo پیکربندی نکند، EA ارسال را مسدود می‌کند. این ریسک همچنان تخمینی است؛ gap واقعی می‌تواند از reserve واردشده بیشتر شود و سقف ریسک تضمین‌شده نیست.
- هیچ Live mode، شبکه خارجی، OrderClose یا fallback به سرور دیگر وجود ندارد.

## محدودیت‌ها و Gateهای باز

این EA فعلاً از inputهای دستی استفاده می‌کند و هنوز به API سازمان یا feed سیگنال متصل نیست. این محدودیت عمدی است تا هیچ candidate پژوهشی بدون دروازه علمی و اجرایی به فرمان بروکر تبدیل نشود.

CI فقط تست ایستای متن MQL4 را اجرا می‌کند. کامپایل واقعی، Strategy Tester، بررسی رفتار سرور و آزمون read-only حساب Alpari Demo نیازمند MT4/MetaEditor روی Windows و حساب Demo واقعی است. تا آن زمان EA نباید روی ترمینال نصب یا EnableDemoOrders فعال شود. اجرای سفارش Demo نیز به تأیید جداگانه پس از تکمیل Gateهای امنیت و ریسک نیاز دارد.

هیچ credential در کد یا Git ثبت نشده است.


Static CI checks now also require the explicit cost reserves, the 0.5% equity risk cap and the final pre-send freshness/contract/margin checks. This remains source-level verification only; it is not an MQL4 compile or a broker execution test.

The static source checks now assert the atomic temporary claim (`GlobalVariableTemp` + `GlobalVariableSetOnCondition`) and the durable pre-send idempotency marker. Terminal persistence/restart behavior still requires MT4 terminal testing.
