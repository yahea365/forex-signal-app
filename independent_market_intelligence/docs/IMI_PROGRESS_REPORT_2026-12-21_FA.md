# گزارش پیشرفت سازمان و برنامه ادامه
## Independent Market Intelligence — Autonomous Quantitative Research Lab

**شناسه:** IMI-PROGRESS-2026-12-21-001  
**تاریخ ثبت:** ۲۱ دسامبر ۲۰۲۶  
**مخزن فعلی:** `yahea365/forex-signal-app` (میزبانی موقت و مشترک)  
**شاخه:** `independent-market-intelligence/bootstrap`  
**PR:** [#15 — Draft، باز و ادغام‌نشده](https://github.com/yahea365/forex-signal-app/pull/15)  
**وضعیت عملیاتی:** `SHADOW_RESEARCH_ONLY`  
**وضعیت علمی:** `NOT_YET_VALIDATED_ON_LICENSED_LIVE_MARKET_DATA`

> این گزارش وضعیت مهندسی را از اعتبار علمی و آمادگی معامله جدا می‌کند. وجود کد یا موفقیت تست، اثبات پیش‌بینی، سودآوری یا آمادگی تولید نیست.

## ۱. خلاصه مدیریتی

تا پایان ۲۰ دسامبر، یک پایه نرم‌افزاری نسبتاً گسترده برای سازمان پژوهشی مستقل ساخته شده است: چهار خانواده پژوهشی، نقش‌های مدیریتی و تخصصی، رجیستری‌های شواهد و آزمایش، ارزیابی زمان‌مند خارج از نمونه، کنترل هزینه‌ها، کشف فرصت و داشبورد/API پژوهشی. PR شماره ۱۵ همچنان Draft است و پروژه هنوز از نظر فیزیکی در مخزن مشترک قرار دارد.

**نکته کلیدی:** سازمان نرم‌افزاری و چرخه Shadow Research وجود دارد؛ اما feed واقعی مجاز، ارزیابی علمی مستقل روی داده واقعی، متخصصان بیرونی متصل، مخزن مستقل و زیرساخت VPS هنوز تکمیل نشده‌اند. اتصال بروکر و سفارش‌گذاری خاموش است.

## ۲. آنچه تا اینجا پیاده‌سازی شده است

### ۲.۱ سازمان و حاکمیت
- چهار خانواده مستقل: `SCALP`، `SWING`، `MULTI_DAY` و `FUTURE_TURNING_POINT`.
- مدیران خانواده و نقش‌های مرکزی برای تصمیم، داده، خبر، اقتصاد کلان، بین‌بازار، آمار/کالیبراسیون، ریسک، ممیزی، QA، ابداع، شواهد و MLOps.
- roster متخصصان، سیاست خروج پژوهشی و دفتر شواهد جداگانه برای هر خانواده.
- گزارش‌های append-only با کنترل تمامیت SHA-256.
- بررسی خانواده‌به‌خانواده؛ بدون رأی اکثریت، وتوی کور یا قرض‌گرفتن شواهد بین خانواده‌ها.
- API وضعیت سازمان و self-audit برای نمایش موانع، سلامت خانواده‌ها، شواهد و وضعیت readiness.

### ۲.۲ پژوهش، آمار و اعتبارسنجی
- رجیستری‌های SQLite برای snapshot، آزمایش، preregistration، parameter grid، شواهد OOS در سطح candidate، ارزیابی علمی، multiplicity، شواهد متخصص و رسیدهای تأیید ریاضی.
- walk-forward زمان‌مند با جداسازی train/label/purge/OOS.
- لحاظ‌کردن spread، commission، slippage و swap در ارزیابی.
- ابزارهای dependence، autocorrelation/effective sample size، HAC/Newey-West و circular moving-block bootstrap.
- کنترل multiple-testing بر پایه خانواده فرضیه‌های ثبت‌شده، نه p-value دلخواه درخواست‌دهنده.
- قرارداد point-in-time برای event time، available-at و revision-available-at.
- verifier ریاضی محدود؛ در وضعیت ثبت‌شده فقط هویت canonical جمع‌پذیری log-return پشتیبانی می‌شود. روش‌های دیگر تا پیاده‌سازی و تأیید مستقل مسدودند.

### ۲.۳ کشف فرصت و یادگیری
- ماژول `opportunity_intelligence.py` و تست‌های API مربوطه در شاخه وجود دارند.
- discovery از snapshot اعتبارسنجی‌شده استفاده می‌کند و برای چهار خانواده candidate پژوهشی می‌سازد.
- امتیاز فعلی `HEURISTIC_PRIORITY_NOT_PROBABILITY` است؛ احتمال موفقیت یا win rate نیست.
- حداقل ۱۲۰ قیمت پایانی مثبت برای discovery لازم است.
- مسیرهای اختراع فرضیه با DSL محدود و ارزیابی تجربی وجود دارند؛ تولید کد اجرایی آزاد ممنوع است.
- outcome ledger، paper simulator و ابزارهای ارزیابی/ممیزی وجود دارند؛ این‌ها به‌تنهایی به معنی معامله زنده یا عملکرد اثبات‌شده نیستند.

### ۲.۴ CI و تست
- PR #15 در توضیحات خود نتایج موفق CI را برای commitهای پیشین ثبت کرده است؛ از جمله ۷۵۰ تست موفق و موفقیت jobهای test و source-package در یک اجرای ثبت‌شده.
- این نتیجه را نباید به‌صورت خودکار به HEAD فعلی تعمیم داد. قبل از ادعای سبز بودن نسخه جاری، باید workflow دقیقاً روی HEAD جاری دوباره بررسی شود.
- CI فقط رفتار نرم‌افزار، compile و بسته‌بندی را می‌سنجد؛ مجوز داده، اعتبار پیش‌بینی، سودآوری یا آمادگی معامله را اثبات نمی‌کند.

## ۳. اهداف سازمانی که باید حفظ شوند

| خانواده | هدف ظرفیت روزانه | قاعده |
|---|---:|---|
| SCALP | ۲۰ تا ۲۵ | فقط فرصت معتبر؛ بدون پرکردن سهمیه با candidate ضعیف |
| SWING | ۳ تا ۵ | فقط فرصت معتبر افق میان‌مدت |
| MULTI_DAY | ۱ تا ۲ | فقط فرصت معتبر چندروزه |
| FUTURE_TURNING_POINT | بدون سهمیه ثابت | خرید نزدیک کف یا فروش نزدیک سقف، فقط با تأیید معتبر |

هدف کیفیت بالاتر از ۷۰٪ یک هدف پژوهشی/عملکردی برای ارزیابی آینده‌نگر است، نه تضمین و نه مجوز کاهش آستانه علمی. Win rate به‌تنهایی کافی نیست؛ امید ریاضی خالص، drawdown، کفایت نمونه، استقلال خوشه‌های زمانی و پایداری نیز باید بررسی شوند.

## ۴. موانع و کارهای باز

1. **جداسازی مخزن:** کد هنوز در مخزن مشترک `yahea365/forex-signal-app` است. ایجاد repository مستقل و انتقال کنترل‌شده هنوز انجام نشده است.
2. **داده بازار:** vendor مشخص، قرارداد dataset، credentials و مجوز رسمی برای live/history/replay/storage هنوز ثبت و تأیید نشده‌اند.
3. **خبر و macro:** منبع مجاز و coverage واقعی متصل نشده است.
4. **هزینه‌های واقعی:** spread، commission، slippage و swap باید برای نماد/حساب/زمان از منبع معتبر ثبت شوند؛ مقدار فرضی کافی نیست.
5. **متخصصان بیرونی:** قرارداد و دفتر شواهد موجود است، اما مدل/Provider بیرونی واقعی متصل و کالیبره نشده است.
6. **شبکه و امنیت:** DNS/IP pinning، egress firewall، مدیریت secrets، backup و monitoring زیرساختی نیازمند تکمیل‌اند.
7. **اعتبارسنجی علمی:** holdout قفل‌شده، preregistration، داده دارای مجوز، replay و بررسی مستقل پنج gate لازم است.
8. **معامله:** broker adapter، MT4/Alpari، حساب demo و order routing هنوز پیاده‌سازی و مجاز نشده‌اند؛ معاملات واقعی خاموش می‌مانند.
9. **VPS:** خرید انجام نشده؛ گزینه و قیمت باید پیش از پرداخت مجدداً تأیید شوند.

## ۵. برنامه کاری فردا — ۲۱ دسامبر ۲۰۲۶

### اولویت صفر: تثبیت وضعیت و جلوگیری از ادعای نادرست
- وضعیت PR #15، branch HEAD و workflowهای GitHub Actions را دوباره بخوان.
- CI را روی HEAD جاری اجرا/بررسی کن؛ نتیجه، SHA و تعداد تست‌ها را در checkpoint ثبت کن.
- Draft بودن PR و ممنوعیت merge/deploy را حفظ کن.

### اولویت ۱: ممیزی end-to-end سازمان
- `GET /api/research/organization/status`، manifest، family managerها و self-audit را با داده خالی و داده معتبر آزمایش کن.
- مطمئن شو هیچ feed غیرفعال یا family ناقصی READY گزارش نمی‌شود.
- وضعیت هر خانواده، specialist، scanner، gate، outcome ledger و blocker را در یک گزارش startup/readiness خلاصه کن.

### اولویت ۲: ممیزی discovery و outcome
- زنجیره snapshot → opportunity discovery → candidate registry → outcome ledger را بررسی کن.
- برای candidateها شناسه تکرارناپذیر، provenance، timestamp آگاه از timezone و مدل هزینه را کنترل کن.
- صریحاً تأیید کن که heuristic score به‌عنوان probability نمایش داده نمی‌شود.
- رفتار WAIT/NO_DATA و رد داده stale/ناقص را تست کن؛ هیچ داده مصنوعی نساز.

### اولویت ۳: بستن نقص‌های ثبت و شواهد
- audit دفترهای append-only، hash، idempotency و رد دستکاری را اجرا کن.
- مطمئن شو evidence یک خانواده وارد خانواده دیگر نمی‌شود.
- روش‌های فاقد رسید ریاضی/ارزیابی مستقل در وضعیت blocked/research باقی بمانند.

### اولویت ۴: آماده‌سازی ورودی‌های بیرونی
- یک ماتریس مقایسه vendorهای داده و خبر بساز؛ فقط اسناد رسمی، مجوز، هزینه و پوشش را ثبت کن.
- هیچ vendor یا licence reference را حدس نزن و هیچ credential را در Git ذخیره نکن.
- نیازهای DNS egress، firewall، secret manager، backup و monitoring را مستند کن.

### اولویت ۵: برنامه جداسازی و استقرار
- طرح ایجاد مخزن مستقل IMI، انتقال تاریخچه/کد، تنظیم CI و دسترسی‌ها را آماده کن؛ تا مجوز جداگانه صادر نشده، انتقال یا deploy انجام نده.
- VPS فقط پس از تأیید قیمت ریالی، سیستم‌عامل، پرداخت و شرایط سرویس سفارش داده شود.

## ۶. ترتیب فازهای بعدی

- **فاز A — Engineering integrity:** CI روی HEAD، تست end-to-end، self-audit، provenance و امنیت.
- **فاز B — Repository isolation:** مخزن مستقل، کنترل دسترسی، CI و secrets مستقل.
- **فاز C — Licensed data:** vendor قیمت و NEWS/MACRO با قرارداد و مجوز تأییدشده.
- **فاز D — Shadow research:** جمع‌آوری read-only، replay، walk-forward و ثبت candidate/outcome.
- **فاز E — Scientific approval:** پنج gate، holdout مستقل و بازبینی مستقل.
- **فاز F — Demo execution:** فقط پس از عبور از gateهای داده/امنیت/علم، اتصال آزمایشی MT4/Alpari با حساب demo، kill switch و محدودیت سفارش.
- **فاز G — Live authorization:** حساب واقعی فقط با مجوز صریح جداگانه، پس از reconciliation دمو، کنترل ریسک، rollback و تأیید انسانی.

## ۷. اصول غیرقابل‌تغییر

- استقلال IMI از ELIA QUANT، ELIA98 و YK65 حفظ شود.
- هیچ تغییر، اتصال، deploy یا هزینه در پروژه‌های دیگر انجام نشود.
- PR #15 تا تکمیل جداسازی، بازبینی امنیتی/علمی و مجوز جداگانه Draft بماند.
- هیچ داده، قیمت، خبر، نتیجه یا عملکردی ساخته نشود.
- هیچ روش یا موتور نظری به‌عنوان tested/proven/operational معرفی نشود.
- هیچ معامله زنده یا سفارش بروکر بدون مجوز صریح انجام نشود.

**جمع‌بندی:** `ORGANIZATION_CODE_PRESENT`، `SHADOW_RESEARCH_ONLY`، `MARKET_OPERATION_NOT_READY`.

## ۸. راستی‌آزمایی نهایی پیش از VPS — ۲۱ دسامبر ۲۰۲۶

- HEAD قبل از این گزارش: `4bdea53e7893b0b80c565b41681d038c53cfc934`.
- GitHub Actions run `50753664038` روی همان HEAD با هر دو job `test` و `source-package` موفق شد.
- نتیجه دقیق آزمون: `799 passed, 1 warning in 44.51s`. compileall و اعتبارسنجی syntax جاوااسکریپت داشبورد نیز موفق شدند.
- artifact بسته منبع و artifact تشخیصی با موفقیت بارگذاری شدند.
- PR #15 همچنان Open/Draft و ادغام‌نشده است. هیچ deployment یا اتصال بروکر انجام نشده است.
- ممیزی نهایی و چک‌لیست commissioning پس از خرید VPS در فایل `IMI_PRE_VPS_FINAL_AUDIT_AND_POST_PURCHASE_CHECKLIST_2026-12-21_FA.md` ثبت شد.
- VPS تنها مانع نیست: API key و provider هوش خارجی، مجوز و feed داده بازار/خبر، هزینه‌های واقعی، repository مستقل و بازبینی علمی مستقل نیز ورودی‌های بیرونی لازم‌اند.
- وضعیت سیگنال فعلی `RESEARCH_CANDIDATES_ONLY` است؛ سیگنال اجرایی و معامله همچنان غیرفعال‌اند.

**وضعیت نهایی:** `ENGINEERING_CI_GREEN`؛ `EXTERNAL_AND_SCIENTIFIC_INPUTS_PENDING`؛ `VPS_NOT_PURCHASED`.


## ۹. اصلاح ثبت تکراری APIها — ۲۱ دسامبر ۲۰۲۶

ممیزی routeها در `app/main.py` تعداد ۱۲۹ decorator با ۸۳ زوج یکتای method/path را نشان داد. ۴۶ decorator تکراری حذف و آزمون regression یکتایی routeها اضافه شد. اسکن منبع پس از اصلاح، ۸۳ decorator و صفر زوج تکراری نشان داد.

CI روی commit `f9f09ca9c584421f3d94c3f98a235cfa5deecdaf` سبز شد:
- `801 passed, 1 warning in 32.25s`
- compileall و JavaScript syntax validation موفق
- source-package موفق
- artifact تشخیصی و بسته منبع تولید شدند.

مستند ممیزی routeها در `IMI_PRE_VPS_FINAL_AUDIT_AND_POST_PURCHASE_CHECKLIST_2026-12-21_FA.md` به‌روزرسانی شد. این اصلاح به‌تنهایی به معنای تأیید امنیت کامل APIها یا آمادگی عملیاتی نیست.
