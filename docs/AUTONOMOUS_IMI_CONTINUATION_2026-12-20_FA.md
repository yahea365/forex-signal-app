# AUTONOMOUS / Independent Market Intelligence — وضعیت کامل و برنامه ادامه
**شناسهٔ یادآوری:** `AUTONOMOUS_IMI_CONTINUATION_2026-12-20`  
**تاریخ ثبت:** 2026-12-19  
**عنوان رسمی:** Independent Market Intelligence — Autonomous Quantitative Research Lab  
**عنوان فارسی:** پژوهش مستقل هوش پیش‌بینی بازار

> این سند مرجع ادامهٔ فرداست. وضعیت‌ها از تاریخچهٔ GitHub و اقدامات ثبت‌شده استخراج شده‌اند. «وجود کد» به معنی اتصال واقعی، تست موفق، اعتبار علمی یا آمادگی تولید نیست.

## 1) مرزهای قطعی پروژه
- این پروژه باید مستقل از ELIA QUANT، ELIA98 و YK65 بماند.
- هیچ تغییری در کد، تنظیمات، داده‌ها، سرویس‌ها یا استقرار آن پروژه‌ها مجاز نیست.
- هیچ Merge به شاخهٔ اصلی و هیچ Deploy/اجرای معاملهٔ زنده بدون اجازهٔ صریح جداگانه انجام نشود.
- وضعیت فعلی فقط پژوهش/Shadow است؛ صدور سیگنال معاملاتی و ارتقای تولیدی غیرفعال بماند.
- هیچ روش یا فرضیه‌ای صرفاً به‌خاطر نوشته‌شدن/پیاده‌سازی اولیه، «اثبات‌شده»، «سودآور» یا «آمادهٔ معامله» نامیده نشود.
- دادهٔ مصنوعی یا قیمت ساختگی برای پرکردن خلأ داده استفاده نشود؛ کمبود داده باید به WAIT/NO_DATA منتهی شود.

## 2) محل فعلی GitHub
- مخزن موجود: `yahea365/forex-signal-app` (پروژه هنوز در مخزن مشترک فعلی است؛ مخزن مستقل AUTONOMOUS هنوز ایجاد نشده).
- شاخه: `independent-market-intelligence/bootstrap`
- PR: #15، مقصد `main`، باز و Draft، بدون Merge.
- آخرین HEAD تأییدشده هنگام نگارش: `297420d6a254ff16f111d22ccef1275ffabbe936`
- وضعیت PR هنگام ثبت: 301 commit، 93 فایل تغییرکرده.
- این شمارش شامل سابقهٔ تغییرات قبلی PR است؛ نباید به‌عنوان کار همین جلسه تعبیر شود.
- CI روی یک commit قبلی از تغییرات جدید در حال اجرا دیده شد، اما نتیجهٔ نهایی تأیید نشده است. برای HEAD نهایی سند، نتیجهٔ موفق CI در دست نیست.
- Railway/Render یا سرویس تولیدی تغییر نکرده و استقراری انجام نشده است.

## 3) کارهای موجود در پروژه پیش از این نوبت
طبق تاریخچهٔ پروژه و محتوای PR:
- چهار خانوادهٔ پژوهشی: SCALP، SWING، MULTI_DAY، FUTURE_TURNING_POINT.
- ثبت SQLite برای سیگنال‌ها، آزمایش‌ها، snapshotها و مطالعات preregister.
- ورودی دادهٔ بازار fail-closed؛ provider پیش‌فرض خاموش؛ نبود داده به WAIT/NO_DATA، بدون کندل مصنوعی.
- baselineهای پژوهشی و آزمایش walk-forward خارج از نمونه با هزینه‌های spread، commission، slippage و swap.
- محاسبات آماری با توجه به وابستگی زمانی، HAC/IPS/ESS، خوشه‌بندی زمانی و آزمون‌های مقاوم.
- preregistration برای توان آزمون و فرضیه‌ها، دفتر ارزیابی append-only، circular moving-block bootstrap و تعدیل Holm/Bonferroni.
- پنج دروازهٔ پذیرش علمی با fail-closed.
- مطالعات تشخیصی HMM، GARCH، Kalman، FFT/Haar/Hilbert، CART/MLP و BOCPD؛ خروجی‌ها پژوهشی‌اند.
- مقایسهٔ خانواده‌ها با دادهٔ OOS هم‌تراز و paired block bootstrap.
- DSL محدود برای پیشنهاد روش/فرضیه و دفتر ارزیابی پایدار؛ پیشنهادها Research-only.
- نقش‌های متخصص قطعی/قابل‌تکرار، مهندس تصمیم مرکزی در حالت Shadow، چرخهٔ تشخیص → ابداع فرضیه → ارزیابی.
- چرخهٔ بررسی شبانه و پیشنهاد پژوهشی، بدون تغییر خودکار استراتژی یا Deploy.
- موانع شناخته‌شده: provider واقعی/اعتبارنامه، لایسنس داده، اتصال متخصصان AI خارجی، اجرای cloud/supercomputer، ارزیابی مستقل و repo کاملاً جدا هنوز حل نشده‌اند.

## 4) کارهای واقعی ثبت‌شده در این ادامه
### readiness و حفاظت عملیاتی
- فایل جدید `independent_market_intelligence/app/core/readiness.py`
- گزارش readiness با وضعیت fail-closed: `NOT_READY_FOR_LIVE_OPERATION`
- mode برابر `SHADOW_RESEARCH_ONLY` و trading برابر `DISABLED`
- بررسی پیکربندی `IMI_ENV`، توکن API، فهرست منابع مجاز و هزینه‌های تراکنش.
- گزارش موانع باقی‌مانده: adapter دادهٔ زنده، provider اخبار، دادهٔ macro/cross-asset، متخصصان AI بیرونی، جداسازی repo و اعتبارسنجی مستقل/لایسنس.
- تست‌های `tests/test_readiness.py` و endpoint محافظت‌شدهٔ `GET /api/operations/readiness` در `app/main.py`.
- مستند readiness به README افزوده شده؛ این endpoint فقط گزارش وضعیت است و live را روشن نمی‌کند.

### دفتر ارزیابی علمی پایدار
- فایل جدید `app/research/scientific_assessment_registry.py`
- ذخیرهٔ ارزیابی‌ها به SQLite با شناسه و timestamp، fingerprint روش، fingerprint preregistration، وضعیت و JSON کامل.
- توابع append/list/get؛ رد ارزیابی فاقد fingerprint.
- تست جدید `tests/test_scientific_assessment_registry.py`.

### API ارزیابی علمی
- `POST /api/research/scientific-assessments`
- `GET /api/research/scientific-assessments`
- اتصال به `evaluate_scientific_evidence` و دفتر SQLite.
- منبع مجاز از تنظیمات سرور `IMI_APPROVED_DATA_SOURCES` خوانده می‌شود، نه از ادعای کاربر در payload.
- پاسخ به‌صراحت `RESEARCH_SCREEN_ONLY`، ارتقای تولید `FORBIDDEN`، صدور سیگنال `DISABLED` و اصالت artifact `NOT_INDEPENDENTLY_VERIFIED` را مشخص می‌کند.
- تست API در `tests/test_scientific_evaluator_api.py`.
- README دربارهٔ API، دفتر و مرزهای ایمنی به‌روزرسانی شد.

### Commitهای این بخش
- readiness module: `cdc99b232dc2e930092ab089aa2b753dd17cfe0f`
- readiness tests: `6f67aaecdabf168f0f8ea0e2b5b73fa2d88e426e`
- readiness API: `bf15bae245e36223a914d2f89b351fe5d6c92d57`
- API auth test fix: `41fde568ad9c34cb926d9ecada933fa197a8e9d6`
- readiness README: `55f217880560caae07c11b2e7d29b661af0c6936`
- assessment registry: `a9f8fb5fa2b2c00fd3b18cf1870ac6923029262e`
- registry tests: `c76e9e15b640e8880943945726c5ab5346c63331`
- scientific API: `148535b3cf04bce20344e3395b06de26e7372894`
- API test: `a82dc7835f77f043fb4b7e316c26700da0956a52`
- README science API: `297420d6a254ff16f111d22ccef1275ffabbe936`

## 5) وضعیت تأیید و کیفیت فعلی
- فایل‌ها و commitهای فوق از GitHub تأیید شده‌اند.
- تست‌ها به repo اضافه شده‌اند، اما اجرای کامل محلی در این محیط انجام نشده است.
- CI برای commit قبلی یک run در حال اجرا گزارش داد؛ نتیجهٔ آن را موفق فرض نکن.
- برای آخرین HEAD `297420d6...` نتیجهٔ CI موفق و نهایی هنوز ثبت/تأیید نشده.
- API پنج‌دروازه‌ای یک screen علمی است؛ ورودی‌ها، provenance، لایسنس و صحت داده‌ها هنوز ممیزی مستقل نشده‌اند.
- به‌خاطر نبود دادهٔ مجاز و validation مستقل، نتیجهٔ PASS احتمالی نباید به‌عنوان اثبات علمی/سودآوری یا مجوز معامله تعبیر شود.

## 6) کارهای باقی‌مانده — برنامهٔ دقیق و اولویت‌دار
### مرحله A — اعتبارسنجی همین تغییرات (اولین کار فردا)
1. آخرین HEAD شاخه و وضعیت PR #15 را دوباره از GitHub بخوان.
2. CI را تا پایان دنبال کن؛ در صورت شکست، log job را بخوان و علت را مشخص کن.
3. اجرای تست کامل پروژه را در محیط مناسب انجام بده؛ نتیجهٔ واقعی و شمارش pass/fail را در همین سند ثبت کن.
4. بررسی importها، routeها، auth، schema و سازگاری تست API با evaluator واقعی؛ در صورت نیاز اصلاح و commit جداگانه.
5. تست‌های منفی اضافه/تأیید کن: توکن نادرست → 401، payload نامعتبر → 422، منبع ناشناخته → fail-closed، دادهٔ ناقص → gate رد، نتیجهٔ ثبت‌شده قابل بازیابی، بدون live/signal side effect.
6. بررسی کن endpoint readiness و scientific assessment هیچ مسیر اجرای معامله یا promotion را فعال نکنند.

### مرحله B — قرارداد شواهد کامل و سخت‌گیرانه
7. یک schema نسخه‌دار برای artifact روش تعریف کن: کد/DSL، hash، نسخه، پارامترها، symbol/timeframe، زمان‌های داده، منبع، license reference، snapshot hash، universe، splitهای train/validation/OOS و معیارهای ازپیش‌ثبت‌شده.
8. schema preregistration را تعریف و immutable کن: فرضیه، outcome اصلی/فرعی، معیار حذف، تعداد آزمون‌ها، planned looks، horizon، هزینه‌ها و حداقل نمونه.
9. پنج gate را با معیار دقیق، ورودی اجباری، علت رد و خروجی قابل ممیزی مستند کن: ریاضی، آماری، provenance/اطلاعات، temporal OOS، اقتصاد خالص.
10. هر gate باید در صورت دادهٔ ناقص/نامعتبر/غیرقابل‌ردیابی fail شود؛ وضعیت‌ها و دلیل‌ها machine-readable باشند.
11. ثبت fingerprintهای ورودی و خروجی، نسخهٔ evaluator و timestamp؛ تکرار آزمون یا تغییر preregistration باید در ledger تاریخچه داشته باشد، نه overwrite.

### مرحله C — اتصال دادهٔ واقعی و اخبار
12. providerها را به‌صورت adapter مجزا بساز؛ بدون credential/provider واقعی، حالت روشن نشود.
13. از ابتدا یک provider آزمایشی/مجاز و سپس provider production با شرایط licensing روشن انتخاب کن؛ هیچ لایسنس را خودکار فرض نکن.
14. schema دادهٔ OHLC/tick را همراه timezone، source timestamp، ingestion timestamp، gaps، duplicates، corrections و quality flags بساز.
15. هر snapshot واقعی را ذخیره و hash کن؛ امکان بازتولید دقیق یک آزمایش از همان snapshot فراهم شود.
16. مسیر اخبار و macro calendar جدا: provider، timestamp، currency/asset impact، event importance، source URL/ref و revision history.
17. پیوند بازارهای وابسته (FX، DXY، نرخ‌ها/عوامل کلان) فقط با timestampهای هم‌زمان و دادهٔ واقعی؛ اختلاف timezone و stale data باید تشخیص داده شود.
18. دادهٔ نبود/تعطیلی/خرابی provider به NO_DATA/WAIT منتهی شود، نه تولید قیمت یا خبر ساختگی.

### مرحله D — متخصصان، ابزارها و مهندس تصمیم مرکزی
19. هر متخصص قرارداد مستقل داشته باشد: ورودی snapshot مشترک، افق مشخص، خروجی ساخت‌یافته، confidence/calibration، evidence refs، dissent و وضعیت abstain.
20. نقش‌ها شامل تحلیل روند، نوسان، ساختار، برگشت، اخبار/macro، microstructure، آمار و ممیزی ریسک باشند؛ همه مستقل و versioned.
21. هر ابزار باید provenance، version، input/output schema، timeout، retry policy، هزینه و audit log داشته باشد.
22. متخصص‌ها نباید رأی hard-veto کور یا خبر/پیش‌بینی را به‌عنوان truth وارد کنند؛ اختلاف نظر و عدم‌قطعیت باید به مهندس مرکزی گزارش شود.
23. مهندس تصمیم مرکزی خروجی متخصص‌ها را روی شواهد هم‌زمان، کیفیت داده، اختلاف نظر، هزینه و افق جمع‌بندی کند؛ در این فاز فقط Shadow decision، نه سیگنال اجرایی.
24. ثبت کامل «چه چیزی دید، چه چیزی رد کرد، چرا، و چه نتیجه‌ای بعداً رخ داد» برای هر تصمیم.

### مرحله E — چرخهٔ خودمختار پژوهش
25. چرخهٔ خودکار: تشخیص ضعف/رژیم → طرح سؤال → تولید چند فرضیه → preregistration → ارزیابی sandbox → آزمون OOS → گزارش → پیشنهاد بازبینی انسانی.
26. ابداع روش فقط از DSL محدود و sandbox؛ اجرای کد arbitrary، دسترسی به secretها یا تغییر استراتژی اصلی ممنوع.
27. ثبت تمام فرضیه‌ها، duplicate detection، تاریخچهٔ شکست‌ها و جلوگیری از انتخاب گزینشی نتایج.
28. بودجهٔ محاسباتی/زمانی، سقف آزمایش‌ها، توقف در صورت عدم‌کیفیت داده و کنترل multiple testing.
29. زمان‌بندی شبانه فقط گزارش/پیشنهاد تولید کند؛ نه تغییر خودکار قواعد، merge یا deploy.

### مرحله F — Workspace و استقلال زیرساخت
30. ایجاد مخزن مستقل `AUTONOMOUS` / IMI و انتقال/بازسازی تاریخچه با حفظ audit trail؛ قبل از این کار بررسی شود که کد پژوهشی در مخزن مشترک به هیچ ELIA component وابسته نیست.
31. ساخت محیط جداگانهٔ dev/test/staging، secret management، backup و database migration.
32. ساخت UI/Workspace برای وضعیت provider، data freshness، متخصص‌ها، آزمایش‌ها، فرضیه‌ها، پنج gate، اختلاف نظر، readiness و audit history.
33. API و UI فقط با auth، rate limits، input validation، logs و health/readiness تفکیک‌شده.
34. Deploy staging فقط پس از اجازهٔ کاربر؛ live mode همچنان خاموش و ممنوع تا validation و approval جداگانه.

### مرحله G — اعتبارسنجی مستقل و دروازهٔ نهایی
35. بررسی leakage، look-ahead، survivorship، selection bias، overfit، regime drift، dependence، costs و execution assumptions.
36. مقایسه با baselineها و کنترل‌ها؛ گزارش uncertainty و confidence intervals؛ ثبت نتایج منفی.
37. آزمون بازتولید توسط شخص/فرایند مستقل و بازبینی license/data rights.
38. مستند کردن محدودیت‌ها، عدم قطعیت، risk of ruin و معیار توقف.
39. تنها پس از عبور مستند از تمام gates، ارائهٔ پیشنهاد برای مرحلهٔ بعد به کاربر؛ خودکار promotion/real trading انجام نشود.

## 7) چک‌لیست کوتاه شروع فردا
- [ ] بازکردن این سند و ادامه از بخش 6، مرحله A.
- [ ] بررسی PR #15 و آخرین HEAD/CI.
- [ ] خواندن log شکست یا تأیید pass واقعی تست‌ها.
- [ ] اجرای/تکمیل تست‌های evaluator و API، ثبت شمارش تست‌ها.
- [ ] بررسی fail-closed و عدم وجود side effect اجرایی.
- [ ] اصلاحات کوچک با commit مجزا؛ بدون Merge و Deploy.
- [ ] سپس حرکت به مرحله B: قرارداد artifact و preregistration نسخه‌دار.

## 8) لینک مرجع
- PR #15: https://github.com/yahea365/forex-signal-app/pull/15
- شاخه: https://github.com/yahea365/forex-signal-app/tree/independent-market-intelligence/bootstrap
- این سند: `docs/AUTONOMOUS_IMI_CONTINUATION_2026-12-20_FA.md`

**تعریف پایان واقعی پروژه:** repo مستقل، providerهای مجاز و فعال، شواهد قابل بازتولید، متخصصان/ابزارهای متصل، چرخهٔ خودمختار پایدار، Workspace کامل، تست و CI سبز، ممیزی مستقل، و readiness مستند. تا آن زمان پروژه پژوهشی/Shadow باقی می‌ماند.


## 2026-12-20 continuation — artifact identity hardening
- Re-verified CI for previous PR merge commit 80bf3ab95f68b7e93bc2adb4f4ff80d997fd9e6f: successful; full test step reported 171 passed, 1 warning (Starlette TestClient/httpx deprecation). Both test and source-package jobs succeeded. This validates the tested PR merge commit at that point, not external provider or scientific validity.
- Added app/research/artifact_contract.py with versioned contract imi-method-artifact-v1.
- Scientific mathematical gate now requires stable method ID, DSL version, canonical method-definition text, explicit artifact contract version, and SHA-256 digest that actually matches the method-definition UTF-8 bytes. Caller-supplied digest alone no longer qualifies.
- Added evaluator tests for changed definition/digest mismatch and missing/unversioned method definition. Updated README to clarify that hash integrity does not authenticate authorship, vendor data, licensing, or scientific truth.
- Code commits: a4f9d90671a781bb6a7a797f8ce5e25195e8c5b8 (contract), edc8bf1a006f3c206182328d5e02508e2a4bb7e3 (evaluator), 93dcbf61a5b9a9f7b03411df174f9c306e3ff101 (tests).
- Documentation commit: a8720a6a293190c855ca39c86184333de98f3e63.
- CI for code commit 93dcbf61 was queued then in progress at last check (run 50581677392); no final result yet. README-only follow-up is newer, so re-check branch HEAD and workflow before calling this change verified.
- No merge, deploy, provider connection, live signal or trading operation.
- Next: check run 50581677392; fix any failure; add schema for immutable preregistration and evidence snapshot provenance, then harden temporal and statistical inference (the evaluator currently labels its IID normal screen as a diagnostic, not confirmatory inference).


### Follow-up hardening later on 2026-12-20
- Temporal gate now checks each fold's train-end/test-start/test-end against the artifact's timestamp series and rejects OOS test windows that overlap or are out of order. Added tests for overlap and a boundary timestamp not present in the sample. This is structural checking, not a proof of absence of every possible leakage source.
- Code commits: d4074bf95632b7049c833300276313176afe646a (temporal evaluator), d892bfa1a854e8103dc0f24ff20112ef0da517cc (tests).
- README update commit: 6a87732757f0606702e0668c4f21cc18932cb22a.
- Workflow run 50581727852 was queued/in progress for the code change at last poll; no final CI result is confirmed yet. The earlier run 50581677392 was also still queued/in progress. Do not mark the new evaluator/tests as CI-verified until a successful run on the current code HEAD is confirmed.
- Latest code HEAD at this update: d892bfa1a854e8103dc0f24ff20112ef0da517cc; branch remains independent-market-intelligence/bootstrap, PR #15 open Draft; no merge or deploy.


### 2026-12-20 — Immutable preregistration ledger and linked assessment API
- Confirmed run 50581727852 (commit d4074bf95632b7049c833300276313176afe646a): both test and source-package jobs succeeded. This includes the method digest and OOS fold-alignment changes. The test job completed compileall and pytest successfully.
- Added `app/research/scientific_preregistration_registry.py`: append-only SQLite registry, canonical JSON SHA-256, read-time digest integrity check, duplicate plan rejection, and fail-closed validation of method identity, family, hypothesis, metric, alpha, minimum samples/clusters, planned looks, full cost assumptions, source/license/dataset/snapshot plan, temporal split/purge/holdout and multiple-testing plan.
- Added `POST/GET /api/research/scientific-preregistrations` and `POST /api/research/scientific-assessments/registered`. Registered assessment checks submitted method ID/hash against frozen plan; output remains research-only, promotion forbidden, signal emission disabled.
- Added registry tests and API binding tests. README documents boundaries.
- Commits: registry 174e96aafd9263c1191c79c71d20615b70276418; registry tests dc3c24a2365ce85ed8fb84e607ff8394da0ad9ec; API/routes 118ff6a254d25b2d7db4125ce74d5d1cd01bb0fc; API tests 4c63ce9ec27a33799c2459bf5af0ea33bf1b6803; README 40d6a4ee23f06e43f0b53621a2fb4426e6d3dc7c.
- CI run 50582376005 was queued at last poll for the API commit; no final result yet. Check CI on latest branch HEAD before claiming validation.
- Limit: local content-addressed append-only records are not an external timestamping service and do not authenticate data vendor or author. Existing unregistered screen endpoint remains for exploratory research; only the registered route binds to a frozen plan.
- No merge, deploy, provider connection, live signal or trading operation.
- Next: CI verify; fix issues; strengthen statistical inference beyond IID normal diagnostic (dependence-aware confidence intervals and preregistered multiple-testing integration), then verify the entire API and security surface.


### Last update — API security test and live CI poll
- Added a regression test asserting both GET and POST scientific preregistration endpoints return 401 in production mode without a configured bearer token. Test commit: f5fcc3b19b6d6024e8483ae3adf859062578bf83.
- CI run 50582376005 (triggered for API/routes commit 118ff6a254d25b2d7db4125ce74d5d1cd01bb0fc) has completed dependency install and compileall successfully; pytest was still running at the last poll. It predates the new API test commit, so its final success would not cover that newest test file. No CI run was yet returned for f5fcc3b.
- Latest code/test commit: f5fcc3b19b6d6024e8483ae3adf859062578bf83. Latest continuation document commit is being written after this checkpoint; check branch HEAD and CI before marking final test coverage complete.


### 2026-12-20 — Dependence-aware statistical gate
- Upgraded the evaluator from IID standard error to the existing project's HAC/Newey-West and date-cluster robust diagnostics. It reports effective N, design effect, HAC SE, cluster-robust SE, conservative max SE, one-sided preregistered alpha and critical value.
- Statistical gate now requires effective sample size and independent date-cluster count to meet preregistered minima, and evidence to clear the preregistered target using dependence-aware uncertainty.
- Added tests asserting dependence diagnostics are emitted and that 60 intraday observations within one date cannot satisfy independent cluster requirements.
- Code commits: 434c93166d786fabd5961a39e06c36a5f303cf11 (HAC/cluster gate), f336b616260ae2b8b6cbe8d323b8f7e8e6bda9cd (remove unused IID import), 7e9af41413941a6e3ff176c996c1e1357c34496c (tests); README 7b9c890f8af16896477f1afea7edfb17cfa76c7f.
- CI run 50582462091 started for evaluator code commit 434c931; setup-python was in progress at last poll. Test commit 7e9af4 and README are newer than that run, so final CI on the current HEAD remains to be verified.
- Statistical screen still is not confirmatory: registered moving-block bootstrap design and multiplicity across the full method family remain outstanding. No claims of profitability, promotion, signal emission or live trading.


### 2026-12-20 — Content-addressed dataset snapshot verification
- Data sufficiency gate no longer accepts a 64-character snapshot hash by shape alone. It requires `snapshot_payload` canonical JSON, verifies its SHA-256 against `snapshot_sha256`, and checks that payload timestamps, gross/net returns, costs, and provider dataset ID exactly match the evaluated series.
- Added fixture generation and tampering tests: payload changed without digest update, and evaluated returns diverging from a still-valid hashed payload.
- Evaluator commit: 610b19f551ef29c156b9ac013b6ccdd8c1432c06; test commits cad9176166a3bb681e0c8d832ec7fc59accce941 and 67d26fe8b09c42e3bcf77f80d2b9edfd2aaf6baf; README commit 7e436ca162a31b79cce052a23422198926d0bdf0.
- CI run 50582519142 was in progress for evaluator commit 610b19f at last poll; newest snapshot tests and README are later commits. Current branch HEAD/CI must be checked for final validation.
- Boundary: hash alignment establishes payload consistency only; it does not authenticate the vendor, license, real OHLC history, or source calculation. Remains SHADOW/Research only.


### CI failure diagnosis and correction-in-progress
- Run 50582519142 checked out commit 610b19f551ef29c156b9ac013b6ccdd8c1432c06 and reported **188 passed, 1 failed**. Failure: baseline evaluator test expected data gate pass but that checkout's fixture did not yet include the newly required content-addressed `snapshot_payload`; evaluator's fail-closed behavior was correct, test fixture was behind the new contract.
- Added canonical snapshot payload + hash construction and provenance-tampering/alignment tests in later test commits cad9176166a3bb681e0c8d832ec7fc59accce941 and 67d26fe8b09c42e3bcf77f80d2b9edfd2aaf6baf; added explicit snapshot contract version in evaluator commit bde5d53d39551fdfb8763b2697f58a4c2fee7f7b.
- The failing run did not include these later fixture/test corrections. No green CI yet for the current branch HEAD after these changes. Must get a fresh CI run on current code and tests, then inspect logs and fix further failures; do not mark as resolved until successful.


### Evidence snapshot envelope versioning and latest CI
- Snapshot payload must explicitly carry `contract_version=imi-evidence-snapshot-v1`; evaluator rejects missing version even when digest is valid. Details report verified contract version only after this check. Added test for correctly hashed but unversioned payload.
- Commits: 5394a7074e954e7ca950544f148c0056e4a7a47b (enforce version), 476704ece420d0115a5bb6e1394b864bf839b65a (tests), a77737dfbd499ad95238548cbd4359c171087fb0 (README), 6b0a042a4d9a73bb30f3c4afab2acfbdf320610c (report only verified version).
- CI run 50582614514 was in progress for code commit 5394a707 at last poll; its checkout predates the new explicit-version test update, so it may not cover the final fixture. Await/inspect its result and obtain CI on current HEAD.
- Current CI history is mixed: 50582462091 succeeded on earlier HAC/cluster code (187 passed, 1 warning); 50582519142 failed on older snapshot-gate commit (188 passed, 1 failed because the fixture lacked snapshot_payload); later fixture and envelope-version corrections are committed but not yet confirmed green.

- Latest evaluator audit refinement: commit 410ce39be6132cc262d730598b52b7e92ea35d2c reports the canonical snapshot payload byte length in the assessment details for reproducible payload-size auditing.


### CI regression and fix — snapshot validator initialization order
- CI run 50582635814 checked out 6b0a042a4d9a73bb30f3c4afab2acfbdf320610c and failed: 180 passed, 12 failed. Root cause in evaluator: snapshot alignment referenced `costs` before the variable was initialized, raising `UnboundLocalError` across evidence evaluation tests.
- Fixed by initializing `costs = artifact.get("costs_bps")` before snapshot validation. Fix commit: b68f40b9270ef5f3c83ea0f6fae917360172c9d3.
- The fix is committed but no CI run for b68f40b was returned at the last poll. Must validate latest HEAD before considering this resolved.


### 2026-12-20 — Configurable real market-data provider path
- Added `app/data/provider_client.py`: requires HTTPS provider URL, bearer token, provider ID, license reference and dataset ID from server env; makes external request, validates provider/dataset/license identity and requested symbol/timeframe, validates candle contract through existing SnapshotRegistry, and fails closed on HTTP/network/invalid JSON/provider response. No synthetic/fallback candles.
- Added `POST /api/data/provider/snapshot`; source must also be on `IMI_APPROVED_DATA_SOURCES` allowlist, then validated snapshot is persisted immutably. 503 missing configuration, 502 provider/contract issue, 403 unapproved source, 409 immutable snapshot conflict.
- Added adapter tests using httpx MockTransport and API tests for allowlist, persistence, no-provider 503; no real external call or credentials used.
- Commits: provider adapter 09568df6d0b2ba8c3bbcc968e9f06842c3486402; adapter tests 44fd69f3e5caa2aff615f5ec4c5b25f24ba7371e; API route cda8723d5ac2dcdc830036f208e5db5d52d839b2; API tests d016f52c6093b6676eff941638621d2566eeae70; README e921516e82ec428abf81b9ec1d1ccb4d5533b2c4.
- CI run 50582771400 queued for provider API commit at last poll; not final yet. No real provider configured, no feed connection or live operation.


### Additional CI failure analysis and exact correction path
- Run 50582712164 checked out b68f40b and reported 191 passed, 1 failed. The remaining failure was a test asserting snapshot digest verified; its hand-written digest serialization differed from the evaluator canonical helper in that run's fixture. Test now calls evaluator's `_artifact_fingerprint` helper for the same canonical rule (commit 1fe0dfe84decdd1d1574eed6d693971f0fe6d91a).
- Provider CI run 50582771400 checked out cda8723 and reported 201 passed, 1 failed, same older digest test mismatch; adapter tests themselves did not fail. Current CI run 50582840878 is queued/in progress for evaluator commit 4d46ceae568727d2379a6d3217f35460c9d61a8a, which includes the canonical helper test correction; awaiting final result.
- The current code still has no provider configured and must remain research-only. The latest CI must pass before this work is described as validated.


### 2026-12-20 continuation — verified CI failure and fixture correction
- Polled run 50582840878 to completion: failed at commit 4d46ceae568727d2379a6d3217f35460c9d61a8a with 204 passed / 1 failed. Failing test: `test_snapshot_payload_must_align_with_assessed_return_series` expected payload digest verified while assessed-series alignment was false.
- Root cause: test fixture assigned the artifact's timestamp/return/cost lists and dict directly into snapshot payload, so mutating assessed returns also mutated the supposedly separate payload after its digest was computed. The evaluator's separate digest-versus-alignment semantics were right; test fixture needed independent copies.
- Corrected fixture copies lists and costs dict before fingerprinting. Commit `e700d629b00fbb3fdabc51d238eaefd71a2fbabf`. This makes digest integrity and assessed-series alignment independently testable.

### News/macro evidence validation boundary added
- Added `app/research/context_evidence.py`: fail-closed NEWS/MACRO evidence envelope validation; canonical SHA-256, operator-approved provider ID, explicit license and dataset refs, timezone-aware observation/release times, freshness check, unique item IDs, news impact/currency/released fields, macro metric/currency and finite actual/consensus/previous values.
- Returns a content-addressed evidence receipt marked provider-data-only, not a forecast or signal; promotion remains forbidden. It does not fetch external news/macro feeds, authenticate vendors, or independently prove license compliance.
- Added tests in `tests/test_context_evidence.py` for valid news/macro packages, invalid digest/source/license/time/freshness, malformed impact/duplicate IDs, and nonfinite macro values. Updated the IMI README with this boundary and its outstanding provider-integration status.
- Commits: context validator `87ae49102735c0afc12fe38959ca88894214f800`; tests `0289c7a8a2bd4a8d5a4c838966f557bc86ada151`; README `6f888bcee189dbd5cc22dba53645b816b9e45e81`.
- Latest CI run `50583182808` is queued/in progress on the test commit. Poll and resolve all failures before marking the branch CI-green.

### Immediate next steps
1. Poll CI run 50583182808; fix any failures and rerun.
2. Add immutable persistence/API for the context evidence receipts and verify retrieval checksum, matching the market snapshot pattern.
3. Connect only a real, operator-approved licensed news/macro vendor after credentials and allowed-use are verified; do not mock this as a live feed.
4. Establish separate GitHub repository isolation from the ELIA QUANT repo (branch folder is not true repo isolation), then port only this project's files and re-run CI.
5. Integrate external AI specialist services only behind a documented evidence input/output contract; current roles remain deterministic in-process checks, not independent LLM agents.
6. Keep all method promotion, trading, broker execution, and production deployment disabled until independent OOS review and explicit user approval.


### 2026-12-20 — CI failure corrected and evidence receipt persistence/API
- Run 50583182808 failed on test `test_macro_nonfinite_actual_rejected` because its helper tried to JSON-hash a NaN before it could assert the validator rejects nonfinite values. This was a test construction defect; the validator correctly refuses nonfinite canonical JSON. Fixed the test to provide a deliberately mismatching digest and exercise numeric validation first. Commit `037c31599b8dfed9bff03295b5ba3cadb1235ad6`.
- CI run 50583356649 on commit 037c31599b8dfed9bff03295b5ba3cadb1235ad6 completed compileall and pytest successfully. Source-package job was queued at the last poll; later commits still need their own CI confirmation.
- Added append-only SQLite registry `app/research/context_registry.py` for context evidence receipts, with idempotent replay, conflict detection and identity verification on retrieval. Commits `6bc4a5957556971cbfdc4723e3b7e7bb9cea0d82` and cleanup `ede29a0dffa2cc74b3c29c72f1f4c333ce36c7c8`.
- Added authenticated API in `app/main.py`: POST context evidence validates against `IMI_APPROVED_DATA_SOURCES` then stores receipt; GET list supports NEWS/MACRO filtering; GET by digest verifies identity on read. Added registry and API tests. Commits `8d6b863fed3d012cd8c6757b4110fa27cc24037f` and `96f42f3ff7093358e83c6a5c958f495d1d376720`, `68c355e033ae8758effcf14b64604f8046426351`.
- Updated README with API contract and storage semantics (`df1fd71faaad1443ea2b09c4329d2dfdd0a4912a`).
- Immediate validation: poll latest branch CI after API, registry and README changes; fix failures and confirm source package build. Then continue with real vendor connector integration only after provider/license approval. No real feed or vendor credentials exist yet.


### 2026-12-20 — generic HTTPS provider connector added
- Added `app/data/context_provider_client.py`: configurable HTTPS-only GET adapter for `/v1/context/snapshot?kind=NEWS|MACRO`, server-side bearer token, explicit provider/license/dataset identity matching, redirects disabled, errors fail closed, no synthetic fallback. Missing configuration raises 503 boundary; malformed provider responses raise contract errors.
- Added `POST /api/data/provider/context?kind=NEWS|MACRO` to fetch provider package, run the established allowlist/evidence validation and append immutable receipt. Added adapter and API tests.
- Required env keys: `IMI_CONTEXT_PROVIDER_URL`, `IMI_CONTEXT_PROVIDER_TOKEN`, `IMI_CONTEXT_PROVIDER_ID`, `IMI_CONTEXT_PROVIDER_LICENSE_REF`, `IMI_CONTEXT_PROVIDER_DATASET_ID`. Documented provider contract and safety boundary in README.
- Commits: adapter `c624895a8cf5259cb37e77a78904772f64e383bd`; API `3821f1fdd442ffc049d8984a164f19a2a11f2b4a`; adapter tests `d0727abd335ecc5d5c2c08802ee2be31d460f9f8`; API tests `e050dee6b8169c82ed6da304d585f8992433b9a4`; README `d41cbed1f464220c75c86e33f7b90a5d5f9526ec`.
- Still pending: latest CI after these API/provider commits, source-package build confirmation, real vendor selection/contract/licensing/credentials, true separate repository migration, independent scientific review and external AI specialist services. No live feed is connected yet.

### 2026-12-20 — Provider URL validation and CI correction

- Market-data and NEWS/MACRO context-provider adapters now parse HTTPS authorities and reject missing hostnames, malformed ports, embedded credentials, query strings and fragments. Owned HTTP clients disable redirects; failures remain fail-closed with no synthetic fallback.
- Added regression coverage for unsafe provider URL forms. The first context-provider test run failed because the new test omitted the provider_config import; this was a test defect, fixed in commit 5ff8f1f8657d4f0316b74466bd46ab26ee0729e0.
- Corrected code/test commit: 5ff8f1f8657d4f0316b74466bd46ab26ee0729e0.
- Push CI run 50601144568: 316 passed, 1 warning; test and source-package jobs succeeded. PR run 50601148834: both test and source-package jobs succeeded.
- README provider-transport note was added in commit e2325c849507267a018fceaab62ed38c5031c489 and was included in the successful corrected-head workflows.
- The earlier failures 50601030627 / 50601033088 were caused by the missing test import and are superseded by the successful corrected-head runs.
- Still outstanding: vendor selection, independent licence/authenticity verification, provider host/DNS/IP egress controls, real licensed data, separate GitHub repository migration, independent scientific review and external AI specialist services. No provider credentials or real feed have been configured. No merge, deploy, broker, live signal or trading operation.

### 2026-12-20 — Context-evidence ledger immutability and verified reads

- Hardened ContextEvidenceRegistry with SQLite update/delete triggers, canonical digest verification before append, exact idempotent replay, and conflict detection for changed content reusing an existing digest.
- Both get and list now verify each receipt's canonical evidence SHA-256; list no longer bypasses integrity checks by returning raw stored JSON.
- Context evidence API list failures are converted to a generic HTTP 500 without exposing internal checksum details.
- Added regression coverage for forged digests, changed-content conflicts, update/delete rejection, tampered get/list reads, and API error redaction.
- Intermediate test failures were diagnosed and corrected: duplicate conflict handling now checks existing digest/content before validating a new candidate receipt; tamper tests drop the update trigger only to simulate privileged out-of-band database corruption.
- Latest corrected code/test commit: 7928e39ba4f494709e7337ecf8f5b97c6566f2ec.
- Push CI run 50601580312: **319 passed, 1 warning**; test and source-package jobs succeeded. Re-run/confirm the PR workflow on the corrected head and on the documentation follow-up.
- Remaining boundary: SQLite triggers and checksums provide application-level integrity, not external timestamping, vendor signatures, or protection from a privileged host/database replacement. No real provider or vendor credentials are configured. No merge, deploy, broker, signal emission or real-money trading.

### 2026-12-20 — Legacy caller-supplied p-values blocked

- Audit found that the legacy study assessment API accepted p-values directly from the caller and persisted Holm/Bonferroni decisions without binding the values to stored evidence.
- The legacy POST assessment route now returns HTTP 403 and never calls the study assessment registry. Legacy walk-forward confirmatory linkage returns HTTP 422 because the adaptive parameter-generation grid is not frozen and bound to preregistration.
- Legacy study preregistration is retained for recordkeeping only and returns explicit assessment_api_enabled=false plus a reason. The supported evidence-bound scientific assessment/multiplicity workflow is separate.
- Added regression tests for direct p-value rejection, no assessment persistence, and legacy adaptive-grid confirmatory blocking.
- Corrected code/test commit: 2686d2188836aae0505c11aaeae09f4edd0eabb7.
- CI run 50602242694: **320 passed, 1 warning**; compileall/dashboard JS validation, test and source-package jobs succeeded.
- Outstanding: implement a server-verified frozen parameter grid and selection protocol before re-enabling confirmatory walk-forward inference. Do not interpret legacy study records or adaptive-grid comparisons as confirmatory. No merge, deploy, broker, signal emission or real-money trading.

### 2026-12-20 — Legacy study ledger update/delete controls

- Added SQLite BEFORE UPDATE/DELETE triggers to legacy study preregistration and assessment tables. Insert operations remain available for recordkeeping/internal tests.
- The caller-supplied p-value API remains disabled (403); adaptive walk-forward confirmatory linkage remains blocked (422) until a server-verified frozen parameter grid is implemented.
- Added regression tests for immutability of both study tables.
- Latest test commit 64824263d0d98f6716ea8b9a6ad5b6758a942509; CI run 50602556703: **321 passed, 1 warning**; test and source-package jobs succeeded.
- These triggers do not protect against privileged database replacement. No confirmatory assessment, merge, deployment, broker, signal emission or trading operation is enabled.


### 2026-12-20 — Parameter-grid binding to the complete multiplicity family

- Verified CI run `50604169850` on commit `260f452de55263e9e10407131e2d39c6a6ec8038`: both `test` and `source-package` jobs completed successfully. The workflow includes dependency installation, Python compileall, dashboard JavaScript syntax validation, pytest diagnostics and clean source-package creation.
- Audited the frozen parameter-grid route and found a scientific provenance gap: candidate pairs were frozen, but candidate hypotheses were not individually named or bound to the immutable multiplicity-family preregistration. The route also did not verify that the scientific preregistration's correction method, alpha and complete hypothesis family matched the registered multiplicity family.
- Upgraded the parameter-grid contract to `imi-parameter-grid-v2`. Each candidate now requires a unique `hypothesis_id`; the API checks the referenced multiplicity-family record and digest, correction method, scientific alpha, exact candidate-to-hypothesis set equality, and primary-hypothesis membership before accepting the grid.
- Added registry and API tests, including rejection when a candidate hypothesis is outside the frozen multiplicity family.
- Commits in this change series: `f1e85ea3d226089993ffc84b633e3e25f868b4c7`, `8070726978622bd32143c1227443417e886f3811`, `59d12a6b0f4af1a2d9ac0dc1781ca395da36b1c2`, `711ea5b435746031d03411fbb7454562ae2ec295`, `576b01a98d6e6cd897bee931c4700f515d5dbfec`, `eefe9d5c2d2a0c06522d6a8e7ac4f795521505b1`, `8ebdbcea7fdbda7a1a58f141b52cc3193f06e5ab`.
- Latest code/test CI run `50604741426` on `8ebdbcea7fdbda7a1a58f141b52cc3193f06e5ab` was queued at the time of this update. Do not mark the change validated until this exact-head run completes successfully; diagnose any failure and rerun.
- Important remaining boundary: this binding freezes the multiplicity family but does not yet create a candidate-specific scientific evidence artifact/assessment for every grid member. Confirmatory inference must remain blocked until each candidate's stored evidence and p-value are generated from its own preregistered OOS record and the complete multiplicity family is assessed from those stored records. Do not accept caller-supplied p-values.
- No real data provider, NEWS/MACRO vendor credentials or verified licence are configured. The project still resides as a folder/branch in the shared ELIA QUANT repository; physical repository isolation remains incomplete. No merge, deploy, broker, signal emission or trading operation is enabled.

### Next execution order

1. Poll CI run `50604741426` for the exact latest code/test head; inspect both jobs and fix/retest any failure.
2. Build candidate-specific evidence artifacts and immutable scientific assessments from the frozen grid, preserving each candidate's OOS return provenance, costs, preregistration ID, hypothesis ID, p-value and confidence interval. Verify the complete multiplicity family is assessed only from these stored records.
3. Add adversarial tests for mismatched multiplicity digest, correction method, alpha, missing/extra candidate hypotheses, replay, and evidence tampering.
4. Keep external data-provider onboarding blocked until a named vendor, allowed-use licence, dataset contract and credentials are explicitly approved/configured.
5. Complete physical GitHub repository isolation only after the destination repository name/visibility and migration permissions are confirmed; do not merge this branch into `main`.
6. External AI specialists remain unconnected until their evidence I/O contract, service identity, data access and audit trail are independently defined.


### 2026-12-20 — Candidate-specific OOS evidence and server-derived multiplicity

- Added `ParameterCandidateEvidenceRegistry`, an append-only SHA-256 ledger with unique (grid, hypothesis) identity, strict candidate/fold/timestamp checks, gross-minus-all-costs reconciliation and read-time integrity verification.
- Added per-hypothesis evidence generation. It evaluates exactly one frozen candidate against the immutable market snapshot, captures each OOS trade with its source bar index and timestamp, gross/net return, date cluster and fold ID, and stores the complete train-label/purge/test boundary geometry.
- Added a candidate evidence listing API and a server-side scientific-screen API. The latter rebuilds the evidence artifact from the stored candidate ledger and stored source snapshot; it does not accept a client-created candidate artifact.
- Extended the scientific evaluator with source-indexed temporal validation. It verifies each trade timestamp against the exact snapshot candle at its bar index, binds every observation to exactly one fold, and checks the training-label end, purge gap, expanding-window boundaries and non-overlap. Snapshot payload digest covers the trade series, costs, source snapshot checksum, full market timestamp index and fold IDs.
- Removed caller-supplied p-values from multiplicity assessment inputs. The API now derives p-values from the stored scientific-assessment details and rejects extra fields, preventing caller-selected significance values.
- Added tests for candidate evidence idempotency, append-only/tamper detection, gross/net/cost reconciliation, OOS index bounds, purge geometry, source-indexed evaluator chronology, and candidate API assessment. Test runs before the final test-fixture adjustment exposed and led to fixes for legacy p-value fixtures, OOS boundary assertions and the minimum full-snapshot index size.
- Candidate scientific screens intentionally remain blocked where the frozen method has no independently verified mathematical proof, the data provider is not approved/licensed, the required sample/cluster counts are not met, or the complete multiplicity family is not assessed. No performance claim, method approval, promotion or signal is inferred from ledger persistence.
- Latest validation run at this documentation point is still pending; see the exact-head CI run for the final outcome before marking this series green.


### 2026-12-20 — Complete-family orchestration and primary linkage

- Added `POST /api/research/parameter-grid-preregistrations/{grid_id}/assess-complete-family`. It loads the immutable grid, scientific preregistration and multiplicity family; checks exact hypothesis-set equality; requires stored evidence and scientific assessments for every hypothesis; verifies the candidate evidence digest and family provenance; requires mathematical, data, temporal and net-economic screens to pass; and derives raw p-values only from stored assessment details.
- The complete-family route persists the Holm/Bonferroni/etc. result in the append-only multiplicity assessment ledger. No caller-supplied p-value or candidate list is accepted by this orchestration endpoint.
- Candidate scientific assessment can optionally receive a `multiplicity_assessment_id`; this is allowed only for the preregistered primary hypothesis and only when the stored receipt matches the complete frozen family. The scientific evaluator then verifies the primary evidence digest, server-computed raw p-value and family-adjusted decision.
- Candidate evidence timestamp validation now parses timezone-aware ISO-8601 values, enforces increasing UTC instants and source-bar indices, and verifies that the date-cluster label matches the UTC observation date.
- This orchestration intentionally fails closed if any candidate has missing evidence, missing assessment, unapproved/unlicensed data, insufficient sample/cluster counts, or an unverified mathematical method. A family-adjusted result is not available until all gates required for family inclusion are met.


### 2026-12-20 — Complete-family candidate workflow CI verified

- Exact code/test commit `71f059fb3a81d5e57f577ea49aefa124ec90da3d` passed GitHub Actions run `50606121993`: **354 passed, 1 warning** in the full pytest suite; Python compileall and dashboard JavaScript validation succeeded; both `test` and `source-package` jobs completed successfully.
- The successful run includes the complete-family orchestration test: no family adjustment is accepted when candidate evidence is missing, and a complete registered family can be adjusted only from stored candidate assessments and their server-derived raw p-values.
- It also includes candidate-specific evidence generation, source-indexed temporal checks, UTC timestamp/date-cluster checks, p-value caller rejection, append-only registry tests and the prior full research suite.
- This is code/test/package validation only. It does not validate real data-vendor authenticity/licensing, prove any trading method, create an independent repository, connect external AI specialists or authorize production/live operation.
- Earlier failed runs in this series are superseded by this exact-head successful run; retain their logs as regression history rather than treating them as current status.


### 2026-12-20 — Provider exact-host egress policy

- Added shared `app/data/egress_policy.py` for exact-host allowlisting of HTTPS provider origins. It rejects missing/non-HTTPS hosts, embedded credentials, query/fragment, non-443 ports, path prefixes, non-allowlisted hosts, local/internal hostnames and non-public IP literals.
- Market-data configuration now requires `IMI_ALLOWED_PROVIDER_HOSTS`; NEWS/MACRO context configuration now requires `IMI_ALLOWED_CONTEXT_PROVIDER_HOSTS`. Both adapters revalidate their target before requests and continue to disable redirects.
- Added regression tests for exact-host mismatch, private IP destinations, nonstandard ports and path prefixes.
- This does not pin DNS resolution or prevent a permitted hostname from resolving to a private address after configuration. Network-level outbound DNS/IP egress rules remain mandatory before any real vendor credentials are installed. Host allowlisting is not vendor authentication or licence proof.
- No real provider or allowlist is configured; all provider calls remain disabled/fail-closed.


### 2026-12-20 — Exact-host provider egress CI verified

- Code/test commit `d3117fb5ade830099655cfd16b30e627fe3c1631` passed CI run `50606361568`: **356 passed, 1 warning**; Python compileall and dashboard JavaScript validation succeeded; both `test` and `source-package` jobs completed successfully.
- The successful suite includes the shared exact-host HTTPS egress policy and market-data/NEWS-MACRO adapter tests for allowlist mismatch, non-public IPs, nonstandard ports, path prefixes, credentials, query strings, fragments, redirects-disabled behavior and fail-closed provider errors.
- The provider adapters now require exact allowlist settings `IMI_ALLOWED_PROVIDER_HOSTS` and `IMI_ALLOWED_CONTEXT_PROVIDER_HOSTS`. These settings are documented in `.env.example`; no actual host allowlist or credentials were populated.
- DNS resolution is not pinned in application code. A permitted hostname could still resolve to an internal/private address after validation; outbound DNS/IP firewall rules remain required at the deployment/network layer. No provider is connected.
- Later changes after this CI run are documentation and `.env.example` only; no provider credentials, vendor endpoint, merge, deploy or trading operation was added.


### 2026-12-20 — External AI specialist contract boundary

- Added `app/research/specialist_contract.py`: versioned input manifest bound to a checksum-verified stored market snapshot and verified evidence references; strict output schema for specialist/model identity, as-of timestamp, role, SUPPORT/CONTRADICT/NEUTRAL/ABSTAIN assessment, calibration status/reference, evidence refs, findings, dissent, assumptions, latency and cost.
- Numeric confidence is rejected unless a calibration reference is present and the status is CALIBRATED. UNCALIBRATED output must use null confidence. ABSTAIN requires a reason. Output is rejected if it includes unrecognized fields such as signal/order/trade commands.
- Added append-only `SpecialistEvidenceRegistry` with SHA-256 read verification and idempotent exact replay.
- Added authenticated input-manifest, append-evidence and list APIs. The server verifies market snapshot, context receipt and scientific assessment references against their ledgers; external provider ID must be in `IMI_APPROVED_SPECIALIST_PROVIDERS`.
- Responses are explicitly tagged `EXTERNAL_MODEL_OUTPUT_UNVERIFIED`, `ADVISORY_EVIDENCE_NOT_A_VOTE`, promotion forbidden and signal emission disabled. The chief decision council does not automatically consume this ledger; no hard-veto or decision authority is granted.
- `IMI_APPROVED_SPECIALIST_PROVIDERS` is empty in `.env.example`. No external AI model/service has been connected; this is a contract and evidence-storage boundary only.


### 2026-12-20 — External specialist contract and readiness CI verified

- Exact code/test commit `189d4305b80f5d78e525075e09dfc87e3940418b` passed CI run `50607087305`: **371 passed, 1 warning**; Python compileall/dashboard JavaScript validation succeeded; both `test` and `source-package` jobs completed successfully.
- The passing suite includes the external specialist contract, exact snapshot/input-manifest binding, provider allowlisting, uncalibrated-confidence rejection, future-dated output rejection, ABSTAIN reason enforcement, no signal/order fields, append-only registry replay and API authorization.
- Readiness now reports the external-specialist provider allowlist separately from actual connection status; it never reports an external AI specialist as connected merely because a provider ID is allowlisted.
- Repository branch-safety correction: three test-only specialist files were briefly created on the default `main` ref because their create-file calls omitted the explicit target branch. No application/runtime code was changed on `main`. The default branch was immediately restored with an expected-head lease to its exact pre-change commit `8666ee4b7db7d518fc6b47ee360f1615eed966d8`; the three test files were recreated on `independent-market-intelligence/bootstrap`. The current `main` ref was re-read and verified at `8666ee4b...`, and the test files are absent from its tree. PR #15 remains open, Draft and unmerged.
- This correction is recorded for audit transparency. No merge, deploy, Railway/Render operation, provider credential, external AI connection, signal emission or trading action occurred.


### 2026-12-20 — Specialist confidence calibration fail-closed

- The specialist input manifest explicitly sets `numeric_confidence_allowed=false`.
- A specialist cannot label confidence as CALIBRATED merely by attaching an arbitrary scientific-assessment digest. The API currently supplies no verified calibration-report references, so calibrated numeric confidence is rejected.
- Uncalibrated specialist output must use `confidence=null` and `calibration_ref=null`. A future calibration-report registry and independent calibration review are required before numeric confidence can be accepted.


### 2026-12-20 — Final specialist/family hardening CI verified

- Exact code/test commit `9a8d23af168f53aea3eb4733245f2b7aa0f05111` passed CI run `50607418032`: **372 passed, 1 warning** in 27.13 seconds. Python compileall, dashboard JavaScript validation and source-package creation succeeded; both `test` and `source-package` jobs are green.
- This run includes: complete-family assessment from stored candidate records; candidate evidence digest binding; consistency checks across repeated candidate assessments; source-indexed temporal validation; exact-host market/context provider egress; specialist input/output contract; append-only specialist ledger; readiness reporting; and fail-closed specialist calibration.
- External specialist numeric confidence is disabled until a dedicated verified calibration-report registry exists. Current accepted specialist responses must be UNCALIBRATED with null confidence, and remain advisory/unverified.
- This is the latest exact-head code validation. Documentation-only commits after this SHA do not change executable code.


### 2026-12-20 — Source-package template preservation and secret exclusion

- Audited the distributable-source workflow and found that its broad `*/.env.*` exclusion also removed the non-secret `.env.example` setup template.
- Replaced shell wildcard packaging with an explicit Python ZIP manifest. The package now includes `.env.example`, while excluding actual `.env` files, other environment-specific secret files, SQLite/database files and WAL/SHM sidecars, virtual environments and Python/test caches.
- The workflow now asserts that `.env.example` is present in the archive and scans the final archive for forbidden secret/runtime/cache files before upload.
- Corrected workflow commit: `9be8be612418254112d844cacde050769aa28d89`.
- CI run `50608258779`: **372 passed, 1 warning**; Python compileall and dashboard JavaScript validation succeeded; both `test` and `source-package` jobs succeeded. The source archive contained 139 safe files and uploaded successfully (artifact `17358378303`).
- The remaining pytest warning is Starlette's deprecation notice for the legacy `httpx` TestClient integration; it did not fail tests. GitHub Actions also emitted upstream Node.js 20 deprecation notices for pinned v4 actions.
- This was a workflow-only change. No application runtime, ELIA QUANT/ELIA98/YK65 file, Railway service, provider credential, signal or deployment was changed.


### بررسی فقط‌خواندنی Railway و تفکیک سرویس‌ها — ۲۰۲۶-۱۲-۲۰

- فهرست Railway workspace شامل دو پروژهٔ موجود است: `splendid-tranquility` با سرویس‌های `elia-quant` و `elia-quant-1-3-7-staging`؛ و `passionate-serenity` با سرویس‌های `elia-98-api` و `elia-forex-research-agent`.
- تنظیمات خوانده‌شدهٔ `elia-forex-research-agent` نشان می‌دهد این سرویس از مخزن `yahea365/forex-signal-app-` و شاخهٔ `feature/elia-forex-research-agent-staging-20261217`، با Dockerfile مسیر `workspace_agent/Dockerfile` ساخته می‌شود. این همان شاخهٔ `independent-market-intelligence/bootstrap` نیست و نباید مقصد Deploy پروژهٔ مستقل تلقی شود.
- در موجودی فعلی Railway سرویس مستقلی با نام/هویت Independent Market Intelligence وجود ندارد.
- فقط فهرست و وضعیت و تنظیمات بدون مقادیر متغیرها خوانده شد؛ هیچ سرویس، متغیر، volume، environment یا deployment تغییر نکرد.
- تا ایجاد مخزن و مقصد استقرار مستقل با مجوز جداگانه، این پروژه در حالت Shadow Research باقی می‌ماند و نباید به سرویس‌های ELIA QUANT/ELIA98 متصل یا Deploy شود.



### ۲۰۲۶-۱۲-۲۰ — رجیستری تخصص ابزارها، طبقه‌بندی جفت‌ارز و اتصال غیرمداخله‌گر به شورای مهندسی

- شناسهٔ مؤلفه: `TOOL-SPECIALIZATION-REGISTRY-001`.
- هویت پایهٔ ابزار از پروفایل تخصصی جدا شد؛ هر ابزار می‌تواند چند پروفایل مستقل بر اساس نماد، خانوادهٔ جفت‌ارز، خانواده/افق پژوهش، سشن، رژیم بازار، پنجرهٔ خبر و نوع رویداد داشته باشد.
- شناسهٔ پروفایل به‌صورت محتوایی و پایدار ساخته می‌شود. پروفایل‌ها کپی کد یا حاصل ضرب دکارتی همهٔ ابعاد نیستند؛ چند ابزار می‌توانند برای یک وضعیت رقابت کنند و یک ابزار نیز می‌تواند چند دامنهٔ تخصصی داشته باشد.
- شواهد هر پروفایل به زمینهٔ دقیق مشاهده‌شده متصل است؛ پروفایل عمومی اجازهٔ انتقال عملکرد EURUSD به GBPUSD، لندن به آسیا یا CPI به NFP را نمی‌دهد.
- دفتر شواهد append-only و دارای SHA-256 است. بازپخش عین شواهد idempotent است؛ استفادهٔ مجدد از همان مراجع شواهد با اعداد دستکاری‌شده رد می‌شود. گزارش‌های OOS مستقل جداگانه بررسی می‌شوند و حجم نمونهٔ آن‌ها برای ساختن یک نتیجهٔ مصنوعی با هم جمع نمی‌شود.
- انتخاب‌گر فقط پروفایل‌هایی را برای بررسی پژوهشی واجد شرایط می‌داند که حداقل نمونهٔ مؤثر، خوشه‌های زمانی مستقل، کران پایین امید ریاضی خالص مثبت، هزینه‌های کامل، holdout زمانی، کنترل آزمون‌های متعدد، بازبینی مستقل و منشأ دادهٔ بررسی‌شده داشته باشند. تأییدهای ورودی همچنان caller-attested هستند و به‌تنهایی اثبات علمی یا مجوز عملیاتی نیستند.
- API احراز هویت‌شده در مسیر `/api/research/tools/specializations` برای ثبت/فهرست پروفایل، ثبت/فهرست شواهد و انتخاب تخصصی اضافه شد.
- طبقه‌بندی هم‌پوشان جفت‌ارزهای G10 اضافه شد: G10_MAJOR/G10_CROSS، USD_BASE/USD_QUOTE، EUR_PAIR/GBP_PAIR/JPY_PAIR، COMMODITY_CURRENCY_PAIR و EUROPEAN_CURRENCY_PAIR. نمادهای غیراستاندارد حدس زده نمی‌شوند و می‌توانند برچسب خانوادهٔ سفارشیِ بازبینی‌شده بگیرند.
- طبقه‌بندی سشن لندن/نیویورک/آسیا با IANA timezone و قواعد DST به‌روزرسانی شد؛ این فقط پنجرهٔ ساعت بازار است و تقویم تعطیلات بروکر/بورس نیست.
- خروجی انتخاب تخصصی به گزارش هر افق در مسیر Chief Decision Engineer افزوده شد؛ این انتخاب فقط تشخیصی/پژوهشی است، هیچ سیگنالی را وتو یا صادر نمی‌کند و ابزار را به‌صورت خودکار اجرا یا پارامترهایش را تغییر نمی‌دهد. پروفایل‌های `RISK-EXIT-ENGINE-001` نیز می‌توانند در همین رجیستری ارزیابی شوند، اما هنوز پارامترهای حدضرر/حدسود را تغییر نمی‌دهند.
- فایل‌های اصلی: `app/research/tool_specialization.py`، `app/research/specialization_api.py`، `app/research/currency_pair_taxonomy.py`، `docs/TOOL_SPECIALIZATION_REGISTRY.md` و آزمون‌های متناظر. آزمون یکپارچه ثابت می‌کند انتخاب تخصصی در گزارش شورای مهندسی دیده می‌شود، اما بدون شواهد مستقل خانواده، جهت نهایی همچنان WAIT می‌ماند.
- اصلاح افزایشی موتور ریسک: پارامترهای پژوهشی در خروجی هندسهٔ نامعتبر نیز قابل مشاهده‌اند؛ این اعداد همچنان اعتبارسنجی نشده‌اند.
- Commit کد یکپارچه: `fe94d0da45b3ea93a3861de1ef5cf5c2ac9bc100`. CI شمارهٔ `50619498729` / Run `1742`: **۴۶۲ تست موفق، یک هشدار**؛ compileall، اعتبارسنجی JavaScript داشبورد و هر دو Job تست و source-package موفق شدند.
- PR شمارهٔ ۱۵ همچنان Open و Draft است. هیچ Merge، Deployment، اتصال به ELIA QUANT/ELIA98/YK65 یا اجرای زنده انجام نشد.

### یادداشت شفافیت دربارهٔ شاخهٔ پیش‌فرض

- هنگام افزودن یک فایل آزمون API، یک فراخوانی GitHub برخلاف شاخهٔ درخواستی، همان فایل آزمون را موقتاً در شاخهٔ پیش‌فرض ایجاد کرد. فایل بلافاصله از شاخهٔ پیش‌فرض حذف شد و با مسیر آزمون موجود در شاخهٔ پژوهشی ادغام شد.
- بررسی مجدد GitHub نشان داد فایل موقت در شاخهٔ پیش‌فرض وجود ندارد؛ هیچ فایل runtime یا کد برنامه در شاخهٔ پیش‌فرض تغییر نکرده و هیچ استقرار یا انتشار انجام نشده است. تاریخچهٔ Git شامل commit ایجاد و commit حذف آن فایل آزمون است؛ محتوای نهایی شاخهٔ پیش‌فرض به حالت قبل از آن فایل برگشته است.
