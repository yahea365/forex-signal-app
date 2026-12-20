# AUTONOMOUS / IMI — ممیزی تکمیلی ۲۰۲۶-۱۲-۲۰

## وضعیت مرجع
- پروژه: Independent Market Intelligence — Autonomous Quantitative Research Lab (AUTONOMOUS).
- مخزن میزبانی موقت: `yahea365/forex-signal-app`.
- شاخه: `independent-market-intelligence/bootstrap`.
- PR: #15، باز و Draft؛ ادغام نشده.
- آخرین HEAD کد/تست با CI سبز: `156bd79d1110124777956b2a22356501dc8a30a4`؛ commitهای بعدی فقط مستندات بوده‌اند و کد runtime را تغییر نداده‌اند.
- این پروژه در زیرپوشهٔ مستقل نگهداری می‌شود، اما هنوز از نظر مخزن GitHub جداسازی فیزیکی نشده است.
- هیچ Merge به main، Deploy، اتصال واقعی provider، اتصال broker یا معامله‌ای انجام نشده است.

## اعتبارسنجی CI
- اجرای CI برای commit `945e50889e9aef016f07b116cc129963e7f0905a`: **277 passed, 1 warning**؛ compileall و بررسی syntax داشبورد موفق.
- اجرای CI برای commit مستندات نمونهٔ env یعنی `2e9ae46b9cd90d1b036c080f800455fdbff36a15`: **277 passed, 1 warning** و هر دو job یعنی test و source-package موفق.
- اجرای نهایی پس از اصلاح ارزیاب علمی، روی HEAD کد/تست `df42439f2d0582163c23ab8cd937b6b507b5925d`:
  - compileall موفق.
  - بررسی syntax جاوااسکریپت داشبورد موفق.
  - pytest: **278 passed, 1 warning**.
  - job تست موفق.
  - job ساخت بستهٔ source-package موفق.
  - workflow run: `50597639951`.
- هشدارهای CI شامل deprecation در ابزارهای runner/Starlette است؛ هیچ تستی ناموفق نبود.

## اصلاح واقعی: Scheduler
### نقص شناسایی‌شده
- مقدار پیش‌فرض `IMI_ENABLE_SCHEDULER` در config با نمونهٔ env و Scheduler ناسازگار بود.
- ساعت، دقیقه و timezone پیکربندی‌شده به‌طور کامل مصرف نمی‌شدند.

### اصلاحات اعمال‌شده
- Scheduler تنظیمات را هنگام startup و پس از بارگذاری env می‌خواند.
- زمان‌بندی از `IMI_AUDIT_HOUR`، `IMI_AUDIT_MINUTE` و `IMI_TIMEZONE` استفاده می‌کند.
- ساعت/دقیقه خارج از محدوده، مقدار غیرعددی و timezone ناشناخته با خطای روشن رد می‌شوند.
- Scheduler فقط با opt-in صریح `IMI_ENABLE_SCHEDULER=true` یا مقادیر معادل فعال می‌شود.
- مقدار پیش‌فرض تنظیمات خاموش است.
- تست‌ها خاموشی پیش‌فرض، ساعت و منطقه زمانی سفارشی، مقادیر نامعتبر، timezone ناشناخته، idempotency و shutdown را پوشش می‌دهند.
- نمونهٔ env اکنون سه مقدار زمان‌بندی را صریحاً نشان می‌دهد.

### Commitهای Scheduler
- `0b983aefae3cf868b4a427803c72b92fbe4b1e71`: پیاده‌سازی زمان‌بندی قابل تنظیم.
- `330659a70683afb8445f97f220c18af5d1e90491`: پیش‌فرض خاموش.
- `945e50889e9aef016f07b116cc129963e7f0905a`: تست‌های Scheduler.
- `2e9ae46b9cd90d1b036c080f800455fdbff36a15`: مستندات env.
- `1e1f749caad3e8a277564cf39ade7d74d5a77226`: اعتبارسنجی IANA timezone.
- `c29ef03b67426f143406786ff2a70a26004fa714`: تست timezone ناشناخته.

## اصلاح واقعی: جلوگیری از تأیید ریاضی بر پایهٔ ادعای درخواست‌دهنده
### نقص شناسایی‌شده
- ارزیاب علمی قبلاً می‌توانست gate ریاضی را با یک map دلخواه از مقادیر boolean که caller ارسال کرده بود، PASS کند.
- هش SHA-256 فقط هویت/یکپارچگی متن روش را تثبیت می‌کند؛ صحت فرمول یا استدلال ریاضی را اثبات نمی‌کند.

### اصلاحات اعمال‌شده
- ادعاهای `mathematical_checks` فقط به‌عنوان declaration ثبت می‌شوند.
- تا وقتی verifier ریاضی مورد اعتماد در سمت سرور ثبت نشده باشد، gate ریاضی همیشه BLOCKED می‌ماند.
- جزئیات خروجی صریحاً `mathematical_verifier=NOT_CONFIGURED` و `mathematical_claims_independently_verified=false` را گزارش می‌کنند.
- محدودیت‌های ارزیاب اصلاح شد: HAC/cluster و circular block bootstrap فقط screening پژوهشی‌اند؛ کنترل کامل familywise در سطح تمام روش‌ها هنوز نیازمند assessment خانوادهٔ چندآزمونی ثبت‌شده است.
- تست جدید تضمین می‌کند حتی ادعای دلخواه caller با مقدار true نمی‌تواند gate ریاضی را عبور دهد.

### Commitهای اصلاح ریاضی
- `ee08491bfb6dfc6011f86a2161d8d9cb1a663106`: gate ریاضی بدون verifier مورد اعتماد مسدود می‌ماند.
- `df42439f2d0582163c23ab8cd937b6b507b5925d`: تست‌های ضد دور زدن gate ریاضی.

## گام‌های بعدی — ترتیب اجباری
1. ساخت verifier ریاضی سمت سرور با شناسه و نسخهٔ ثابت، تست‌های deterministic، قرارداد ورودی/خروجی و audit trail؛ تا آن زمان gate ریاضی BLOCKED باقی بماند.
2. اتصال assessment چندآزمونی ثبت‌شده به scientific assessment؛ هیچ PASS آماری confirmatory بدون complete family assessment و کنترل multiplicity پذیرفته نشود.
3. تکمیل ممیزی temporal leakage: purge gap واقعی، حدود train/test، و اثبات سازگاری protocol با timestampهای داده؛ flag ارسالی caller به‌تنهایی مدرک کافی نیست.
4. بررسی امنیتی API و تمام routeها: احراز هویت production، 401/422/403/409/502/503، عدم افشای secrets و عدم side-effect معاملاتی.
5. تکمیل قراردادهای immutable برای artifact، preregistration، market snapshot و context evidence؛ بازبینی replay، تغییرناپذیری و زنجیرهٔ provenance.
6. اجرای ممیزی leakage، look-ahead، survivorship، selection bias، overfit، regime drift، وابستگی زمانی، هزینه‌ها و assumptions اجرایی.
7. provider واقعی فقط پس از تعیین vendor، مجوز استفاده، شناسه dataset و اعتبارنامهٔ مستقل؛ تا آن زمان feed خاموش بماند.
8. جداسازی فیزیکی GitHub: ساخت مخزن مستقل AUTONOMOUS و انتقال فقط فایل‌های همین پروژه همراه با audit trail و اجرای CI مجدد. اتصال GitHub فعلی ابزار ساخت repository جدید ارائه نمی‌دهد؛ بنابراین این گام هنوز از همین اتصال قابل اجرا نیست.
9. متخصصان بیرونی AI و زیرساخت محاسباتی فقط پس از تعریف قرارداد، مجوزها، امنیت، budget و approval جداگانه.
10. Workspace کامل و staging فقط پس از جداسازی مخزن، ممیزی امنیتی و اجازهٔ صریح؛ live trading و promotion همچنان ممنوع.

## موانع قطعی و مرزهای ایمنی
- هیچ داده یا قیمت مصنوعی برای تکمیل feed ساخته نشود؛ نبود داده یعنی WAIT/NO_DATA.
- هیچ روش یا خروجی پژوهشی صرفاً به‌دلیل وجود کد، اثبات‌شده یا سودآور معرفی نشود.
- نقش‌های فعلی specialist عمدتاً rule-based هستند؛ به‌عنوان agentهای مستقل AI معرفی نشوند.
- تنظیم provider و license reference، اثبات مستقل قرارداد یا اصالت vendor نیست.
- هیچ دسترسی، تغییر کد، تنظیمات، داده یا سرویس در ELIA QUANT، ELIA98 یا YK65 انجام نشود.
- Merge، Deploy، broker، order routing، live signals و real-money execution بدون مجوز جداگانه ممنوع‌اند.

## تعریف تکمیل
پروژه تا زمان ایجاد مخزن مستقل، اتصال providerهای دارای مجوز، شواهد قابل بازتولید، verifierهای معتبر، متخصصان و ابزارهای واقعی، Workspace کامل، CI سبز روی مخزن مستقل، ممیزی علمی/امنیتی مستقل و readiness مستند، تکمیل‌شده محسوب نمی‌شود.


## ادامهٔ ممیزی — امنیت پیش‌فرض و purge gap قابل اندازه‌گیری
### امنیت محیط اجرا
- مقدار پیش‌فرض `IMI_ENV` در برنامه، Settings و readiness به `production` تغییر کرد.
- در production، نبود توکن API به 401 منتهی می‌شود؛ bypass فقط با تنظیم صریح `IMI_ENV=development` و بدون توکن فعال است.
- نمونهٔ env اکنون با `IMI_ENV=production` شروع می‌شود و فقط برای توسعهٔ محلی مورد اعتماد باید دستی به development تغییر کند.
- تست‌های مستقل production 401، bypass توسعهٔ صریح، default readiness و import برنامه بدون متغیر IMI_ENV اضافه شدند.
- `tests/conftest.py` فقط محیط تست را صریحاً development می‌کند؛ این تنظیم وارد runtime یا بستهٔ استقرار نمی‌شود.

### Temporal OOS / purge gap
- قرارداد preregistration اکنون `purge_gap` را به عدد صحیح مثبت از bars/candles/observations محدود می‌کند؛ مقادیر صفر و متن آزاد رد می‌شوند.
- evaluator تعداد واقعی timestampهای بین `train_end` و `test_start` را می‌شمارد و با مقدار ثبت‌شده مقایسه می‌کند.
- فیلد caller-supplied مانند `purged=true` به‌تنهایی دیگر کافی نیست.
- این کنترل، بررسی ساختاری timeline است؛ به‌تنهایی اثبات نمی‌کند که feature engineering، label construction یا کل فرآیند fit هیچ نوع leakage نداشته‌اند.

### Commitهای این بخش
- `3883e1e3078429e0aa6a0162c9dea6e4aa942fe3`: محاسبهٔ purge gap از timestampها.
- `d6358e8e85f7cd46ae4c439533d518fefef6c2e4`: اصلاح parser.
- `7b6bcb514190709b1585c9941cf5e7a0d1a30145`: تست temporal purge gap.
- `3f292090fb20d2d71d5e36cea90e0f2854169fc8`: اعتبارسنجی purge gap در preregistration.
- `d1b1b924c24b958694ee336215efb90d65130aa5`: تست مقادیر purge نامعتبر.
- `046d34fc7424a1988b293e7a3ba926fe2ec0b8ff`: assertion برای شمارش واقعی gap.
- `4ee7cb18319b25c1e6c688025f597256111ba204`: پیش‌فرض production در main.
- `7b63ce92a8eec4a30d744598776febb1aeba6585`: پیش‌فرض production در Settings.
- `00b44199f7d5fcb56a949b526d48088c315bf668`: readiness با پیش‌فرض production.
- `fd7e0a59532006cf1b528873dc52f756aae8e691`: محیط development فقط در test harness.
- `8e9e29b55d1624df5fb45dae88b6e72014601bfb`: تست‌های امنیت پیش‌فرض.
- `b15541245fc539f0643116834f9acc4ec86f683f`: env example امن.
- `e59396634c08c0573a42b59064b1ffacf85d58e1`: مستندات امنیت پیش‌فرض.
- `156bd79d1110124777956b2a22356501dc8a30a4`: تست import برنامه بدون IMI_ENV.
- `d9b1be336de365f5f1c8411d0fe966ca5559bb16`: مستندات نهایی purge/security.

### CI تأییدشده
- روی کد/تست `156bd79d1110124777956b2a22356501dc8a30a4`، run `50598275846`:
  - **285 passed, 1 warning**.
  - compileall موفق.
  - بررسی syntax جاوااسکریپت موفق.
  - job تست موفق.
  - job source-package موفق.
- commit مستندات README یعنی `d9b1be336de365f5f1c8411d0fe966ca5559bb16` نیز در run `50598384646` با **285 passed, 1 warning** و هر دو job موفق اعتبارسنجی شد؛ این تغییر مستنداتی بود و کد runtime نسبت به commit تست‌شده تغییر نکرد.

## وضعیت بعدی
1. اجرای CI روی README commit فعلی را تا موفقیت هر دو job دنبال کن.
2. verifier ریاضی server-side واقعی بساز؛ تا آن زمان gate ریاضی blocked باقی بماند.
3. multiplicity family assessment را به scientific assessment متصل کن؛ خروجی confirmatory بدون ثبت کامل خانواده و اصلاح چندآزمونی مجاز نیست.
4. purge-gap timestamp check را به بازبینی واقعی feature/label pipeline و training code گسترش بده؛ این کنترل ساختاری به‌تنهایی کافی نیست.
5. ممیزی کامل امنیتی و replay/provenance را ادامه بده.
6. providerهای واقعی، اخبار و macro فقط با vendor، license و credential تأییدشده.
7. مخزن مستقل AUTONOMOUS هنوز باید ساخته و فقط فایل‌های همین پروژه به آن منتقل شوند؛ ابزار GitHub متصل امکان ساخت repository ندارد.
8. هیچ merge، deploy، broker، live signal یا real-money trading انجام نشود؛ پروژه همچنان Shadow Research Only است.


## 2026-12-20 — first restricted server-side mathematical verifier implemented

### Implemented
- New module `app/research/mathematical_verifier.py`, verifier ID `imi-restricted-math-verifier`, version `1.0.0`, proof contract `imi-math-proof-v1`.
- First allowlisted theorem: `log-return-telescoping-v1`. The verifier requires an exact canonical method definition and matching SHA-256. It validates finite positive prices and aligned finite log-return values, recomputes each log difference and the telescoping endpoint identity using fixed tolerance `1e-10`.
- No caller-supplied tolerance, theorem name outside the allowlist, or boolean proof assertion can produce PASS. Unsupported methods remain BLOCKED.
- Added append-only `MathematicalVerificationRegistry` with immutable receipt IDs, SHA-256 receipts, update/delete triggers and integrity-checked retrieval.
- Integrated verifier output into the five-gate evaluator. Registered assessments bind the method ID and digest to the frozen preregistration. Both assessment APIs persist successful and failed verification receipts.
- Added authenticated `GET /api/research/math-verifier` manifest and `GET /api/research/math-verification-receipts` audit retrieval endpoints.
- Tests added for theorem success, deterministic output, tampered claims, invalid domains, method/preregistration mismatch, unsupported method, ledger append-only behavior, tamper detection and API audit integration.

### Scientific limitation
This is deliberately a restricted deterministic identity verifier, **not** a general symbolic theorem prover. It verifies only the exact server-allowlisted log-return identity and its supplied numeric witness. It does not establish that a forecasting method is predictive, statistically valid, profitable, causal, or leakage-free. All other methods remain mathematically BLOCKED until a corresponding independently reviewed verifier contract is added. A mathematical gate PASS alone never authorizes promotion, signals or trading.

### Next required work
1. Poll CI for the verifier and API integration; fix every failure and confirm source-package job.
2. Connect a complete immutable multiplicity-family assessment to the scientific assessment. The current multiplicity endpoint is a separate research screen; it is not yet a mandatory dependency of the five-gate assessment.
3. Continue the feature/label/train pipeline leakage audit and security/provenance checks.
4. Keep external data, repository migration, specialist services and staging behind their explicit approval prerequisites.


## 2026-12-20 — Multiplicity assessment integrated into the scientific statistical gate

### Frozen family binding
- Scientific preregistration now requires the family preregistration ID and SHA-256, correction method, and primary hypothesis ID. API creation verifies that the referenced immutable family exists and matches the scientific preregistration alpha and correction method.
- The family itself remains a separately registered complete list of hypothesis IDs and a frozen selection protocol.

### Evidence-derived candidate p-values
- The registered scientific assessment endpoint now has a preliminary mode (omit `multiplicity_assessment_id`). It records the preregistered candidate's raw one-sided p-value, method identity, family identity and primary hypothesis identity. It intentionally cannot pass the statistical gate without the family assessment.
- The multiplicity-family assessment endpoint now requires each candidate to reference a stored scientific assessment. It checks the artifact SHA-256, server-computed raw p-value, and that mathematical, data, temporal and net-economic gates passed. Candidate records must be bound to the exact same frozen family and primary hypothesis.
- Scientific assessment records are now append-only and content-addressed. Reads verify the stored digest and indexed metadata. Existing records are migrated to canonical JSON before their digest is backfilled.
- The final registered scientific assessment requires a stored multiplicity assessment ID. It verifies the complete family, frozen family digest, correction method, alpha, primary hypothesis, evidence digest, server-computed raw p-value and family-adjusted p-value.
- The unregistered direct assessment route explicitly discards any caller-supplied multiplicity receipt. A caller cannot pass a fabricated family assessment through request JSON.
- One-sided normal p-values are computed using `0.5 * erfc(z / sqrt(2))`, avoiding loss of tail precision from subtracting a CDF from one.

### Tests and CI
- Added coverage for stored-assessment candidate requirements, p-value/evidence binding, family identity binding, pre-multiplicity candidate assessment, caller-forged receipt rejection, immutable scientific assessment storage and tamper detection.
- Latest code/test commit: `65b0e35bb155a4f2ee6e16d66dbe7dd40a90aa15`.
- CI run `50600032861`: **300 passed, 1 warning**; Python compileall, dashboard JavaScript syntax, test job and source-package job all succeeded.

### Remaining limitations and next work
1. The multiplicity gate is a research screen, not proof of vendor authenticity or independent study conduct. External independent review remains mandatory.
2. Expand the restricted mathematical verifier only through individually specified, reviewed theorem contracts; unsupported methods remain blocked.
3. Audit feature generation, label construction, training boundaries, look-ahead and survivorship leakage end-to-end.
4. Continue API route/error-code, authorization, immutable provenance and replay audits.
5. Keep real providers disabled until vendor, credentials, dataset identity and licence are verified.
6. Maintain no merge, deploy, broker, signal emission or real-money execution.


## 2026-12-20 — End-to-end structural feature/label temporal boundary checks

### Supervised feature and target construction
- The supervised dataset builder uses only the prior lookback returns for features at each origin; the label is the sum of the next horizon returns starting at that origin.
- The train/validation/test partition now calculates the final training target-end origin, first validation origin, final validation target-end origin and first test origin. It raises if target intervals overlap. It reports both observed purge gaps.
- Input validation now rejects booleans masquerading as integer parameters or numeric return observations.
- Added causal mutation tests: changes strictly after a sample's target horizon do not alter its features or target; changes inside the target horizon do not alter the pre-origin feature vector.

### Walk-forward trade/label boundaries
- Walk-forward parameter fitting uses only candles before each fold's train_end. Training trades are constrained by end - hold_bars, so their latest possible label exit is before the first OOS signal origin.
- Each fold now records latest possible training signal origin, latest training label-end index, first OOS signal origin, first OOS entry index and purge-gap observations.
- Runtime checks reject a fold if the latest possible training label overlaps the OOS signal or if the purge gap is shorter than the holding horizon.
- Tests assert every fold's boundary receipt is verified and non-overlapping.

### CI
- Code/test commit: 7be6abf9d9fab5ef3ef148f66c2a9271144e764f.
- Run 50600320094: **305 passed, 1 warning**; compileall, dashboard JavaScript syntax, test and source-package jobs succeeded.

### Remaining leakage review
1. The checks cover the currently inspected supervised and walk-forward paths only; all future feature/label builders must implement the same explicit contract.
2. The legacy walk-forward parameter_candidates input is not yet cryptographically bound to an immutable scientific preregistration. Selection after observing OOS results must remain prohibited and needs an explicit API/registry binding.
3. Continue auditing label definitions, snapshot revisions, data-vintage availability, survivorship, regime-based selection and repeated-look adaptation.
4. This structural audit is not an independent external proof of no leakage.


## 2026-12-20 — API authorization inventory and signal mutation shutdown

### Route authorization
- Audited all 51 FastAPI route declarations in app/main.py.
- Only `GET /health` and `GET /` dashboard are unauthenticated. All remaining API routes invoke `authorize(authorization)`.
- Added an AST regression test requiring authorization on every API route except the explicit health/dashboard allowlist.

### Signal mutation controls
- `POST /api/signals` now returns HTTP 403 after authentication; the SignalStore.add method is never invoked.
- `PATCH /api/signals/{signal_id}/status` now returns HTTP 403; historical signal records remain list/read-only.
- Added tests asserting both endpoints are disabled and the signal store is not called. Replaced the legacy WAIT-signal persistence test.

### CI
- Code/test commit: `6c2a7fcb1cca0432f134ac23c3a808a85a1b1cac`.
- Run `50600604633`: **307 passed, 1 warning**; Python compileall, dashboard JavaScript syntax, test and source-package jobs all succeeded.

### Remaining API/security review
1. Continue auditing all request schemas and boundary conditions, including 401/403/409/422/502/503 paths.
2. Review provider error redaction, request size limits, rate limits, CORS/host policy and secret exposure.
3. Continue append-only registry migration and replay/tamper tests.
4. No provider, deployment, broker, signal emission or real-money execution.


## 2026-12-20 — Request size and API mutation hardening

- Added `RequestSizeLimitMiddleware`, a pure ASGI body limiter set to 64 MiB. It checks declared Content-Length early and counts actual streamed bytes to prevent bypass with missing/incorrect length headers.
- Invalid/negative Content-Length returns 400; bodies over the limit return 413. Added tests for both early declared-size rejection and streamed-body enforcement.
- Static AST route authorization test permits only `GET /health` and `GET /` without bearer authorization; all other route declarations must call the shared guard.
- Signal creation and status mutation routes return 403 and do not call the SignalStore. Historical signal reads remain available.
- Latest code/test commit: `836157325b4bbe75bc6908c17afe308b41b1e04c`.
- CI run `50600801951`: **310 passed, 1 warning**; compileall, dashboard JS syntax, test and source-package jobs all succeeded.

### Infrastructure security still outstanding
- No application-level rate limiter is present; enforce request rate limits at the reverse proxy/edge before staging.
- TLS termination, host allowlisting and deployment-specific CORS policy must be explicitly configured at the deployment boundary.
- Operator-configured provider URLs are HTTPS-only and redirects are disabled, but the connector does not pin provider DNS/IP; vendor host/network allowlisting remains an infrastructure responsibility.
- No public staging, production deployment, external provider credential or broker execution is enabled.

## Provider transport security follow-up — 2026-12-20

- Market-data provider URL parsing now validates the HTTPS hostname/authority and rejects embedded user/password credentials, query strings, fragments and malformed ports. The owned HTTP client disables automatic redirects.
- NEWS/MACRO context-provider URL parsing now applies the same authority checks and disables redirects on its owned HTTP client.
- Regression tests cover malformed URL forms. An initial context-provider security test failed due solely to a missing test import (provider_config); the import was added in commit 5ff8f1f8657d4f0316b74466bd46ab26ee0729e0.
- Verified corrected code/test commit: 5ff8f1f8657d4f0316b74466bd46ab26ee0729e0.
- Push workflow 50601144568: 316 passed, 1 warning; test and source-package jobs succeeded. PR workflow 50601148834: test and source-package jobs also succeeded.
- Earlier failed runs 50601030627 and 50601033088 checked out the test commit before the missing import correction; they are superseded by the successful runs above.
- This validates software URL-contract behavior only. It does not configure a vendor, authenticate provider ownership, verify commercial licences, pin DNS/IP, or establish that a provider is safe/approved. No feed is enabled by default.
- Continue with immutable context-evidence replay/provenance and remaining API/security audits. Repository isolation, independent scientific review and external vendor approval remain mandatory. No merge, deploy, broker, signal emission or real-money execution.

## Context-evidence ledger integrity audit — 2026-12-20

- Added SQLite BEFORE UPDATE and BEFORE DELETE triggers to the context evidence receipt table.
- Append validates the receipt's canonical SHA-256 identity before inserting. Exact replay returns idempotently; same digest with changed content raises ContextEvidenceConflict.
- Retrieval recomputes the canonical evidence identity and checks the row key. List now calls the verified retrieval path for every item rather than returning raw JSON.
- Context-evidence list API now redacts internal ledger-integrity exceptions as a generic HTTP 500.
- Added tests for forged digest rejection, conflict behavior, update/delete denial, tampered get/list detection and API error redaction.
- Initial CI runs on intermediate commits failed on two test-contract mismatches: changed-content conflict was being rejected as a digest mismatch before duplicate lookup, and a tamper test did not remove the immutable trigger before simulating out-of-band tampering. Code/test corrections are in commits 02ac7780e7c2fce779b127529cac045f5ff7a0f7 and 7928e39ba4f494709e7337ecf8f5b97c6566f2ec.
- Latest corrected push CI run 50601580312: **319 passed, 1 warning**; test and source-package jobs succeeded.
- A separate PR CI run on the corrected latest head is still required. This ledger is append-only within SQLite's application contract, not tamper-proof against privileged database replacement or a compromised host.
- No live provider, merge, deployment, signal emission, broker or trading execution. Vendor authenticity/licensing, repository isolation and independent scientific review remain outstanding.

## Legacy confirmatory p-value injection and adaptive-grid audit — 2026-12-20

- Found that POST /api/research/studies/{study_id}/assess accepted caller-entered p-values and wrote an assessment without linking those values to stored scientific evidence.
- Disabled the legacy assessment endpoint with HTTP 403; it no longer calls the registry. Legacy walk-forward endpoints now reject confirmatory-study IDs with HTTP 422 because the adaptive parameter-generation grid is not frozen and bound to the study preregistration.
- Study preregistration remains for recordkeeping only and explicitly reports assessment_api_enabled=false and the evidence-binding blocker.
- Added tests proving caller-entered p-values cannot create a study assessment, the assessment count remains zero, and adaptive-grid confirmatory linkage is blocked.
- Corrected code/test head: 2686d2188836aae0505c11aaeae09f4edd0eabb7. CI run 50602242694: **320 passed, 1 warning**; test and source-package jobs succeeded.
- The proper supported route remains the stored-evidence scientific assessment + complete frozen multiplicity family workflow. The legacy study route is not confirmatory and must not be used to claim statistical significance.
- Remaining work: implement a fully frozen parameter-grid contract for any future confirmatory walk-forward comparison; bind every tested candidate and selection rule to the immutable preregistration and verify on the server. No method promotion, signal emission, deployment or trading.

## Legacy study ledger mutation controls — 2026-12-20

- Added SQLite update/delete rejection triggers for both study_preregistrations and study_assessments. The legacy study assessment API remains disabled for caller-entered p-values; adaptive walk-forward confirmatory linkage remains blocked until a frozen parameter-grid contract exists.
- Added regression tests verifying that neither preregistration nor assessment rows can be updated or deleted through ordinary SQL operations.
- Test commit 64824263d0d98f6716ea8b9a6ad5b6758a942509; CI run 50602556703: **321 passed, 1 warning**, test and source-package jobs succeeded.
- This is local SQLite immutability, not external tamper-proof storage. No confirmatory inference is enabled through the legacy study API.


### ممیزی بستهٔ منبع و حفظ فایل تنظیمات نمونه — ۲۰۲۶-۱۲-۲۰

- در گردش‌کار ساخت بسته مشخص شد الگوی حذف عمومی `*/.env.*` فایل غیرمحرمانهٔ `.env.example` را نیز از آرشیو حذف می‌کرد.
- بسته‌بندی به فهرست صریح فایل‌های مجاز تغییر کرد: `.env.example` حفظ می‌شود؛ فایل‌های واقعی `.env` و سایر فایل‌های محیطی، پایگاه‌های داده SQLite و فایل‌های WAL/SHM، محیط مجازی و cacheها حذف می‌شوند.
- گردش‌کار پس از ساخت ZIP، حضور `.env.example` و نبود فایل‌های محرمانه/اجرایی را در خود آرشیو کنترل می‌کند.
- Commit اصلاح گردش‌کار: `9be8be612418254112d844cacde050769aa28d89`؛ CI شمارهٔ `50608258779`: **۳۷۲ تست موفق، یک هشدار** و هر دو Job تست و source-package موفق.
- آرشیو شامل ۱۳۹ فایل منبع امن بود و با موفقیت بارگذاری شد؛ Artifact ID: `17358378303`.
- این تغییر فقط در گردش‌کار بسته‌بندی بود؛ هیچ فایل runtime، هیچ کد ELIA QUANT/ELIA98/YK65 و هیچ سرویس Railway/Render تغییر نکرد.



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


## ایستگاه تأییدشدهٔ ادامه — ۲۰۲۶-۱۲-۲۱

### وضعیت زندهٔ GitHub و CI
- PR #15 دوباره از GitHub خوانده شد: باز، Draft، ادغام‌نشده؛ HEAD فعلی `3602a67b7ccc48e450fb72c415a09d9eae1bf088`.
- اجرای GitHub Actions با شناسهٔ `50674592123` دقیقاً روی همین HEAD، با نتیجهٔ `success` خاتمه یافته است.
- job تست: موفق؛ گزارش لاگ pytest برابر **795 passed, 1 warning in 50.04s** است. کامپایل Python و بررسی syntax داشبورد نیز در workflow موفق بوده‌اند.
- job بسته‌بندی منبع: موفق؛ آرشیو پاک منبع ساخته و بررسی شده است.
- هشدار واحد تست، هشدار deprecation ابزار/runner است؛ شکست تست گزارش نشده است.
- این نتیجه فقط رفتار نرم‌افزاری و بسته‌بندی را تأیید می‌کند؛ اعتبار پیش‌بینی، کیفیت دادهٔ زنده، مجوز vendor، کالیبراسیون، امنیت شبکه و سودآوری را تأیید نمی‌کند.

### قابلیت‌های UI که در HEAD فعلی ثبت شده‌اند
- داشبورد سه صفحهٔ قابل پیمایش دارد: فضای کاری پژوهش، تاریخچهٔ خودمختار/Inbox و دفتر گزارش‌ها.
- کارت‌های سیگنال فقط رکوردهای ذخیره‌شده را نمایش می‌دهند؛ تولید سیگنال مصنوعی یا قیمت ساختگی انجام نمی‌شود.
- گزارش‌های شبانه در آرشیو جداگانه نگهداری می‌شوند؛ API تاریخچهٔ گزارش فقط خواندنی است. تولید گزارش هفتگی از اقدام مجاز و صریح کاربر انجام می‌شود.
- این قابلیت‌ها به معنی فعال بودن صدور سیگنال، معامله، اتصال بروکر یا ارتقای خودکار نیستند.

### تصمیم ایمنی و گام بعد
- PR همچنان Draft می‌ماند؛ هیچ Merge یا Deploy انجام نمی‌شود.
- مخزن هنوز از نظر فیزیکی مستقل نشده است و هیچ پروژهٔ Railway اختصاصی IMI ایجاد نشده است.
- گام بعدی توسعه باید ممیزی امنیتی/قراردادی روی ورودی‌های API و ثبت شواهد انجام شود؛ به‌ویژه بررسی اینکه fingerprint و ارجاع‌های evidence واقعاً از registry سمت سرور resolve می‌شوند و با payload دلخواه caller قابل جعل نیستند.
- ELIA QUANT، ELIA98 و YK65 خارج از دامنه و دست‌نخورده باقی می‌مانند.
