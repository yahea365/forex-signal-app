# ممیزی سخت‌سازی زنجیرهٔ علمی نهایی و رجیستری‌های مرجع — ۰۱۹

**پروژه:** Independent Market Intelligence — Autonomous Quantitative Research Lab  
**مخزن:** `yahea365/forex-signal-app`  
**شاخه:** `independent-market-intelligence/bootstrap`  
**تاریخ ممیزی:** ۲۰۲۶-۱۲-۲۰  
**وضعیت:** پژوهشی، مستقل، fail-closed؛ بدون merge و deployment

## ۱. دامنهٔ این مرحله

این مرحله ادامهٔ ممیزی Final Scientific Chain است و به‌طور مشخص این نقاط را سخت‌سازی می‌کند:

- ماندگاری زنجیرهٔ شواهد ارزیابی و بازیابی نتیجهٔ ثبت‌شده؛
- ادامهٔ بررسی `app/main.py` و resolverهای زنجیره؛
- کفایت نمونه و بازتولید آمار OOS از شواهد immutable؛
- اتصال هر عضو خانوادهٔ multiplicity به ارزیابی علمی و شواهد پارامتری خودش؛
- تطبیق اختراع، preregistration، snapshot، sandbox run و program digest؛
- بررسی ساختار و read-path رجیستری‌ها؛
- کنترل chronology و جلوگیری از ارزیابی پس از مشاهدهٔ نتیجه به‌عنوان preregistered؛
- بررسی تکرارهای غیرعادی در helperها و routeهای برنامه.

این ممیزی به معنی تأیید علمی یک روش معاملاتی، اثبات سودآوری، تأیید کیفیت بالای ۷۰٪ یا آماده‌بودن سامانه برای تولید سیگنال نیست.

## ۲. اصلاح‌های مهم در زنجیرهٔ نهایی

### ۲.۱ بازسازی مستقل candidate artifact

- helper واحد `_rebuild_registered_candidate_artifact_sha256` در `app/main.py` اضافه/مرکزی شد تا artifact از رکوردهای واقعی رجیستری‌ها دوباره ساخته شود.
- digest بازسازی‌شده با `scientific_assessment.artifact_sha256` مقایسه می‌شود؛ صرف وجود ID یا boolean در درخواست API کافی نیست.
- برای هر عضو خانوادهٔ multiplicity نیز artifact جداگانه از candidate evidence، grid، snapshot و preregistration واقعی بازسازی می‌شود.
- خطای بازسازی به‌عنوان blocker حفظ می‌شود و به PASS یا موفقیت ظاهری تبدیل نمی‌شود.

### ۲.۲ بازبینی کفایت نمونه و آمار وابستگی

Final chain دیگر فقط به اعداد ذخیره‌شده در scientific assessment اعتماد نمی‌کند. از observationهای immutable در candidate evidence، موارد زیر دوباره محاسبه می‌شوند:

- تعداد observationها؛
- تعداد date clusterهای مستقل؛
- effective sample size با `dependence_diagnostics`؛
- میانگین net return.

مقادیر بازتولیدشده با جزئیات assessment و حداقل‌های preregistration تطبیق داده می‌شوند. کمبود نمونه، ناسازگاری cluster، effective sample size متفاوت یا mean متفاوت باعث BLOCKED شدن OOS-information gate می‌شود.

### ۲.۳ اعتبارسنجی کامل multiplicity family

- همهٔ hypothesisهای frozen family باید در ledger ارزیابی multiplicity حضور داشته باشند؛ خانواده پس از مشاهدهٔ نتایج کوچک یا بازتعریف نمی‌شود.
- برای هر hypothesis، scientific assessment، parameter grid، candidate evidence، digestها و artifact بازسازی‌شده resolve می‌شوند.
- raw p-value از scientific assessment معتبر عضو خانواده دریافت می‌شود.
- اصلاح Holm/Bonferroni/BH با تابع سروری `evaluate_preregistered_family` دوباره اجرا می‌شود و تمام خروجی‌های اصلاح‌شده با نتیجهٔ ثبت‌شده مقایسه می‌شوند.
- digest داخلی نتیجه و digest کل رکورد نیز جداگانه بررسی می‌شوند.
- اگر primary assessment پس از اعمال multiplicity دوباره ساخته شده باشد، لازم نیست ID آن با assessment اولیهٔ عضو خانواده یکسان باشد؛ اما باید artifact digest، preregistration، grid، candidate evidence و raw p-value دقیقاً با عضو اولیهٔ همان hypothesis برابر باشند و به همان multiplicity assessment ارجاع دهد. این تفکیک، ترتیب واقعی «ارزیابی خام ← اصلاح خانواده ← ارزیابی نهایی primary» را حفظ می‌کند.

### ۲.۵ پیوند verification بایت‌های سند به timestamp manifest

- helperهای `_with_provenance_content_status` و `_with_review_content_status` اکنون رکورد کامل Evidence Content Verification را نیز نگه می‌دارند، نه فقط status و ID.
- manifest برای SOURCE_LICENSE_DOCUMENT، REVIEWER_CREDENTIAL و REVIEW_EVIDENCE در صورت وجود verification record، ID، digest و created_at آن را ثبت می‌کند.
- temporal gate بررسی می‌کند verification سند منبع پس از signed attestation و پیش از sandbox execution باشد؛ verification credential/evidence بازبین نیز باید پس از signed review receipt ثبت شده باشد.
- نبود یا جابه‌جایی زمانی این verificationها به blocker تبدیل می‌شود. raw bytes در رجیستری نگهداری نمی‌شوند؛ فقط digest، اندازه و metadata ممیزی ثبت می‌شود.

### ۲.۴ پیوند اختراع و sandbox

اگر preregistration به invention assessment اشاره کند، final chain این موارد را تطبیق می‌دهد:

- assessment ID و invention ID؛
- evidence digest و وضعیت integrity؛
- sandbox run ID؛
- snapshot ID و checksum؛
- program SHA-256 بین invention assessment و sandbox run.

ناسازگاری در این زنجیره به global blocker تبدیل می‌شود. declaration مربوط به invention-to-method هنوز به‌تنهایی اثبات هم‌ارزی الگوریتمی نیست و تا بررسی مستقل در وضعیت pending باقی می‌ماند.

## ۳. chronology و ترتیب ثبت شواهد

Temporal gate علاوه بر ترتیب foldها، timestampهای timezone-aware رجیستری‌ها را نیز بررسی می‌کند:

1. multiplicity family باید پیش از scientific preregistration ثبت شده باشد؛
2. preregistration باید پیش از snapshot، parameter grid، candidate evidence و sandbox execution باشد؛
3. attestation منبع باید پس از snapshot و پیش از sandbox run باشد؛
4. grid باید پیش از candidate evidence ثبت شده باشد؛
5. candidate evidence باید پیش از scientific assessment عضو خانواده باشد؛
6. assessmentهای خام اعضای خانواده باید پیش از multiplicity correction ثبت شده باشند؛
7. mathematical receipt باید پیش از assessment نهایی مربوط به artifact ثبت شده باشد؛
8. primary assessment متصل به multiplicity باید پس از ثبت correction خانواده ایجاد شده باشد؛
9. invention assessment و independent review باید پس از sandbox run مربوط ثبت شده باشند.

timestamp نامعتبر یا مفقود، ترتیب معکوس یا هم‌پوشانی foldها باعث BLOCKED شدن temporal gate می‌شود.

**Timestamp manifest و محدودیت آن:** قرارداد `imi-final-chain-timestamp-manifest-v1` اکنون نقش، record ID، زمان ثبت یا event time و content digest رکوردهای منبع را در یک manifest canonical گردآوری می‌کند. manifest شامل source provenance و رکوردهای جداگانهٔ verification برای فایل مجوز منبع، credential reviewer و review evidence نیز می‌شود. digest manifest داخل evaluation ثبت و با digest دفترکل final-chain قفل می‌شود. در GET، تمام مراجع دوباره resolve می‌شوند؛ اگر manifest فعلی با manifest ذخیره‌شده فرق کند، temporal gate در ارزیابی جاری BLOCKED و `timestamp_manifest_integrity=MISMATCH` برگردانده می‌شود. بنابراین تغییر پس از ثبت final-chain در timestamp یا content identity قابل تشخیص است.

با این حال، timestampهای اولیه هنوز timestampهای application/SQLite یا event time امضاشدهٔ صادرکننده هستند و به یک trusted timestamp authority خارجی متصل نشده‌اند. manifest تغییر بعد از ثبت را آشکار می‌کند، اما به‌تنهایی ثابت نمی‌کند timestamp اولیه پیش از اولین ثبت درست بوده است؛ مدیر دارای دسترسی مستقیم به پایگاه داده می‌تواند قبل از ایجاد final-chain یا با بازسازی کامل دفترکل محلی، تاریخچهٔ اولیه را جعل کند. برای اثبات مستقل زمان ثبت، event receiptهای امضاشده و anchor خارجی/زمان‌سنج مورد اعتماد همچنان لازم است. بنابراین chronology فعلی tamper-evident پس از ثبت final-chain است، نه گواهی زمان مستقل.

## ۴. سخت‌سازی رجیستری‌ها و read path

### رجیستری‌های سخت‌سازی‌شده در این مرحله

- **Scientific Preregistration Registry:** schema در زمان read دوباره validate می‌شود؛ digest همچنان تطبیق داده می‌شود.
- **Parameter Grid Registry:** schema و canonicalization در `get/list` دوباره validate می‌شوند.
- **Parameter Candidate Evidence Registry:** schema در `get/get_for_hypothesis/list_for_grid` دوباره validate می‌شود؛ علاوه بر digest، ستون‌های index شدهٔ `grid_id` و `hypothesis_id` با payload تطبیق داده می‌شوند.
- **Multiplicity Family Registry:** specification در read دوباره validate می‌شود.
- **Multiplicity Assessment Registry:** ورودی‌ها، نتیجه، پوشش تمام hypothesisها، p-valueها، digestها، تصمیم reject و اصلاح چندگانه در append/read بررسی و بازتولید می‌شوند.
- **Snapshot Registry:** payload در read مجدداً normalize/validate می‌شود؛ checksum، symbol، timeframe، source، source timestamp و candle count با metadata ردیف SQLite تطبیق داده می‌شوند.
- **Scientific Assessment Registry:** assessment ID و created_at داخل JSON با ستون‌های index شده تطبیق داده می‌شوند؛ artifact/preregistration digest و status نیز کنترل می‌شوند.
- **Final Chain Registry:** reference contract، مجموعهٔ کامل پنج gate به‌علاوهٔ independent review، statusها، global blockers، promotion و signal-emission policy بررسی می‌شوند. یک BLOCKED بی‌دلیل با همهٔ gateهای PASS و بدون global blocker پذیرفته نمی‌شود.

### ۴.۱ قرارداد ساختاری gateها و ممانعت از PASS ناقص

- هر gate در دفترکل باید دقیقاً سه جزء `status`، `reasons` و `evidence` داشته باشد.
- gate با وضعیت PASS نمی‌تواند reason مسدودکننده داشته باشد؛ gate غیر-PASS باید حداقل یک دلیل روشن داشته باشد.
- Final Chain Registry برای هر gate که PASS شده، وجود رکورد متناظر در timestamp manifest، شناسهٔ صحیح و SHA-256 معتبر را الزام می‌کند.
- برای statistical PASS، تمام hypothesisهای اعلام‌شده باید سه ارجاع عضو خانواده (assessment، evidence و grid) داشته باشند.
- برای OOS PASS، source provenance و رسید verification بایت‌های سند مجوز منبع الزامی است.
- برای independent-review PASS، هر دو رسید verification credential و review evidence الزامی‌اند.
- temporal PASS نیز به manifest کامل، timestampهای timezone-aware و رکوردهای عضو خانواده نیاز دارد.

### ۴.۲ وضعیت تشخیصی سازمان و شمارنده‌های bounded

endpoint `GET /api/research/organization/status` نیز بررسی شد:

- شمارنده‌های گزارش مدیر و exit plan برای هر خانواده به ۲۰۰۰ رکورد اخیر محدود و صریحاً با پسوند `last_2000` برچسب‌گذاری شده‌اند؛ `count_scope` و `status_count_limit_per_family` حد شمارش را اعلام می‌کنند.
- دادهٔ هر خانواده در یک خواندن bounded گرفته می‌شود و برای استخراج latest ID و count دوباره‌خوانی غیرضروری انجام نمی‌شود.
- خطاهای schema، type یا ledger در این endpoint به پاسخ fail-closed تبدیل می‌شوند.
- وضعیت تشخیصی فعلی همچنان `SHADOW_RESEARCH_ONLY` است؛ بدون approved live-data configuration، specialistهای بیرونی `NOT_CONNECTED` و exit policyها `UNVALIDATED_RESEARCH_POLICY` هستند. بنابراین endpoint وضعیت عملیاتی موفق یا استقلال کامل سازمان را ادعا نمی‌کند.
- شناسهٔ چهارمین خانواده در کد `FUTURE_TURNING_POINT` است؛ این شناسهٔ داخلی فعلی است و به‌تنهایی به معنی فعال یا علمی‌تأییدشدن خانواده نیست.

### نتیجهٔ بررسی تکرارها در برنامهٔ اصلی

- در `app/main.py`، ۹۱ تعریف تابع بررسی شد؛ نام تابع تکراری پیدا نشد.
- ۸۱ route registration بررسی شد؛ هیچ زوج تکراری از HTTP method + path پیدا نشد.
- مسیرهایی که با چند HTTP method تکرار می‌شوند، endpointهای جداگانهٔ متناسب با GET/POST هستند و duplicate registration محسوب نمی‌شوند.
- بازسازی و hash کردن candidate artifact که قبلاً در مسیر primary و family تکرار می‌شد، در helper واحد متمرکز شد.

## ۵. API و ماندگاری نتیجه

APIهای final chain:

- `POST /api/research/final-chain/evaluate`
- `GET /api/research/final-chain/evaluations/{evaluation_id}`

در صورت حذف بعضی IDهای اختیاری از درخواست، resolver آن‌ها را فقط از رکوردهای immutable مرتبط resolve می‌کند؛ از جمله parameter grid، candidate evidence، multiplicity family/assessment، mathematical receipt و provenance attestation. اگر کاربر ID متناقض ارائه کند، سیستم آن را silently جایگزین نمی‌کند؛ mismatch باید در ارزیابی ثبت شود یا به conflict تبدیل شود.

پس از resolve، همان referenceهای canonical همراه evaluation در دفترکل ذخیره می‌شوند. GET دوباره referenceها را resolve می‌کند و ارزیابی جاری را نیز برمی‌گرداند. خرابی schema یا integrity به پاسخ conflict تبدیل می‌شود، نه PASS.


### تکمیل قرارداد PASS و ماندگاری timestamp manifest

- `FinalChainEvaluationRegistry` اکنون برای هر gate فقط ساختار نسخه‌دار `{status,reasons,evidence}` را می‌پذیرد؛ PASS با reason مسدودکننده و وضعیت غیر-PASS بدون reason رد می‌شود.
- هر gate که PASS شود باید مرجع و digest مربوط خود را در `imi-final-chain-timestamp-manifest-v1` داشته باشد؛ برای statistical PASS، تمام hypothesisهای خانواده و assessment/evidence/grid هر عضو باید در manifest باشند.
- OOS PASS علاوه بر snapshot و sandbox run، به provenance attestation امضاشده و دقیقاً یک receipt تطبیق بایت سند مجوز منبع نیاز دارد.
- Temporal PASS به timestampهای timezone-aware همهٔ رکوردهای لازم، زمان امضاشدهٔ صادرکنندهٔ provenance و رسیدهای content-verification نیاز دارد. بررسی سند مجوز باید پس از attestation و پیش از sandbox باشد؛ بررسی credential و review evidence نیز باید پس از رسید signed review ثبت شود.
- GET پس از resolve مجدد تمام مراجع، manifest جاری را با manifest immutable ذخیره‌شده مقایسه می‌کند؛ تغییر timestamp یا digest از زمان ثبت، temporal gate را در ارزیابی جاری BLOCKED می‌کند.
- این manifest تغییر پس از ثبت final-chain را آشکار می‌کند؛ جایگزین trusted timestamp authority یا anchor خارجی برای اثبات زمان اولیه نیست.
- endpoint فقط‌خواندنی وضعیت سازمان `GET /api/research/organization/status` نیز اضافه شد؛ شمارها صریحاً محدود به ۲۰۰۰ رکورد اخیر هر خانواده‌اند و وضعیت آن diagnostic-only است.

## ۶. تست‌ها و CI

روی commit فعلی ممیزی:

`712fc735f9232cb24f33c8aea885946d6b92534d`

GitHub Actions workflow run `50663443831` / run number `2321`:

- **753 passed**
- **0 failed**
- 1 pytest warning
- source-package موفق و artifact بستهٔ منبع بارگذاری شد.

هشدار pytest مربوط به deprecation در اتصال `httpx` به `starlette.testclient` است؛ هشدارهای Node.js 20/deprecated URL APIs نیز در مرحلهٔ actionها گزارش شده‌اند. این هشدارها failure تست نیستند، اما باید در چرخهٔ نگهداری CI رفع شوند.

تست‌های جدید/تکمیلی شامل موارد زیر هستند:

- عدم crash در scientific assessment مفقود؛
- mismatch در artifact بازسازی‌شده؛
- بازتولید مستقل sample metrics؛
- عضو ناقص یا artifact نامعتبر در multiplicity family؛
- primary assessment مجدد پس از multiplicity و اتصال به عضو اولیهٔ همان hypothesis؛
- chronology نامعتبر preregistration؛
- tampering و append-only در final chain؛
- schema/index tampering در snapshot، parameter grid، candidate evidence و scientific assessment؛
- رد کردن multiplicity correction جعلی حتی اگر digest داخلی دوباره محاسبه شده باشد؛
- اعتبارسنجی reference contract و سازگاری overall decision.

## ۷. محدودیت‌های حل‌نشده و موانع PASS نهایی

1. **Independent reviewer:** امضای trust-anchor، نقش ادعاشده و receipt قابل بررسی‌اند؛ اما صلاحیت واقعی reviewer، credential صادرکننده، وابستگی سازمانی و نبود COI از منبع مستقل راستی‌آزمایی نشده‌اند. در نتیجه independent-review gate همچنان BLOCKED می‌ماند.
2. **Provenance bytes:** وضعیت hash-matched به معنی تطبیق بایت‌های دریافت‌شده با digest امضاشده است؛ به‌تنهایی اصالت provider، صحت ادعای license یا حق قانونی استفاده را ثابت نمی‌کند. `license_legal_status` نظر حقوقی نیست.
3. **Method equivalence:** invention-to-method binding یک declaration نسخه‌دار و قابل ممیزی است؛ تا زمانی که reviewer مستقل هم‌ارزی پیاده‌سازی و تعریف ریاضی را تأیید نکند، اثبات هم‌ارزی نیست.
4. **Mathematical verifier:** theorem allow-list فعلی محدود است؛ از جمله قرارداد log-return telescoping. این سامانه theorem prover عمومی نیست و روش‌های خارج از allow-list نباید VERIFIED معرفی شوند.
5. **Economic realism:** PASS اقتصادی فقط تطبیق net-return arithmetic با cost model منجمد شامل spread، commission، slippage و swap را پوشش می‌دهد. broker fills، financing واقعی، market impact، liquidity impact و هزینه‌های اجرای زنده هنوز مستقل تأیید نشده‌اند.
6. **Scientific evidence:** ۷۵۳ تست نرم‌افزاری، صحت قراردادها و fail-closed behavior را می‌سنجد؛ این تعداد تست به معنی اجرای OOS روی دادهٔ واقعی، اثبات روش یا سودآوری نیست.
7. **Timestamp authority:** chronology بر timestampهای application/SQLite تکیه دارد؛ trusted external timestamping و hash-chain anchoring هنوز لازم است.

تا رفع این موانع، حتی اگر پنج gate علمی در یک مورد خاص PASS شوند، overall نباید به PASS یا operational readiness ارتقا داده شود. `promotion=FORBIDDEN` و `signal_emission=DISABLED` برقرار می‌مانند.

## ۸. وضعیت حفاظت پروژه

- PR #15 همچنان **Open / Draft** است و merge نشده است.
- هیچ deployment یا production activation انجام نشده است.
- هیچ تغییری در ELIA QUANT، ELIA98، YK65 یا سرویس‌های عملیاتی انجام نشده است.
- این شاخه فقط متعلق به Independent Market Intelligence است.

**تصمیم ممیزی:** زنجیرهٔ نهایی، اتصال multiplicity، بازتولید آمار نمونه، chronology، read-path رجیستری‌ها و ماندگاری تصمیم سخت‌سازی و با CI سبز تأیید شدند. سازمان هنوز از نظر علمی/حقوقی/استقلال reviewer بدون نقص یا آمادهٔ عملیات اعلام نمی‌شود؛ blockerهای بخش ۷ باید پیش از هر ادعای نهایی PASS حل شوند.
