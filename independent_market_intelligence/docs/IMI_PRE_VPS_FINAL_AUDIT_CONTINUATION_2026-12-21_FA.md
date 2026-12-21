# IMI — پیش از VPS: ممیزی ادامه و وضعیت نهایی 2026-12-21

## حدود اجرا
- پروژه: Independent Market Intelligence — Autonomous Quantitative Research Lab (IMI).
- Branch: `independent-market-intelligence/bootstrap`؛ PR #15 همچنان Draft و باز است.
- فقط کارهای قابل انجام بدون VPS انجام شده‌اند؛ هیچ VPS خرید/ایجاد، deploy، merge، اتصال بروکر یا معامله‌ای انجام نشده.
- ELIA QUANT، ELIA98، YK65 و Railway/Render خارج از این دامنه باقی مانده‌اند.

## تغییرات کد/تست جدید در این مرحله
1. `app/research/signal_path_service.py`: evaluator لمس Entry/SL/TP را به SnapshotRegistry تغییرناپذیر متصل می‌کند؛ snapshot اولیه و بعدی باید یکسان از نظر symbol/timeframe/source/license/provider dataset باشند، snapshot بعد از زمان سیگنال باشد و timestamp آینده/ناهمخوان رد شود. نتیجه صرفاً touch-path است؛ fill price، net P/L یا تغییر status سیگنال تولید نمی‌شود.
2. `app/main.py`: مسیر authenticated `GET /api/research/signals/{signal_id}/path-evaluation/{snapshot_id}` افزوده شد؛ 404 برای signal ناموجود، 409 برای provenance/time mismatch، 500 برای integrity failure.
3. `tests/test_signal_path_service.py`: آزمون مسیر موفق، dataset نامطابق، نبود license و snapshot قبل از signal اضافه شد. Timestamp تست به تاریخ تاریخی تغییر کرد تا به ساعت جاری وابسته نباشد.
4. `app/research/weekly_quality_office.py`: گزارش هفتگی تا وقتی حداقل 5 گزارش معتبر در sample وجود نداشته باشد، process strength را اعلام نمی‌کند؛ به‌جای آن محدودیت نمونه و جمع‌آوری شواهد را ثبت می‌کند.
5. `tests/test_weekly_strength_minimum_sample.py`: آزمون defer شدن ادعای strength در نمونه 4 گزارش معتبر اضافه شد.
6. `app/research/independent_review_registry.py` و `app/main.py`: نوع subject برای ثبت reviewer receipt مستقل روی invention assessment اضافه شد؛ این امضای reviewer فقط claim/receipt است و promotion علمی را مجاز نمی‌کند. تست مربوطه اضافه شد.

## وضعیت آزمون CI
- آخرین PR HEAD در بررسی: `2b0fa0908d4e25847bbd4135052fa5ea41b95fd2`.
- GitHub Actions run و commit status برای این HEAD بررسی شد؛ در لحظهٔ ممیزی هیچ run یا status تازه‌ای برنگشت.
- بنابراین تغییرات اخیر هنوز CI سبز و اجراشده ندارند. نتیجهٔ CI قدیمی را نمی‌توان به HEAD جدید تعمیم داد.
- تست‌های جدید و اجرای pytest/compileall/docker build روی محیط واقعی GitHub runner هنوز نیازمند اجرای CI هستند؛ در این گزارش موفقیت تست ادعا نمی‌شود.

## موارد قابل انجام بدون VPS که تکمیل/آماده‌اند
- افزودن کد و آزمون‌های unit-focused برای signal path، weekly evidence threshold و invention-review receipt.
- کد append-only registry، nightly report، weekly quality report، Chief Inbox و charter چهار ارزیاب از قبل در branch وجود دارند.
- CI workflow و source-package workflow در repository تعریف شده‌اند؛ اما run روی آخرین HEAD تأیید نشده.
- قابلیت‌های محافظتی و fail-closed در وضعیت research-only باقی مانده‌اند.

## موانع واقعی و ورودی‌های اپراتور
1. CI روی HEAD جدید باید از GitHub Actions اجرا و نتیجهٔ تمام jobها بررسی شود؛ تا آن زمان status = `UNVERIFIED_LATEST_HEAD`.
2. signal path فقط زمانی داده واقعی می‌گیرد که snapshot معتبر پس از signal، با provider/license/dataset مجاز، در registry ذخیره شده باشد. این data feed هنوز فعال/تأیید نشده است.
3. برای provider، endpoint، license، dataset ID، host allowlist و credentials واقعی باید اپراتور تأمین/تصویب کند؛ هیچ مقدار یا secret حدس زده نمی‌شود.
4. برای independent invention review، reviewer بیرونی و واقعاً مستقل هنوز انتخاب/متصل نشده؛ registry فقط امکان ثبت receipt را فراهم می‌کند.
5. برای nightly/weekly organization reports اجرای runtime زمان‌بندی‌شده و پایداری host 24/7 هنوز بدون VPS یا یک میزبان دائمی تضمین نمی‌شود. تست scheduler/unit و endpoint می‌تواند در CI انجام شود اما اجرای شبانه واقعی نیازمند میزبان.
6. برای scientific/economic validation هنوز dataset untouched holdout، preregistration، replication، power کافی، OOS و هزینه‌های واقعی spread/commission/slippage/swap لازم است. VPS این خلأ علمی را پر نمی‌کند.
7. External AI providerها همچنان `NOT_CONNECTED` هستند؛ نیاز به vendor-approved credentials و gateway/adapter HTTPS با هویت provider/model و allowlist.
8. physical repository isolation از repo مشترک هنوز انجام نشده؛ ابزار موجود در این اجرا repository مستقل ایجاد/import نمی‌کند. جداسازی باید با مقصد مشخص و ابزار/دسترسی مناسب انجام شود.
9. Alpari demo server/account، MT4/MetaEditor/Strategy Tester و specs واقعی هنوز در دسترس نیستند؛ اجرای EA و broker integration تأیید نشده.
10. security red-team، egress restriction، secrets manager، backup/restore و VPS recovery tests باید پس از تعیین زیرساخت و پیش از activation انجام شوند.

## Gate
- `SHADOW_RESEARCH_ONLY`
- signal emission / broker / order routing / trading / automatic promotion = DISABLED
- Merge / deploy / VPS provisioning = NOT AUTHORIZED
- آخرین کد/تست: `2b0fa0908d4e25847bbd4135052fa5ea41b95fd2`
- نتیجه: «تمام کارهای قابل انجام بدون VPS» را نمی‌توان به معنای تکمیل کامل readiness تعبیر کرد؛ CI جدید و ورودی‌های بیرونی/داده‌ای/علمی هنوز blocker هستند. این سند وضعیت را ثبت می‌کند، نه ادعای آمادگی production.


## Follow-up after CI failure — 2026-12-21
- GitHub Actions run 2676 (50783904186) was inspected for PR head 8469f97fdf07ef05821b6224709ea25fffabc228: **930 passed, 4 failed, 1 warning**. Compileall, dashboard JS syntax and dependency install passed; source-package job was skipped because tests failed.
- Root causes isolated: (a) signal and snapshot timestamps were compared as raw strings despite equivalent ISO-8601 UTC forms (Z vs +00:00); (b) license and provider-dataset mismatch used one generic exception text, conflicting with focused tests; (c) a negative-time test fixture had candle chronology later than its declared source timestamp and failed registry validation before exercising the intended service gate.
- Corrective commits on the same research branch: 73e78ba6a703150f9c6dfc82d88d77d92e6e0350 normalizes timestamp comparison to timezone-aware UTC and splits license/dataset errors; 22868b2270fae4464b04dd6c9fb7904f446f9410 corrects the invalid test fixture.
- **CI for corrected HEAD is still not visible/verified.** The previous failed run is diagnostic only; no green status is claimed. Next gate: GitHub Actions must execute against corrected HEAD and all jobs must pass before readiness status changes.
- Project remains SHADOW_RESEARCH_ONLY; no VPS, merge, deployment, provider connection, broker integration or trading is authorized.


## Corrective CI verification and final no-VPS readiness pass — 2026-12-21
- Corrected branch HEAD is `fc190a748be23040d5be70ea5bf823cd15075a0f` (audit update commit).
- GitHub Actions run `50784605068` / run 2679 completed **SUCCESS** against this HEAD. Both jobs succeeded:
  - `test`: dependency installation, Python compileall, dashboard JavaScript syntax and pytest all passed; pytest reports **934 passed, 1 warning in 36.69 seconds**.
  - `source-package`: Docker Compose config validation, runtime Docker image build, clean source archive validation and artifact upload all passed.
- The 4 failing tests from run `50783904186` are resolved in corrected code/test fixtures; this successful fresh run supersedes the earlier failed run for this exact HEAD.
- Docker deployment definition reviewed: non-root UID 10001, read-only container filesystem, dedicated persistent data volume, loopback-only port binding, dropped Linux capabilities, no-new-privileges, PID limit, bounded logs, tmpfs noexec/nosuid and healthcheck. Compose enforces production mode and scheduler defaults. This is configuration-level preparation, not a live-host security audit.
- Environment template reviewed: secrets and approved provider IDs remain blank by default; scan disabled; no credentials were generated or committed. Vendor host allowlists, egress enforcement and real license approval still require external/operator evidence.
- Source-package workflow excludes `.env` secrets, databases, caches and virtualenvs, and requires `.env.example`; latest package workflow passed. CI artifact is available at run 50784605068, artifact retention is GitHub-managed.
- Final state remains **PRE-VPS CODE/CI PREPARATION PASSED; EXTERNAL DATA/REVIEW/ISOLATION/SECURITY READINESS BLOCKED**. Passing tests do not certify forecast performance, licensed vendor use, scientific validity, production security, repository separation, persistent scheduling or broker compatibility.
- No VPS, purchase, merge, deploy, live provider, AI vendor, broker or trading action performed. ELIA QUANT, ELIA98, YK65, Railway and Render remain untouched. PR #15 remains Draft.
