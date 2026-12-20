# دفتر اجرای جامع و کارهای باقی‌مانده — IMI-EXECUTION-006

- پروژه: Independent Market Intelligence — Autonomous Quantitative Research Lab
- شناسه سند: IMI-EXECUTION-006
- نسخه: 1.0
- تاریخ: 2026-12-20
- شاخه: `independent-market-intelligence/bootstrap`
- PR: `#15` — باید باز و Draft بماند
- آخرین commit کد ثبت‌شده هنگام تهیه این سند: `baf005d9735c5a11f375374ba702cd3cebfabf91`
- وضعیت کلی: `SHADOW_RESEARCH_ONLY`

> این دفتر برای جلوگیری از ادعای تکمیل کاذب تهیه شده است. «کد موجود»، «تست سبز»، «اعتبار داده»، «اعتبار علمی» و «آمادگی عملیاتی» پنج وضعیت متفاوت‌اند. هیچ‌کدام جای دیگری را اثبات نمی‌کند.

## ۱. مرزهای ثابت

1. پروژه از ELIA QUANT، ELIA98 و YK65 مستقل است؛ هیچ کد، داده، سرویس، تنظیم یا انتشار آن پروژه‌ها تغییر نمی‌کند.
2. همهٔ تغییرات فقط در شاخهٔ مستقل فوق انجام می‌شوند.
3. Merge، Release، Deployment، ایجاد اتصال بروکر، سفارش یا معامله انجام نمی‌شود.
4. چهار خانواده مستقل باقی می‌مانند: SCALP، SWING، MULTI_DAY و FUTURE_TURNING_POINT.
5. گزارش خانواده‌ها، اختلاف متخصصان، ردها، pending، abstention، ambiguous و شکست‌ها حذف نمی‌شوند.
6. هیچ gate علمی از روی موفقیت CI، گزارش سازمانی یا تعداد candidateها عبور داده نمی‌شود.
7. هر خروجی همچنان پژوهشی است؛ ارتقای خودکار، سیگنال اجرایی و معامله خاموش‌اند.

## ۲. کارهای تکمیل‌شده در این نوبت

### ۲.۱ ساخت Foldهای زمانی
- فایل: `app/research/walk_forward.py`
- API: `GET /api/research/outcomes/walk-forward`
- تقسیم‌بندی expanding و chronological بدون shuffle.
- الزام timestampهای timezone-aware.
- الزام point-in-time feature provenance برای هر candidate.
- اعتبارسنجی event_time، available_at و revision_available_at از طریق temporal contract.
- ممنوعیت ورود label حل‌نشده به train.
- purge برچسب‌هایی که در test_start یا بعد از آن پایان می‌یابند.
- embargo زمانی پیش از شروع test.
- حداقل اندازهٔ train بر مبنای timestampهای تصمیم یکتا، نه تعداد candidateها.
- گزارش train/test به تفکیک خانواده و ثبت unresolved/purged/embargoed.

### ۲.۲ ارزیابی توصیفی در هر Fold
- فایل: `app/research/evaluation.py`
- اضافه‌شدن `fold_oos_summaries` شامل تعداد معاملات، بازده خالص، میانگین، نرخ برد و شمارش مثبت/منفی/خنثی.
- جمع تعداد معاملات foldها باید با تعداد کل OOS معامله‌ها برابر باشد.
- خروجی fold صریحاً توصیفی است و replication مستقل یا تأیید علمی محسوب نمی‌شود.

### ۲.۳ جداسازی پروتکل Outcome
- فایل: `app/research/outcome_evaluator.py`
- گروه‌بندی عملکرد اکنون `evaluation_protocol` را نیز دربرمی‌گیرد؛ fixed-horizon و OHLC bracket در یک گروه تجمیع نمی‌شوند.
- اگر روش ثبت‌شدهٔ candidate با `resolution_method` نتیجه ناسازگار باشد، نتیجه از metricهای عملکردی کنار گذاشته و invalid شمرده می‌شود.

### ۲.۴ سخت‌گیری هزینه‌های معاملاتی
- فایل: `app/research/evaluation.py`
- total cost باید عدد finite، غیر boolean و در محدوده باشد.
- چهار جزء spread، commission، slippage و swap باید finite، غیر boolean، غیرمنفی و در محدودهٔ مجاز باشند.
- جمع اجزا باید با total cost اعلام‌شده برابر باشد؛ mismatch gate اقتصادی را می‌بندد.

### ۲.۵ ارزیاب Outcome مبتنی بر Foldهای زمانی
- فایل جدید: `app/research/outcome_walk_forward.py`
- API جدید: `GET /api/research/outcomes/walk-forward/performance`
- ارزیابی فقط candidateهای test هر Fold را در metric همان Fold وارد می‌کند.
- تفکیک خانواده، نماد، timeframe، horizon، engine، scanner، policy، پروتکل Outcome، regime و session حفظ می‌شود.
- pending، abstention، ambiguous، provenance نامعتبر و protocol mismatch جداگانه شمرده می‌شوند و بازده ساختگی دریافت نمی‌کنند.
- وضعیت خروجی descriptive-only است؛ هیچ مدل fit یا update نمی‌شود و هیچ promotion انجام نمی‌شود.

## ۳. شواهد CI

CIهای کامل و سبز مشاهده‌شده برای مراحل متوالی:
- Run 1916: موفق؛ ساخت بستهٔ منبع نیز موفق.
- Run 1917: موفق.
- Run 1919: موفق؛ اصلاح انتظار اشتباه fixture در Run 1918 پس از مشاهدهٔ شکست انجام شد.
- Run 1920: موفق.
- Run 1921: موفق، 559 passed، یک warning.
- Run 1922: موفق، 559 passed، یک warning.
- Run 1923: موفق، 559 passed، یک warning.
- Run 1924: موفق، 560 passed، یک warning.
- Run 1925: موفق، 560 passed، یک warning.
- Run 1926: موفق، 569 passed، یک warning.
- Run 1927: موفق، 569 passed، یک warning.
- Run 1929: موفق، 570 passed، یک warning.
- Run 1930: موفق، 572 passed، یک warning؛ job ساخت بستهٔ منبع نیز موفق.
- Run 1931: موفق، 572 passed، یک warning؛ ساخت بستهٔ منبع موفق.
- Run 1932: موفق، 576 passed، یک warning؛ ساخت بستهٔ منبع موفق.
- Run 1933: موفق، 576 passed، یک warning؛ ساخت بستهٔ منبع موفق.
- Run 1934: موفق، 577 passed، یک warning؛ ساخت بستهٔ منبع موفق.
- Run 1935: موفق، 577 passed، یک warning؛ ساخت بستهٔ منبع موفق.
- Run 1936: موفق، 577 passed، یک warning؛ ساخت بستهٔ منبع موفق.

شکست Run 1918 یک خطای assertion در fixture بود: تست انتظار شمارش اشتباه خانواده را داشت. انتظار تست اصلاح شد و Run 1919 سبز شد. شکست‌های تاریخی حذف نشده‌اند.

Runهای 1931 تا 1936 روی تغییرات افزایشی این نوبت سبز شدند. Run 1936 مربوط به commit این دفتر نیز با هر دو job `test` و `source-package` موفق پایان یافت. CI سبز صرفاً صحت آزمون‌های نرم‌افزاری است و اعتبار علمی/سودآوری را اثبات نمی‌کند.

## ۴. کارهای باقی‌مانده — اولویت‌بندی و معیار پذیرش

### P0 — تثبیت کد و CI
- [ ] بررسی نهایی CI برای آخرین HEAD، شامل test و source-package.
- [ ] بازبینی کامل diff، lint/static checks، dependency/security alerts.
- [ ] اجرای regression suite کامل روی یک commit نهایی واحد؛ از موازی‌سازی چند تغییر مستقل روی یک فایل پرهیز شود.
- [ ] اطمینان از اینکه تمام APIهای پژوهشی در حالت production بدون token fail-closed هستند.
- معیار خروج: آخرین commit، همهٔ jobهای لازم سبز و تغییرات دقیقاً بازبینی شده باشند.

### P1 — اعتبارسنجی end-to-end Outcome
- [ ] تست یکپارچهٔ مسیر ثبت candidate تا دریافت snapshot بعدی و resolve fixed-horizon.
- [ ] تست یکپارچهٔ bracket شامل stop، target، gap، timeout، ambiguous intrabar، spread و هزینه.
- [ ] بررسی اینکه outcome snapshot حتماً بعد از ثبت candidate دریافت شده و checksum/نماد/timeframe دقیقاً تطبیق داشته باشد.
- [ ] بررسی رفتار duplicate/idempotency و ثبت late outcome بدون بازنویسی.
- [ ] ثبت و ارزیابی explicit outcome protocol، price basis، entry/exit semantics و bar boundary.
- [ ] تعریف و آزمون رفتار هزینه‌های متغیر، partial fill، liquidity، gap و swap بر مبنای دادهٔ واقعی؛ هزینهٔ ثابت فعلی جایگزین واقعیت اجرای سفارش نیست.
- معیار خروج: هر outcome قابل بازتولید، protocol-consistent و قابل ممیزی باشد؛ ambiguous هرگز به برد/باخت دلخواه تبدیل نشود.

### P2 — دادهٔ واقعی و provenance
- [ ] انتخاب vendor واقعی برای OHLC/tick، news و macro؛ تأیید license/terms قبل از استفاده.
- [ ] دریافت و ثبت vendor، dataset ID، license reference، checksum، retrieval time، publication time، event time، revision time و timezone.
- [ ] آرشیو immutable نسخه‌ها و قابلیت replay همان داده‌ای که در زمان تصمیم واقعاً در دسترس بوده است.
- [ ] ثبت clock-skew، تأخیر feed، اصلاح داده و missing intervals.
- [ ] آزمون DNS rebinding/egress و محدودسازی مقصدهای خروجی؛ allowlist نام میزبان به‌تنهایی کافی نیست.
- [ ] حذف دادهٔ synthetic/test/demo از هر ادعای performance واقعی.
- معیار خروج: dataset قابل استفاده در metric باید مجوز معتبر و replay point-in-time داشته باشد.

### P3 — طراحی آزمایش و OOS
- [ ] preregistration برای فرضیه، خانواده، ابزار، نماد، افق، baseline، معیار، parameter grid، stop rule و subgroup.
- [ ] تعریف یک untouched confirmatory holdout که پس از مشاهدهٔ نتایج تغییر نکند.
- [ ] اجرای nested walk-forward برای انتخاب پارامتر فقط در train/validation داخلی و نگه‌داشتن outer test دست‌نخورده.
- [ ] بررسی purge و embargo بر حسب label horizon، نماد و وابستگی cross-asset؛ timestamp مشترک به معنی استقلال نمونه‌ها نیست.
- [ ] کنترل researcher degrees of freedom، repeated peeking، selection bias، survivorship bias و multiple testing در سطح کل آزمایش‌ها.
- [ ] baselineهای ساده و ثابت پیش از دیدن نتایج.
- [ ] گزارش fold، خانواده، نماد، timeframe، session، regime و پروتکل به‌صورت جداگانه؛ عدم تجمیع ناموجه.
- معیار خروج: نتیجهٔ OOS با آزمون confirmatory مستقل، baseline از پیش ثبت‌شده و اصلاح multiplicity گزارش شود.

### P4 — ارزیابی پیش‌بینی و Calibration
- [ ] قرارداد probability forecast با تعریف event، direction، horizon و resolution پیش از ثبت.
- [ ] calibration registry نسخه‌بندی‌شده با sample sufficiency و provenance.
- [ ] Brier score، log loss، reliability bins، calibration slope/intercept برای مسئله‌های احتمالاتی مناسب.
- [ ] تفکیک directional accuracy، hit rate، net expectancy و forecast error؛ هیچ‌کدام جای دیگری را نمی‌گیرد.
- [ ] confidence interval وابسته به ساختار زمانی/خوشه‌ای و گزارش effective sample size.
- معیار خروج: metricها برای task تعریف‌شده و دادهٔ OOS معتبر، با عدم‌قطعیت کافی و review مستقل باشند.

### P5 — Drift و بازبینی دوره‌ای
- [ ] monitor برای schema/data quality، latency، feature drift، prediction drift، calibration drift، abstention و realized outcomes.
- [ ] آستانه‌های هشدار preregister و versioned باشند.
- [ ] drift فقط هشدار/قرنطینه بسازد؛ تغییر خودکار پارامتر یا promotion ممنوع بماند.
- [ ] تست false positive/false negative و رفتار در نبود داده.
- معیار خروج: drift report قابل replay و بدون mutation خودکار.

### P6 — استقلال واقعی چهار خانواده و Risk/Exit
- [ ] بازبینی اینکه چهار Risk/Exit adapter هنوز از هندسهٔ محاسباتی مشترک استفاده می‌کنند؛ جداسازی policy، parameter، validation و دفتر شواهد هر خانواده تکمیل شود.
- [ ] اثبات اینکه هر family فقط ابزارهای مجاز خودش را dispatch می‌کند.
- [ ] تست عدم انتقال شواهد، پارامتر، calibration یا veto بین خانواده‌ها.
- [ ] آزمون جداگانهٔ risk geometry، stop/target، gap و هزینه برای هر افق.
- معیار خروج: استقلال شواهد و policyها با تست منفی قابل اثبات باشد؛ اشتراک helper محاسباتی به معنی اشتراک تصمیم/policy نیست.

### P7 — متخصصان، ابزارها و دادهٔ زمینه
- [ ] اتصال provider واقعی متخصصان فقط با مجوز و credential امن؛ roster یا provider ID فعلی اتصال زنده را ثابت نمی‌کند.
- [ ] اعتبارسنجی contract، timeout، provenance، نسخه، پاسخ دیررس و خطای provider.
- [ ] calibration مستقل برای هر ابزار/متخصص/زمینه؛ تا قبل از آن confidence عددی null.
- [ ] اتصال news/macro/rates/DXY با available-at و revision history واقعی.
- [ ] حفظ dissent و عدم استفاده از majority vote به‌عنوان truth.
- معیار خروج: هر خروجی متخصص/ابزار به شواهد قابل راستی‌آزمایی و عملکرد OOS خودش متصل باشد.

### P8 — ممیزی، امنیت و عملیات
- [ ] branch protection، least privilege، secret scanning، dependency pinning و audit access.
- [ ] backup/restore و آزمون disaster recovery برای SQLite registries/ledgerها.
- [ ] concurrency/transaction tests، idempotency و crash recovery.
- [ ] rate limit، request size، authentication, authorization، audit log و redaction.
- [ ] تست tamper، replay، append-only و corruption recovery.
- [ ] kill switch و قرنطینهٔ provider/data failure.
- معیار خروج: security review مستقل و recovery test مستند باشد.

### P9 — جداسازی مخزن و استقرار
- [ ] ایجاد مخزن GitHub مستقل برای IMI و انتقال تاریخچه/فایل‌ها با بررسی مجوزها؛ مخزن فعلی هنوز shared repository است.
- [ ] بررسی PR و مقصد branch، انتقال secrets به secret store و کنترل مجوزها.
- [ ] استقرار Shadow فقط پس از تکمیل جداسازی، مجوز صریح جداگانه و security review.
- [ ] هرگز deployment، broker integration، order routing یا live trading را از این سند مجاز تلقی نکن.
- معیار خروج: repo مستقل، دسترسی‌ها و secrets ممیزی شده، و مجوز جداگانهٔ کاربر برای هر عملیات استقرار.

### P10 — مستندات و رابط پژوهشی
- [ ] وضعیت هر روش/ابزار در registry به‌صورت RESEARCH_ONLY / IMPLEMENTED_UNVALIDATED / OOS_PENDING / SCIENTIFICALLY_REVIEWED / APPROVED_FOR_SHADOW / REJECTED ثبت شود.
- [ ] UI فقط شواهد، uncertainty، sample sufficiency، abstain، provenance، اختلاف و دلیل رد را نمایش دهد.
- [ ] نمایش جداگانهٔ «تست نرم‌افزاری سبز» و «اعتبار علمی تأییدنشده».
- [ ] هر متریک بدون dataset provenance و sample sufficiency به‌عنوان غیرقابل‌قضاوت برچسب بخورد.
- معیار خروج: UI هیچ عدد پژوهشی را به‌عنوان سیگنال/تضمین سود نمایش ندهد.

## ۵. ترتیب اجرای بعدی

1. تکمیل و بررسی CIهای 1931 به بعد روی آخرین HEAD.
2. بازبینی route جدید `/walk-forward/performance` و آزمون API آن.
3. رفع تمام failureهای CI، بدون حذف تست یا تضعیف assertion.
4. ثبت نتیجهٔ CI نهایی در این دفتر.
5. سپس ادامهٔ P1: آزمون end-to-end outcome و قراردادهای bracket/fixed.
6. بعد P2 و P3؛ اجرای ارزیابی روی دادهٔ واقعی تا زمانی که provenance و license کامل نشده‌اند ممنوع.
7. P4 تا P10 طبق وابستگی‌های بالا و با تأیید انسانی در نقاط علمی/امنیتی.

## ۶. وضعیت پذیرش علمی

پنج دروازهٔ علمی همچنان باید جداگانه بررسی شوند:
- ریاضی: صحت تعریف و استنتاج؛
- آماری: توان، عدم‌قطعیت، multiplicity و وابستگی؛
- اطلاعاتی/OOS: دادهٔ واقعاً خارج از نمونه و بدون انتخاب پسینی؛
- زمانی: point-in-time، عدم نشت و revision control؛
- اقتصادی: همهٔ هزینه‌ها و محدودیت‌های اجرای واقع‌گرایانه.

تا تکمیل شواهد و بررسی مستقل، هیچ روش به `OPERATIONAL` ارتقا نمی‌یابد. حتی `APPROVED_FOR_SHADOW` نیز نیازمند تصمیم انسانی و کنترل‌های جداگانه است.

## پیوست وضعیت نهایی و موانع بیرونی

CI run 1937 روی commit `66cf881a7eceafd98caa4235ed70d8b82722f216` با jobهای `test` و `source-package` موفق شد. PR #15 همچنان open و Draft و بدون merge است. موانع غیرقابل‌حل بدون ورودی مالک/داده/مجوز در سند جداگانه ثبت شده‌اند: [IMI-BLOCKERS-007](IMI_BLOCKERS_AND_REQUIRED_INPUTS_007_FA.md). این موارد شامل انتخاب vendor و license، دادهٔ واقعی outcome/cost، preregistration و holdout، بازبینی مستقل علمی، استقلال policyهای Risk/Exit، providerهای معتبر، مخزن مستقل و مجوز Shadow deployment هستند.

## ۷. نتیجهٔ صادقانه

در این نوبت چند شکاف مهندسی مهم در ارزیابی زمانی، هزینه‌ها و جداسازی outcome protocolها بسته شد و مسیر مستقل ارزیابی candidateهای ledger در Foldهای زمانی اضافه شد. این به معنی تکمیل کل آزمایشگاه یا اعتبار علمی روش‌ها نیست.

PR باید Draft بماند. Merge، deployment، broker integration و معامله همچنان خارج از دامنه و ممنوع‌اند.
