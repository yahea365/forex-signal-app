# ممیزی یکپارچگی دفتر اختراع و ارزیابی اختراع — گام ۱۷

- تاریخ: ۲۰۲۶-۱۲-۲۰
- پروژه: Independent Market Intelligence — Autonomous Quantitative Research Lab
- مخزن میزبانی موقت: `yahea365/forex-signal-app`
- شاخه: `independent-market-intelligence/bootstrap`
- PR #15: باز و Draft؛ ادغام‌نشده
- وضعیت اجرا: Shadow Research Only

## مسئلهٔ شناسایی‌شده

دو دفتر اصلی چرخهٔ مخترع، با وجود عنوان/هدف append-only، محافظت کامل و قابل راستی‌آزمایی نداشتند:

1. `InventionRegistry` مشخصات اختراع را با `INSERT OR IGNORE` ذخیره می‌کرد، اما UPDATE/DELETE در سطح SQLite مسدود نبود؛ هنگام خواندن نیز تطابق invention_id با محتوای canonical دوباره بررسی نمی‌شد. استفادهٔ مجدد از شناسه با محتوای متفاوت می‌توانست رکورد قدیمی را بی‌صدا بازگرداند.
2. `InventionEvaluationRegistry` برای ارزیابی‌ها trigger عدم‌تغییر/حذف نداشت، محتوای ارزیابی را هنگام خواندن با assessment_id تطبیق نمی‌داد و استفادهٔ مجدد از شناسه با evidence متفاوت را به‌صورت idempotent/conflict کنترل نمی‌کرد.

این نقص‌ها می‌توانستند تاریخچهٔ «چه چیزی اختراع شد و چرا ارزیابی شد» را در برابر تغییرات عادی پایگاه داده یا replay ناسازگار، ضعیف کنند.

## اصلاحات پیاده‌سازی‌شده

### ۱. دفتر اختراع

فایل: `app/research/invention_registry.py`

- افزودن SQLite triggers برای رد هر UPDATE و DELETE.
- canonical JSON با ترتیب کلید ثابت، UTF-8 و رد مقادیر NaN/Infinity.
- اعتبارسنجی قالب SHA-256 و محاسبهٔ مجدد invention_id از مشخصات canonical بدون فیلد شناسه.
- بررسی تطابق family و grammar_version ذخیره‌شده با محتوای مشخصات هنگام هر خواندن.
- رد شناسهٔ نامعتبر یا مشخصات دستکاری‌شده پیش از نوشتن.
- replay عین مشخصات idempotent باقی می‌ماند؛ محتوای نامنطبق با همان شناسه به‌عنوان خطا رد می‌شود.
- تشخیص دستکاری خارج از مسیر عادی برنامه از طریق بررسی مجدد digest در read path.

### ۲. دفتر ارزیابی اختراع

فایل: `app/research/invention_evaluation_registry.py`

- افزودن SQLite triggers برای جلوگیری از UPDATE و DELETE.
- اعتبارسنجی شناسهٔ اختراع و ارزیابی با قالب SHA-256.
- محاسبهٔ مجدد assessment_id از محتوای canonical ارزیابی و الزام تطابق invention_id داخل ارزیابی.
- ثبت evidence hash با canonical JSON و رد ورودی‌های غیر JSON یا non-finite.
- replay یک ارزیابی با evidence و محتواى یکسان idempotent است؛ استفادهٔ مجدد از assessment_id با evidence یا محتواى متفاوت با `InventionAssessmentConflict` رد می‌شود.
- خواندن ledger اکنون محتوای ارزیابی و metadata ایندکس‌شده را دوباره بررسی می‌کند و دستکاری را با خطای integrity گزارش می‌دهد.

### تکمیل بعدی: حفظ و بازپخش evidence

- ستون نسخه‌پذیر `evidence_json` به دفتر ارزیابی افزوده شد؛ برای پایگاه‌های قدیمی، migration ستون را اضافه می‌کند اما evidence تاریخیِ مفقود را جعل یا بازسازی نمی‌کند.
- evidence جدید به‌صورت canonical JSON کامل همراه با SHA-256 ذخیره می‌شود.
- read path هش evidence ذخیره‌شده را دوباره محاسبه و با digest ثبت‌شده مقایسه می‌کند؛ دستکاری مستقیم payload با خطای integrity رد می‌شود.
- رکوردهای قدیمی که payload آن‌ها موجود نیست با وضعیت `LEGACY_NOT_RETAINED` برمی‌گردند و صریحاً قابل بازپخش/تأیید مجدد محسوب نمی‌شوند.
- ثبت هم‌زمان با `BEGIN IMMEDIATE` سریال می‌شود تا رقابت در ثبت assessment یکسان، به دو درج ناسازگار منتهی نشود.

این قابلیت provenance بیرونی یا اصالت vendor را ثابت نمی‌کند؛ فقط payload ثبت‌شده را برای replay و کنترل یکپارچگی حفظ می‌کند.

## آزمون‌های افزوده‌شده

- idempotency ثبت اختراع.
- رد UPDATE و DELETE برای دفتر اختراع.
- رد مشخصات تغییرکرده با شناسهٔ قبلی.
- کشف tampering خارج از trigger با تغییر مستقیم JSON ذخیره‌شده.
- idempotency ثبت ارزیابی و تطبیق زمان ثبت replay.
- رد replay با evidence متفاوت و شناسهٔ ارزیابی یکسان.
- رد assessment_id جعلی.
- رد UPDATE و DELETE برای دفتر ارزیابی.
- کشف دستکاری خارج از trigger در محتوای ارزیابی.
- ذخیرهٔ payload کامل evidence و کنترل digest آن در read path.
- تشخیص tampering در evidence_json.
- migration رکوردهای legacy بدون جعل payload و برچسب‌گذاری `LEGACY_NOT_RETAINED`.

فایل‌های آزمون:
- `tests/test_invention.py`
- `tests/test_invention_evaluation_registry.py`

## Commitها و CI

- `1f023b8644e32f83f020c264b5eeb25a4970df45` — سخت‌سازی دفتر اختراع.
- `25d75f16ad98431d65badac7dc3f6470eefdb7b3` — آزمون‌های دفتر اختراع.
- `34c7536913f56edd9fdba0c222434e445af8d2bc` — سخت‌سازی دفتر ارزیابی اختراع.
- `2bd32cc497978ad991540f5c862fdd9fb3c2ed3b` — آزمون‌های دفتر ارزیابی.
- `56927b8d401a71b8f8bfea25f287915fd4137b9e` — نگهداری payload کامل evidence و بررسی مجدد digest.
- `59f3e9ce4dc88537e8312f2f5776bef92dc5bac6` — آزمون‌های replay، migration و tampering در evidence.

GitHub Actions:
- Workflow run: `50651376244` (run number 2069) برای مرحلهٔ قبلی: **667 passed, 0 failed, 1 warning**.
- Workflow run: `50651634073` (run number 2072) برای نسخهٔ دارای evidence payload: **669 passed, 0 failed, 1 warning** در 45.66 ثانیه.
- `compileall`: موفق.
- بررسی syntax جاوااسکریپت داشبورد: موفق.
- job `test`: موفق.
- job `source-package`: موفق.
- هشدار گزارش‌شده مربوط به deprecation در ابزارهای runner/Node است؛ شکست آزمون وجود نداشت.

این نتیجه، صحت نرم‌افزاری تغییرات همین commit را در CI تأیید می‌کند؛ اعتبار علمی روش‌ها، کیفیت پیش‌بینی، سودآوری یا مجوز عملیاتی را اثبات نمی‌کند.

## وضعیت و مرزهای ایمنی

- چرخهٔ اختراع همچنان فقط hypothesis generation و ارزیابی پژوهشی محدود است.
- مشخصات غیرقابل‌کامپایل همچنان specification-only هستند؛ هیچ کد اجرایی دلخواه تولید یا اجرا نشده است.
- هیچ روش یا اختراعی به موتورهای عملیاتی ارتقا نیافته است.
- صدور سیگنال، سفارش، اتصال بروکر و معامله غیرفعال باقی مانده‌اند.
- هیچ Merge، Deploy یا تغییر در ELIA QUANT، ELIA98، YK65 یا سرویس‌های آن‌ها انجام نشده است.
- PR #15 باز و Draft باقی می‌ماند.

## گام بعدی پیشنهادی و وابستگی‌ها

1. اتصال assessment به پنج رجیستری/دروازهٔ علمی معتبر، نه اعتماد به booleanهای caller-supplied.
2. ثبت رابطهٔ اختراع ← preregistration ← snapshot منجمد ← اجرای sandbox ← گزارش OOS ← multiplicity assessment ← بازبینی مستقل.
3. تعریف artifact referenceهای خارجی immutable، provenance و license attestation قابل بازبینی؛ digest به‌تنهایی اصالت منبع را اثبات نمی‌کند.
4. تکمیل ممیزی مسیر داده و source licensing؛ provider و credential واقعی هنوز پیش‌نیاز بیرونی‌اند.
5. اجرای مجدد CI پس از هر تغییر کد؛ هیچ ارتقا یا تغییر عملیاتی از این ممیزی نتیجه نمی‌شود.

**نتیجه:** دو دفتر اصلی چرخهٔ مخترع اکنون در برابر تغییرات عادی SQLite محافظت شده‌اند؛ شناسه‌ها و payloadهای نگهداری‌شده با digest بررسی می‌شوند و رکوردهای legacy فاقد payload به‌صراحت غیرقابل‌بازپخش علامت می‌خورند. بازپخش فنی evidenceهای جدید تقویت شده است، اما اصالت بیرونی داده، مجوز استفاده، استقلال reviewer و تأیید علمی مستقل همچنان اثبات نشده‌اند.
