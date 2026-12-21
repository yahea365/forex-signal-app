# شبیه‌ساز چرخه عمر سفارش Alpari MT4 Demo — ۰۰۲

- شناسه: IMI-DEMO-LIFECYCLE-SIM-001
- وضعیت: پیاده‌سازی آفلاین در شاخه پژوهشی؛ **بدون اتصال بروکر**
- دامنه: فقط قرارداد intent از نوع Alpari/MT4/Demo و رخدادهای شبیه‌سازی‌شده

## آنچه اکنون در کد وجود دارد

ماژول `app/research/demo_order_lifecycle.py` یک state machine قطعی و in-memory برای تمرین چرخه سفارش فراهم می‌کند. فقط intent با همه مشخصات زیر پذیرفته می‌شود: قرارداد نسخه ۱، broker=ALPARI، platform=MT4، account_mode=DEMO، execution_status=PREPARED_NOT_SENT، transport_status=NOT_CONNECTED، live_routing=FORBIDDEN، بدون broker_order_id و دارای fingerprint/digest/idempotency معتبر.

رخدادهای قابل شبیه‌سازی:
- ACCEPT و REJECT
- PARTIAL_FILL و FILL
- CANCEL و EXPIRE
- قطع ارتباط، برگشت اتصال و reconciliation صریح وضعیت UNKNOWN

## کنترل‌های پیاده‌سازی

- کلید idempotency برای intent و event؛ replay یکسان بی‌اثر و replay متعارض رد می‌شود.
- fill تجمعی از حجم درخواستی فراتر نمی‌رود.
- FILL باید دقیقاً باقیمانده را تکمیل کند؛ PARTIAL_FILL باید باقیمانده مثبت باقی بگذارد.
- قطع ارتباط وضعیت سفارش‌های غیرنهایی را UNKNOWN می‌کند؛ پس از reconnect، هیچ retry یا fill حدسی مجاز نیست و reconciliation لازم است.
- سفارش‌های نهایی از دریافت رخداد تازه محافظت می‌شوند.
- رخدادها با SHA-256 به هم زنجیر شده و منبع آن‌ها صریحاً SIMULATED_BROKER_FIXTURE است.
- خروجی همواره simulation_only=true، broker_connection=NONE و live_routing=FORBIDDEN را ثبت می‌کند.

## محدودیت‌ها

این ماژول broker adapter، MT4 EA، persistence دائمی، شبکه، امضای بروکر یا سفارش واقعی نیست. شبیه‌سازی موفق، مدرک fill یا اتصال Alpari محسوب نمی‌شود. آزمون MQL4/MetaEditor و آزمون واقعی حساب Demo هنوز به محیط MT4/Windows و حساب Demo نیاز دارند. هرگونه فعال‌سازی ارسال سفارش Demo نیازمند gateها و تأیید جداگانه است؛ مسیر Live در این پروژه وجود ندارد.

## آزمون‌ها

`tests/test_demo_order_lifecycle.py` مسیرهای Demo-only، idempotency، partial/full fill، reject، cancel، expiry، overfill، duplicate event، disconnect، unknown state، reconnect، reconciliation و hash chain را پوشش می‌دهد.
