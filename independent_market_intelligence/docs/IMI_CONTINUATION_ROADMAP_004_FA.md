# نقشهٔ راه و جمع‌بندی وضعیت پروژه
## Independent Market Intelligence — Autonomous Quantitative Research Lab
تاریخ ثبت: ۲۰ دسامبر ۲۰۲۶

## ۱. هویت و مرزهای غیرقابل‌تغییر پروژه

- نام رسمی: **Independent Market Intelligence — Autonomous Quantitative Research Lab**
- عنوان فارسی: **پژوهش مستقل هوش پیش‌بینی بازار**
- مخزن فعلی: `yahea365/forex-signal-app`
- شاخهٔ توسعه: `independent-market-intelligence/bootstrap`
- PR: شمارهٔ ۱۵، باز و Draft
- این پروژه باید از ELIA QUANT، ELIA98 و YK65 مستقل بماند.
- هیچ تغییری در هستهٔ ELIA QUANT، ELIA98 یا YK65 مجاز نیست.
- هیچ Merge، انتشار، Deploy، اتصال بروکر، سفارش یا معاملهٔ واقعی انجام نشده است.
- تا ایجاد مخزن مستقل و بازبینی امنیتی/علمی، کد هنوز از نظر فیزیکی در مخزن مشترک قرار دارد؛ جداسازی مخزن تکمیل نشده است.
- موفقیت CI فقط کیفیت مهندسی و آزمون نرم‌افزار را نشان می‌دهد، نه اعتبار علمی یا سودآوری.

## ۲. معماری و رفتار سازمانی ثبت‌شده

چهار خانوادهٔ پژوهشی مستقل:
1. `SCALP`
2. `SWING`
3. `MULTI_DAY`
4. `FUTURE_TURNING_POINT`

اصول اجرایی:
- هر خانواده هویت، مدیر، افق، گزارش و دفتر شواهد مستقل دارد.
- مدیران خانواده حق صدور سفارش یا تغییر وضعیت عملیاتی ندارند.
- اختلاف نظرها، ردها، abstentionها و شکست‌ها باید حفظ شوند.
- `WAIT` در مسیرهای مربوط به ثبت نتیجه به `ABSTAIN` تبدیل و به‌عنوان خودداری از تصمیم ثبت می‌شود؛ نباید به BUY/SELL تبدیل شود.
- پنج دروازهٔ علمی تا ارائهٔ شواهد معتبر `NOT_EVALUATED` می‌مانند.
- داده یا هزینهٔ نامعتبر/ناقص نباید با دادهٔ ساختگی جایگزین شود.
- نبود شواهد به معنی شکست قطعی روش نیست؛ به معنی «قابل ارزیابی نیست» است.
- گزارش فرایندی، صحت داده، و عملکرد بازار سه موضوع مجزا هستند.

## ۳. آنچه تا این مرحله پیاده‌سازی شده است

### ۳.۱ زیرساخت و دفتر شواهد
- رجیستری‌های immutable مبتنی بر SQLite برای snapshotها، آزمایش‌ها، preregistration، parameter grid، شواهد OOS در سطح candidate، ارزیابی علمی، multiplicity، شواهد متخصصان و رسیدهای تأیید ریاضی.
- دفترهای append-only با کنترل تمامیت و زنجیرهٔ SHA-256.
- بررسی تمامیت پیش از خواندن/استفاده از شواهد حساس؛ در صورت دستکاری، مسیرهای وابسته fail-closed می‌شوند.
- idempotency برای جلوگیری از ثبت چندبارهٔ یک candidate با هویت یکسان.
- ثبت منشأ داده، مرجع مجوز و شناسهٔ dataset؛ متن مرجع واردشده توسط اپراتور به‌تنهایی احراز اصالت فروشنده نیست.

### ۳.۲ ارزیابی علمی و زمانی
- ارزیابی walk-forward زمان‌مند با جداسازی train/label/purge/OOS و هزینه‌های spread، commission، slippage و swap.
- تشخیص خوشه‌های تاریخ، وابستگی نمونه‌ها، autocorrelation/effective sample size و HAC/Newey-West.
- circular moving-block bootstrap برای تحلیل وابستگی زمانی.
- اصلاح multiple-testing برای خانوادهٔ فرضیه‌های ثبت‌شده و جلوگیری از پذیرش p-valueهای دلخواه caller.
- verifier ریاضی محدود به هویت canonical جمع‌پذیری log-return؛ روش‌های پشتیبانی‌نشده تأیید ریاضی نمی‌شوند.
- روش نظری یا روش فاقد شواهد مستقل، به‌عنوان پیاده‌سازی معتبر یا اثبات‌شده معرفی نمی‌شود.

### ۳.۳ داده و کشف فرصت
- adapterهای provider با allowlist دقیق HTTPS و fail-closed؛ خطای provider به دادهٔ مصنوعی یا fallback ساختگی منجر نمی‌شود.
- Opportunity Discovery از snapshot ذخیره‌شده استفاده می‌کند.
- discovery می‌تواند candidateهای چهار خانواده را برای ارزیابی آینده ثبت کند.
- ثبت خودکار فقط در صورت کامل بودن مدل هزینه و provenance لازم انجام می‌شود.
- candidateهای تکراری با کلید idempotent دوباره ساخته نمی‌شوند.

### ۳.۴ گزارش مدیران و تخصص ابزار
- گزارش ResearchDirector و چهار Family Manager در Outcome Ledger قابل ثبت است.
- هویت report، hash گزارش و snapshot به candidate مرتبط می‌شود.
- ابزارها و پروفایل‌های تخصصی با دامنهٔ دقیق instrument/family/context و شواهد مستقل مدیریت می‌شوند؛ شواهد یک زمینه به زمینهٔ دیگر قرض داده نمی‌شود.
- شواهد متخصصان بیرونی دارای قرارداد ورودی/خروجی و دفتر append-only است؛ مدل خارجی واقعی هنوز متصل نشده و confidence عددی تا وجود calibration مستقل غیرفعال است.

### ۳.۵ خودارزیابی outcome
- ماژول `app/research/outcome_ledger.py` برای ثبت candidate و outcome.
- ماژول `app/research/outcome_evaluator.py` و مسیر `GET /api/research/outcomes/performance`.
- تفکیک نتایج بر اساس خانواده، engine، scanner، نماد، timeframe، افق، regime و session (در مواردی که داده واقعاً موجود باشد).
- حذف provenance نامعتبر از محاسبات عملکردی و گزارش جداگانهٔ pending، abstain، invalid و unverified.
- محاسبهٔ نرخ بازده خالص مثبت، directional accuracy به‌صورت جداگانه، میانگین/میانه، profit factor و بازه‌های عدم‌قطعیت Wilson.
- حداقل تعداد outcome و خوشه‌های روز مستقل برای وضعیت گروه.
- حتی با نمونهٔ کافی خروجی فقط توصیفی و نیازمند بررسی مستقل است؛ evaluator اختیار تأیید علمی یا ارتقای خودکار ندارد.

### ۳.۶ قرارداد point-in-time
- ماژول `app/research/temporal_contract.py`.
- هر feature نیازمند نام، source ID، SHA-256، event time، available-at و revision-available-at است.
- feature مشاهده‌شده‌ای که پس از decision time در دسترس قرار گرفته یا بعداً بازنگری شده باشد رد می‌شود.
- رویداد آینده فقط با نوع `KNOWN_FUTURE_EVENT` و اگر پیش از تصمیم شناخته‌شده بوده باشد پذیرفته می‌شود.
- snapshot OHLC حداقل manifest را تولید می‌کند و epoch timestamp به UTC تبدیل می‌شود.
- قرارداد به ثبت دستی candidate، Opportunity Discovery و گزارش مدیران متصل شده است.
- این کنترل، تضمین‌کنندهٔ صحت آرشیو revision فروشنده یا کامل بودن همهٔ featureهای بیرونی نیست؛ آن بخش به اتصال واقعی داده و ممیزی منبع نیاز دارد.

### ۳.۷ بسته‌بندی و CI
آخرین CI کامل و سبز مشاهده‌شده:
- Workflow run: `50630484651`
- شمارهٔ اجرا: **1874**
- نتیجه: **532 passed، صفر failed، یک warning**
- jobهای `test` و `source-package` هر دو موفق.
- compileall، اعتبارسنجی JavaScript و ساخت/بارگذاری بستهٔ منبع موفق.
- CI قبلی شمارهٔ 1871 دو تست discovery/ResearchDirector را به‌علت timestamp ناقص در fixture شکست داد؛ fixture اصلاح و CI شمارهٔ 1874 سبز شد. شکست قبلی در تاریخچه حفظ شده است.

## ۴. چه چیزی هنوز انجام نشده است

### ۴.۱ تکمیل ارزیابی واقعی outcome
- تکمیل قرارداد outcome برای stop/target path، intrabar ordering، gap، spread متغیر، fill، slippage واقعی، swap و محدودیت نقدشوندگی.
- تعریف واضح واحد بازده، افق، قیمت ورود/خروج، علامت جهت و قواعد tie/ambiguous bar.
- جداسازی بازده خام، بازده خالص پس از هزینه، directional accuracy و کیفیت پیش‌بینی عددی.
- اطمینان از اینکه outcome فقط با دادهٔ پس از زمان تصمیم ساخته شود و هیچ snapshot آینده‌ای پیشاپیش قابل تزریق نباشد.

### ۴.۲ point-in-time و رژیم بازار
- اتصال vendor واقعی و دارای مجوز، آرشیو نسخه‌ها و revisionها و اثبات available-at واقعی.
- ثبت زمان دریافت، زمان انتشار، زمان رخداد، زمان اصلاح، timezone و clock-skew.
- ساخت classifier رژیم/جلسه با دادهٔ قابل مشاهده در همان لحظه؛ `UNKNOWN` نباید برچسب واقعی بازار تلقی شود.
- ثبت ویژگی‌های DXY، نرخ‌ها، خبر و دادهٔ کلان با provenance و زمان دسترسی معتبر.
- آزمون end-to-end نشت آینده در کل pipeline، نه فقط validator منفرد.

### ۴.۳ طرح آزمون علمی
- تثبیت baselineهای ساده و معیارهای اصلی پیش از اجرای مقایسه.
- تعریف train، validation و untouched temporal holdout که پس از مشاهدهٔ نتیجه تغییر نکند.
- purged/embargoed walk-forward با کنترل هم‌پوشانی labelها و افق‌ها.
- ثبت preregistration برای فرضیه، پارامتر، metric، baseline، subgroup و قواعد توقف.
- کنترل multiple testing، selection bias، researcher degrees of freedom و اثر آزمون‌های تکراری.
- آزمون robustness در دوره‌ها، نمادها، sessionها و رژیم‌های مختلف.
- گزارش اندازهٔ نمونه، تعداد خوشه‌های مستقل، بازهٔ اطمینان و توان آزمون؛ عدم قطعیت نباید با یک امتیاز واحد پنهان شود.

### ۴.۴ calibration و drift
- تعریف قرارداد probability forecast و افق رخداد پیش از محاسبهٔ calibration.
- ساخت calibration registry مستقل با دادهٔ OOS کافی و نسخه‌بندی‌شده.
- محاسبهٔ Brier/log loss، reliability diagram و calibration slope/intercept در taskهای متناسب.
- ساخت drift monitor برای ورودی‌ها، توزیع پیش‌بینی، کیفیت داده، نرخ abstain و outcome.
- هشدار افت عملکرد با آستانه‌های ازپیش‌ثبت‌شده و جلوگیری از تغییر معیار پس از مشاهدهٔ افت.
- هیچ هشدار یا متریک به‌تنهایی اجازهٔ promotion نمی‌دهد.

### ۴.۵ نظارت، اختلاف و اصلاح روش
- نگهداری رأی و شواهد هر متخصص به‌صورت مستقل؛ عدم ادغام رأی‌ها در یک confidence ساختگی.
- ثبت dissent، رد، شکست، abstain و فرضیه‌های ناموفق.
- پیشنهاد اصلاح/روش جدید فقط به‌صورت research proposal با شناسه و preregistration جدید.
- روش جدید تا بررسی مستقل، آزمون OOS و عبور رسمی از پنج gate در وضعیت research-only باقی می‌ماند.
- ممنوعیت تغییر معیار، حذف شکست‌ها یا بازنویسی ledger برای بهتر جلوه دادن عملکرد.

### ۴.۶ امنیت و جداسازی زیرساخت
- ایجاد مخزن GitHub مستقل برای IMI و انتقال تاریخچه/فایل‌ها با بازبینی مجوزها و secrets.
- ممیزی دسترسی، branch protection، signed commits/release provenance و dependency pinning.
- پیاده‌سازی کنترل outbound egress و DNS/IP pinning؛ allowlist hostname در برنامه به‌تنهایی در برابر DNS rebinding کافی نیست.
- تنظیم credentialها و مجوزهای حداقلی برای providerها؛ کلید و secret هرگز وارد repo یا بستهٔ منبع نشود.
- اجرای security review و data-license review مستقل.
- فقط پس از تکمیل جداسازی و مجوز جداگانه، می‌توان دربارهٔ محیط اجرای shadow research تصمیم گرفت؛ این نقشه مجوز Deploy نیست.

## ۵. ترتیب اجرایی پیشنهادی — گام به گام

### مرحله A — تثبیت پایه و قراردادها
1. ثبت دقیق commit، CI، فایل‌های تغییرکرده و وضعیت PR.
2. بازبینی schemaهای candidate/outcome و سازگاری backward-compatible.
3. تکمیل تعریف outcome و قواعد ambiguous/intrabar.
4. نوشتن آزمون‌های منفی برای future leakage، duplicate، timestamp، timezone، revisions و provenance.
5. تثبیت baseline و metricها قبل از دیدن نتایج.

**شرط خروج:** قراردادهای داده و outcome قابل ممیزی و همهٔ آزمون‌های مهندسی سبز باشند.

### مرحله B — دادهٔ واقعی و برچسب‌گذاری point-in-time
1. انتخاب providerهای مجاز برای قیمت، خبر و macro.
2. احراز قرارداد و مجوز واقعی dataset؛ ثبت vendor، dataset ID، licence، checksum و زمان دریافت.
3. آرشیو revision و replay داده به همان شکلی که در زمان تصمیم قابل مشاهده بوده است.
4. افزودن regime/session و contextهای cross-asset بدون look-ahead.
5. اجرای تست end-to-end leakage و clock-skew.

**شرط خروج:** بازسازی دادهٔ قابل مشاهده در هر decision time به‌صورت مستقل قابل انجام باشد.

### مرحله C — ارزیابی تاریخی و خارج از نمونه
1. ثبت preregistration و baseline.
2. ساخت split زمانی ثابت و untouched holdout.
3. اجرای purged walk-forward و آزمون robustness.
4. محاسبهٔ معیارهای متناسب با task و هزینهٔ واقعی.
5. گزارش عدم‌قطعیت و کنترل multiple testing.
6. بررسی مستقل نتایج؛ عدم ارتقای خودکار.

**شرط خروج:** گزارش OOS مستقل و قابل تکرار وجود داشته باشد؛ صرفاً سبز بودن CI کافی نیست.

### مرحله D — calibration، drift و چرخهٔ یادگیری
1. تعریف probability contract و calibration dataset.
2. ثبت calibration report نسخه‌بندی‌شده.
3. پیاده‌سازی drift و degradation monitoring.
4. ثبت پیشنهاد اصلاح یا روش جدید با شناسهٔ جدید.
5. ارزیابی مجدد روش اصلاح‌شده در آزمون تازه و بدون دست‌کاری holdout قبلی.

**شرط خروج:** سیستم بتواند افت را گزارش کند بدون اینکه معیار یا تاریخچه را تغییر دهد.

### مرحله E — جداسازی و بازبینی مستقل
1. ساخت repository مستقل.
2. انتقال و تطبیق commitها و CI در مخزن جدید.
3. تکمیل security, licence, privacy و infrastructure review.
4. بررسی مستقل علمی توسط بازبینانی خارج از توسعهٔ روش.
5. ارائهٔ گزارش نهایی آمادگی پژوهشی و فهرست blockers.

**شرط خروج:** مجوز صریح و جداگانهٔ کاربر برای هرگونه انتشار یا اجرای جدید. این سند هیچ مجوزی صادر نمی‌کند.

## ۶. دروازه‌های علمی و سیاست وضعیت

پنج gate در همهٔ گزارش‌ها جداگانه باقی می‌مانند:
1. اعتبار ریاضی؛
2. اعتبار آماری؛
3. اطلاعاتی/OOS؛
4. اعتبار زمانی و نبود leakage؛
5. اعتبار اقتصادی پس از هزینه‌ها.

وضعیت فعلی این gateها در candidateهای تازه: `NOT_EVALUATED` مگر اینکه رسید معتبر و مستقل برای همان روش/نسخه/دامنه ثبت شده باشد. عبور یک روش، به روش یا خانوادهٔ دیگر تعمیم داده نمی‌شود.

وضعیت‌های مجاز باید معنای دقیق داشته باشند:
- `RESEARCH_ONLY`: فقط پژوهش.
- `ABSTAIN`: تصمیم صادر نمی‌شود.
- `PENDING`: outcome هنوز کامل نشده است.
- `INVALID`: داده/قرارداد نامعتبر است.
- `UNVERIFIED`: provenance قابل تأیید نیست.
- `DESCRIPTIVE_ONLY_REQUIRES_INDEPENDENT_REVIEW`: آمار توصیفی، نه تأیید علمی.
- `NOT_EVALUATED`: gate هنوز ارزیابی نشده است.

هیچ وضعیت یا معیار توصیفی، اجازهٔ سفارش یا معامله نیست.

## ۷. آخرین وضعیت کنترل نسخه

- Branch: `independent-market-intelligence/bootstrap`
- PR #15: باز و Draft؛ ادغام نشده.
- آخرین CI سبز تأییدشده در این جمع‌بندی: Run `50630484651` / #1874.
- نتیجهٔ CI: 532 passed، 0 failed، 1 warning.
- هیچ Deployment یا اتصال معاملاتی انجام نشده است.
- توجه: PR metadata در آخرین خواندن، head SHA برابر `4127faa63393f299273ee6e740b214636319e397` گزارش کرده بود، درحالی‌که workflow push روی commit `e3029e127aa2eb6249be1ed22c98cb759bab0e86` سبز شده است. پیش از هر اقدام روی PR باید head ref دوباره از GitHub خوانده و تطبیق داده شود؛ از این اختلاف نباید نتیجهٔ حدسی گرفت.

## ۸. دستور شروع جلسهٔ بعد

ابتدا branch و PR head را دوباره از GitHub بخوان؛ وضعیت CI را برای آخرین SHA قطعی کن؛ سپس فقط یک کار را آغاز کن: تکمیل قرارداد outcome برای intrabar/stop-target/fill و آزمون‌های آن. تا وقتی این قرارداد و دادهٔ point-in-time کامل نشده، سراغ ادعای accuracy، calibration، promotion یا اتصال عملیاتی نرو.

**قاعدهٔ پایانی:** هدف، سازمانی است که بتواند ضعف و شکست خودش را کشف کند؛ نه سازمانی که تعداد خروجی یا امتیاز ساختگی تولید کند. پیچیدگی روش‌ها به‌خودی‌خود ممنوع نیست، اما هر روش باید شواهد متناسب با ادعایش داشته باشد.


## ۹. پیشرفت مرحلهٔ اول — موتور مسیر Stop Loss / Take Profit

در ادامهٔ مرحلهٔ اول، بدون حذف یا بازنویسی resolver قبلی، ماژول مستقل `app/research/outcome_bracket.py` افزوده شد.

قرارداد `OHLC_BRACKET_CONSERVATIVE_V1`:
- ورود در Open نخستین کندل با timestamp بزرگ‌تر از decision_time.
- بررسی حد ضرر و حد سود از همان کندل ورود تا پایان افق ثبت‌شده.
- BUY و SELL با هندسهٔ معکوس و کنترل صریح جایگاه stop/target نسبت به entry.
- stop gap با قیمت Open کندل پر می‌شود تا زیان کمتر از واقع گزارش نشود.
- target gap حداکثر در سطح limit ثبت می‌شود و بهبود قیمت فرض نمی‌شود.
- اگر high/low یک کندل هر دو barrier را لمس کنند، نتیجه `AMBIGUOUS_INTRABAR_UNRESOLVED` است؛ ترتیب ساختگی stop-first یا target-first انتخاب نمی‌شود و نتیجه وارد محاسبهٔ عملکرد نمی‌شود.
- اگر barrier پیش از کامل شدن افق لمس شود، با وجود ناقص بودن ادامهٔ افق می‌توان نتیجه را resolve کرد؛ اگر barrier لمس نشده و افق کامل نشده باشد، نتیجه pending می‌ماند.
- هزینه‌های کامل spread، commission، slippage و swap از بازده ناخالص کسر می‌شوند.
- OHLC ناسازگار، قیمت غیرمثبت/غیرمتناهی، زمان نامعتبر، جهت نامعتبر و هندسهٔ نادرست bracket رد می‌شوند.

API:
- هنگام ثبت candidate، وجود هم‌زمان `stop_loss_price` و `take_profit_price` قرارداد را به `OHLC_BRACKET_CONSERVATIVE_V1` تغییر می‌دهد.
- ارسال تنها یکی از این دو سطح رد می‌شود.
- مسیر جدید `POST /api/research/outcomes/candidates/{candidate_id}/resolve-bracket` فقط candidate از پیش ثبت‌شده با همین protocol را می‌پذیرد.
- outcome snapshot باید پس از ثبت candidate ingest شده باشد؛ قیمت‌ها از payload ارسالی کاربر دریافت نمی‌شوند، بلکه از SnapshotRegistry خوانده می‌شوند.
- نتیجهٔ مبهم با وضعیت `AMBIGUOUS_INTRABAR_UNRESOLVED` در دفتر append-only ذخیره می‌شود؛ evaluator شمارش آن را جداگانه گزارش می‌کند و آن را وارد بازده، hit-rate یا directional accuracy نمی‌کند.

### محدودیت علمی و اجرایی
این نسخه fill واقعی، bid/ask جداگانه، spread متغیر، partial fill، latency، liquidity، requote، broker execution، swap زمان‌مند، commission tier و ترتیب دقیق tick-level داخل کندل را مدل نمی‌کند. بنابراین نتیجه صرفاً برآورد محافظه‌کارانهٔ مبتنی بر OHLC است و به‌هیچ‌وجه ادعای عملکرد واقعی یا سودآوری نیست. برای ادعای معتبرتر باید tick/quote history و قرارداد fill مستقل تأمین شود.

تست‌های جدید برای target، stop، gap، short-side، برخورد هم‌زمان، هندسهٔ bracket و OHLC ناسازگار اضافه شدند. آزمون API نیز قرارداد ثبت bracket و رد تعریف ناقص آن را بررسی می‌کند.


### ۱۰. ثبت پایدار نتیجه‌های مبهم
نتیجهٔ برخورد هم‌زمان Stop/Target اکنون در دفتر با رویداد outcome ذخیره می‌شود، اما وضعیت آن `AMBIGUOUS_INTRABAR_UNRESOLVED` است. در گزارش عملکرد، `ambiguous_count` جداگانه در سطح کل و گروه نمایش داده می‌شود و هیچ metric بازدهی برای آن محاسبه نمی‌شود. آزمون evaluator تضمین می‌کند این مورد در شمار نتایج واجد شرایط وارد نشود.

### ۱۱. سابقهٔ CI و اصلاح آزمون‌ها
- اجرای CI شمارهٔ ۱۸۹۲ با ۶ شکست و ۵۳۸ آزمون موفق پایان یافت؛ خطاها شامل fixtureهای نامنطبق با decision time، gap testهایی که entry را بیرون bracket قرار می‌دادند و انتظار hash ثابت به‌جای checksum محاسبه‌شدهٔ Snapshot Registry بود.
- اجرای بعدی شمارهٔ ۱۸۹۸ برای commit `b1f85afb822ff56702b31f4985f4330fb91a2435`، شامل اصلاح fixtureها، با **۵۴۶ آزمون موفق و یک warning** در job تست پایان یافت.
- پس از آن، ذخیرهٔ outcome مبهم و گزارش مجزای آن اضافه شد. CI شمارهٔ ۱۹۰۱ برای commit `88e6f0be6fbbafd184537d1eaa5c08495e7dfdf1` هنگام ثبت این سند در حال اجرا است؛ نتیجهٔ نهایی آن هنوز تأیید نشده است.


### ۱۲. جداسازی سخت‌گیرانهٔ پروتکل‌های ارزیابی
در API ثبت candidate، protocol پیش از مشاهدهٔ outcome تثبیت می‌شود. candidate دارای `OHLC_BRACKET_CONSERVATIVE_V1` دیگر از endpoint افق ثابت قابل resolve نیست و پاسخ `409` می‌گیرد؛ فقط endpoint اختصاصی `resolve-bracket` آن را می‌پذیرد. این مانع مخلوط‌شدن دو تعریف outcome در یک candidate می‌شود.

برای endpoint عمومی bracket یک آزمون یکپارچه اضافه شد که ثبت candidate، ذخیرهٔ snapshot بعدی، برخورد به هدف، کسر هزینه‌ها، ثبت در ledger و idempotency درخواست تکراری را بررسی می‌کند.

### ۱۳. نتیجهٔ CI پس از جداسازی پروتکل
برای commit `fbc16e31b6291f8f9a2866a7715db35342b84135`، اجرای CI شمارهٔ ۱۹۰۵ با موفقیت کامل پایان یافت:
- تست‌ها: **۵۴۹ passed، یک warning**.
- ساخت بستهٔ منبع: موفق.
- کامپایل Python و اعتبارسنجی JavaScript: موفق.
- هشدارهای ثبت‌شده شامل یک هشدار pytest و deprecationهای Node.js در actionهای CI هستند؛ شکست تست گزارش نشد.

این تأیید فقط صحت آزمون‌های نرم‌افزاری فعلی را نشان می‌دهد، نه اعتبار آماری/اقتصادی یا سودآوری.


## ۸. وضعیت اجرایی به‌روز — ۲۰ دسامبر ۲۰۲۶

### ۸.۱ آخرین نقطهٔ مهندسی تأییدشده
- آخرین commit با CI کامل سبز در زمان این الحاقیه: `68332e8e685502aac0fb4bde27f8d46d2a93000d`.
- Push workflow شمارهٔ ۱۹۴۵ / run ID `50637395653`: هر دو job `test` و `source-package` موفق.
- نتیجهٔ آزمون: **۵۷۷ passed، یک warning**؛ compileall و اعتبارسنجی syntax جاوااسکریپت نیز موفق.
- آرشیو منبع و گزارش JUnit به‌عنوان artifact ثبت شده‌اند.
- گزارش توقف و دفتر موانع با این وضعیت CI همگام‌سازی شده‌اند؛ B-09 بسته و B-01 تا B-08 باز هستند.

### ۸.۲ دامنهٔ تکمیل‌شده و دامنهٔ باقی‌مانده
- چرخهٔ مهندسی فعلی در branch مستقل IMI شامل APIهای پژوهشی، snapshot/provenance، رجیستری‌های شواهد، خودارزیابی، اختراع فرضیه، ارزیابی walk-forward، کنترل multiple-testing، scheduler و dashboard است؛ سطح واقعی هر قابلیت باید طبق README و تست‌ها تفسیر شود.
- نقش‌های rule-based یا قراردادهای اتصال provider به معنی عامل‌های هوش مصنوعی مستقلِ متصل و فعال نیستند. هیچ provider بیرونی در وضعیت فعلی allowlist/credential تأییدشده ندارد.
- نتیجهٔ CI، عملکرد بازار، کیفیت پیش‌بینی یا عبور از پنج gate علمی را اثبات نمی‌کند.
- repository مستقل، دادهٔ واقعی دارای مجوز، outcome/cost واقعی، preregistration و holdout تأییدشده، بازبینی مستقل علمی، معماری علمی نهایی Risk/Exit، کنترل egress در سطح زیرساخت و تصویب استقرار همچنان باقی‌اند.

### ۸.۳ وضعیت مجاز فعلی
**SHADOW_RESEARCH_ONLY — NOT_READY_FOR_LIVE_FEED / DEMO_ORDER / DEPLOYMENT.**
PR #15 باید Open و Draft باقی بماند. هیچ merge، deployment، اتصال بروکر، order routing، معامله یا تغییری در ELIA QUANT، ELIA98 یا YK65 مجاز/انجام‌شده نیست.


## ۸. به‌روزرسانی اجرایی و راستی‌آزمایی — ۲۰ دسامبر ۲۰۲۶

### آنچه در این چرخه واقعاً تأیید شد
- Commit گزارش توقف: `e36af29cdcc9634e3ae8bd365c51195f4b617712` در شاخهٔ `independent-market-intelligence/bootstrap`.
- GitHub Actions Push workflow شمارهٔ ۱۹۵۲ / run ID `50638584740` برای همین commit با نتیجهٔ نهایی `success` تأیید شد.
- هر دو job `test` و `source-package` موفق شدند؛ compileall، بررسی syntax جاوااسکریپت، اجرای pytest و بسته‌بندی منبع بدون شکست گزارش شدند.
- تعداد دقیق تست‌ها در دادهٔ job قابل مشاهده نبود؛ از درج عدد تأییدنشده خودداری می‌شود.
- CI سبز صرفاً مانع مهندسی CI را برای این commit می‌بندد؛ هیچ نتیجه‌ای دربارهٔ عملکرد بازار یا اعتبار علمی ایجاد نمی‌کند.

### وضعیت گیت‌ها و موانع
- **مهندسی/CI:** سبز برای commit فوق.
- **داده و مجوز:** مسدود تا معرفی vendor/dataset و مدرک مجوز قابل بررسی.
- **Outcome و هزینهٔ اجرا:** مسدود تا دادهٔ واقعی و قابل ممیزی فراهم شود.
- **Preregistration/holdout:** مسدود تا تصمیم پیشینی مالک و قفل مستقل ثبت شود.
- **پنج gate علمی:** ارزیابی مستقل نشده‌اند؛ وضعیت NOT_EVALUATED باقی می‌ماند.
- **Risk/Exit:** استقلال علمی و اعتبارسنجی چهار خانواده تصویب نشده است.
- **Providerهای تخصصی:** انتخاب، مجوز و credential امن موجود نیست.
- **مخزن مستقل:** ایجاد/انتقال نیازمند نام مخزن، مالکیت و مجوز صریح است.
- **عملیات/استقرار:** محیط، بودجه، امنیت و مجوز مجزا فراهم نشده؛ هیچ Deploy مجاز یا انجام‌شده نیست.

### سیاست ادامه
هر کار مهندسی برگشت‌پذیر و مستقل که با دادهٔ موجود قابل آزمون باشد می‌تواند در همین شاخه ادامه یابد. هر مرحله‌ای که به مدرک بیرونی، تصمیم علمی مالک، هزینه، انتقال مالکیت، secret، استقرار یا اثر مالی نیاز دارد باید متوقف و در دفتر موانع ثبت شود. پروژه همچنان Research-only است و از ELIA QUANT، ELIA98 و YK65 جدا نگه داشته می‌شود.
