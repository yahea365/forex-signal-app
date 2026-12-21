# اسکن زمان‌بندی‌شده بازار — ۰۰۱

- شناسه: IMI-SCHEDULED-MARKET-SCAN-001
- وضعیت: پیاده‌سازی آفلاین؛ پیش‌فرض خاموش؛ بدون VPS قابل پیکربندی و آزمون است
- خانواده‌ها: چهار مسیر افق‌محور؛ خانواده AI پنجم جداست و provider خودش را لازم دارد.

## رفتار

در صورت فعال‌سازی صریح، اسکنر برای هر نماد چهار snapshot مجزا می‌گیرد:
- SCALP: M5
- SWING: H1
- MULTI_DAY: D1
- FUTURE_TURNING_POINT: M15

هر snapshot باید از adapter HTTPS دارای provider/dataset/license identity عبور کند، در SnapshotRegistry ذخیره و checksum آن دوباره خوانده شود، حداقل ۱۲۰ کندل معتبر داشته باشد و سپس به شش scanner تشخیصی و Opportunity Discovery برسد. فقط candidate تشخیصی متناظر با همان family ثبت می‌شود. ثبت candidate همچنان به پیکربندی کامل هزینه‌های spread/commission/slippage/swap نیاز دارد.

خرابی یک نماد/افق اسکن‌های دیگر را متوقف نمی‌کند. هیچ fallback مصنوعی، خبر یا macro استنباطی، probability ساختگی، سیگنال یا سفارش تولید نمی‌شود. گزارش latest و archive در مسیر data/audits ذخیره می‌شوند. وضعیت scan و وضعیت candidate capture جدا گزارش می‌شوند؛ بنابراین ممکن است snapshot و تحلیل موفق باشد اما به‌دلیل نبود هزینه‌های کامل، candidate در Outcome Ledger ثبت نشود.

## پیکربندی

- IMI_MARKET_SCAN_ENABLED=true برای افزودن job به scheduler
- IMI_MARKET_SCAN_SYMBOLS=EURUSD,GBPUSD؛ فقط جفت‌های شش‌حرفی یکتا
- IMI_MARKET_SCAN_INTERVAL_MINUTES=15؛ بازه مجاز ۱۱۵ تا ۱۴۴۰ دقیقه
- تنظیمات market-data provider و چهار هزینهٔ معامله نیز باید کامل باشند.

پیش‌فرض خاموش است. scheduler پیش از ثبت job، کامل بودن تنظیمات ProviderConfig، allowlist میزبان HTTPS و حضور دقیق provider_id در IMI_APPROVED_DATA_SOURCES را بررسی می‌کند؛ اگر نمادها یا provider ناقص باشند job ثبت نمی‌شود و فایل configuration error تولید می‌شود. در هر اجرا نیز timestamp باید timezone-aware، حداکثر ۶۰ ثانیه در آینده و تازه‌تر از سقف افق باشد: M5 یک ساعت، M15 دو ساعت، H1 دوازده ساعت و D1 چهار روز. داده stale/future بدون fallback رد می‌شود. بدون provider معتبر و مجاز، هیچ scan market request انجام نمی‌شود. scheduler داخل فرایند است؛ وقتی host متوقف یا sleep باشد اسکنی اجرا نمی‌شود. اولین poll بلافاصله پس از شروع scheduler اجرا می‌شود و سپس در فاصلهٔ تنظیم‌شده تکرار می‌شود. این قابلیت بدون VPS قابل اجرا روی میزبان موقت است، اما ۲۴/۷ تضمین ندارد.

## مرزهای عملیاتی

این کار فقط snapshot و candidate پژوهشی می‌سازد. signal_emission=DISABLED، broker_execution=DISABLED و trading=DISABLED باقی می‌مانند. اخبار، اقتصاد کلان و AI خارجی ورودی‌های جداگانه‌اند و با قیمت جایگزین نمی‌شوند.

The market scan scheduler job is registered only when the feature flag, explicit currency-pair universe, interval, and ProviderConfig are valid. Invalid market-scan configuration is isolated and does not stop nightly or weekly audit jobs.
