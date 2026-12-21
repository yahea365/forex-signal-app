# پیاده‌سازی مرحله‌ای خانواده پنجم هوش مصنوعی مستقل — ۰۰۱

تاریخ: ۲۰۲۶-۱۲-۲۱  
شاخه: `independent-market-intelligence/bootstrap`  
وضعیت: `PARTIAL_IMPLEMENTATION — SHADOW_RESEARCH_ONLY`

## آنچه اکنون در کد اضافه شده است

- خانواده مستقل با شناسه `FAMILY-INDEPENDENT-AI-001` در مسیر API مستقل `/api/research/independent-ai`.
- چهار scope مستقل:
  - `AI-SCOPE-SCALP-001`
  - `AI-SCOPE-SWING-001`
  - `AI-SCOPE-MULTI-DAY-001`
  - `AI-SCOPE-TURNING-POINT-001`
- قرارداد ورودی سخت‌گیرانه برای نامزد: شناسه scope، نماد، جهت، افق، زمان اعتبار، snapshot و checksum، lineage داده، مشخصات provider/model/version و digest پرامپت، thesis، شواهد و شواهد مخالف، فرضیه ورود/ابطال/هدف، هزینه‌های spread/commission/slippage/swap و وضعیت عدم‌قطعیت.
- ثبت نامزد فقط در صورت وجود provider در allowlist اپراتور؛ allowlist به‌تنهایی اتصال واقعی provider را اثبات نمی‌کند.
- اتصال نامزد به snapshot ذخیره‌شده و بررسی checksum و نماد از طریق `SnapshotRegistry`. بنابراین این خانواده فعلاً از snapshot مشترک استفاده می‌کند و استقلال داده‌ای آن ادعا نمی‌شود.
- دو دفتر SQLite مستقل و append-only برای نامزدها و رأی‌های مدیر ارشد؛ triggerهای پایگاه داده از update/delete جلوگیری می‌کنند.
- رأی‌های مدیر ارشد محدود به `ACCEPT_SHADOW`, `REJECT`, `RETURN_FOR_REVISION`, `HOLD_INSUFFICIENT_EVIDENCE`, `CONFLICT_REVIEW`, `ABSTAIN`.
- ثبت رأی و مشاهده inbox در production علاوه بر `IMI_API_TOKEN` به راز جداگانه `IMI_CHIEF_REVIEW_TOKEN` (از طریق هدر `X-IMI-Chief-Token`) نیاز دارند. شناسه reviewer نیز باید `CHIEF-DECISION-ENGINEER-001` باشد. این یک کنترل bearer-token است، نه احراز هویت سازمانی/کاربرمحور، امضای رمزنگاری‌شده یا سامانه مدیریت کلید؛ توکن‌ها باید جدا، تصادفی و محرمانه تنظیم شوند.
- `ACCEPT_SHADOW` صرفاً پذیرش برای مشاهده و ارزیابی سایه‌ای است و هیچ‌یک از پنج gate علمی را اعطا نمی‌کند.
- اگر عدم‌قطعیت `UNCALIBRATED` باشد، مقدار عددی و calibration receipt باید null باشند؛ برآورد عددی فقط با وضعیت `CALIBRATED` و شناسه receipt پذیرفته می‌شود. اعتبار واقعی receipt باید در مرحله بعد به رجیستری کالیبراسیون متصل شود.
- هیچ اتصال provider، فراخوانی مدل، ارسال سیگنال، broker، order routing، اجرای معامله یا promotion خودکار اضافه نشده است.

## APIهای افزوده‌شده

- `GET /api/research/independent-ai/manifest`
- `POST /api/research/independent-ai/candidates`
- `GET /api/research/independent-ai/candidates`
- `GET /api/research/independent-ai/chief/inbox` (authenticated pull inbox addressed to `CHIEF-DECISION-ENGINEER-001`; requires general `Authorization: Bearer ...` plus separate `X-IMI-Chief-Token` in production)
- `POST /api/research/independent-ai/candidates/{candidate_id}/chief-review`
- `GET /api/research/independent-ai/candidates/{candidate_id}/chief-reviews`

همه مسیرها از کنترل دسترسی IMI استفاده می‌کنند. در محیط production، توکن معتبر و حداقل ۳۲ کاراکتری لازم است.

## آزمون‌های افزوده‌شده

فایل `tests/test_independent_ai_family.py` موارد زیر را پوشش می‌دهد:
- قرارداد نامزد و رد confidence عددی بدون کالیبراسیون؛
- رد provider تأییدنشده و mismatch افق/scope؛
- idempotent replay و append-only بودن هر دو ledger؛
- manifest چهار scope، inbox مدیر ارشد و workflow رأی مدیر ارشد؛
- رد شناسه reviewer غیر از مدیر ارشد و رد inbox بدون credential اختصاصی Chief در production؛
- fail-closed بودن submission وقتی هیچ provider در allowlist نیست.

## مواردی که هنوز پیاده‌سازی یا اثبات نشده‌اند

1. اتصال واقعی AI خارجی و تأیید توانایی/نسخه مدل‌ها.
2. استقلال داده‌ای/محاسباتی در برابر چهار خانواده؛ اکنون snapshot مشترک است.
3. ثبت provenance کامل dependency graph و آزمون سنجش استقلال مدل/داده.
4. اتصال calibration receipt به رجیستری معتبر و کنترل اعتبار آن.
5. اتصال رأی مدیر ارشد به final scientific chain و پنج gate؛ رأی فعلی فقط تصمیم shadow است.
6. اجرای blind/adversarial review و آزمون incremental value با OOS هم‌زمان و هزینه‌های یکسان.
7. تست‌های امنیتی، احراز هویت نقش مدیر ارشد با هویت رمزنگاری‌شده و کنترل نرخ/حجم اختصاصی.
8. CI نهایی روی commit `af700b14948d0e2970ab7f1bc9090ee038570a99` با run شماره `2561` و شناسه `50765169731` موفق شد: `833 passed, 0 failures, 0 errors, 0 skipped` در ۴۹٫۱۱ ثانیه. `compileall`، بررسی syntax داشبورد، Docker Compose، build تصویر runtime و ساخت/اعتبارسنجی آرشیو منبع نیز موفق بودند. این CI شامل آزمون inbox، رد credential مفقود، رد credential یکسان با API token، و پذیرش credential مجزای Chief است.

## مرزهای عملیاتی

`SHADOW_RESEARCH_ONLY` پابرجاست. `signal_emission=DISABLED`، `broker_and_order_routing=DISABLED`، `automatic_promotion=FORBIDDEN` و `trading=DISABLED`. این تغییر صرفاً در شاخه پژوهشی مستقل IMI انجام شده و هیچ تغییری در ELIA QUANT، ELIA98، YK65، Railway یا Render ندارد. PR #15 همچنان Draft و merge نشده است.
