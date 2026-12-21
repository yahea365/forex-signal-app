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
- قرارداد ورودی نسخه imi-independent-ai-candidate-v2: شناسه scope، نماد، جهت، افق، زمان اعتبار، snapshot و checksum، lineage داده، مشخصات provider/model/version و digest پرامپت، thesis، شواهد و شواهد مخالف، فرضیه ورود/ابطال/هدف، هزینه‌های spread/commission/slippage/swap، وضعیت عدم‌قطعیت و گراف وابستگی محتوایی نسخه‌دار.
- ثبت نامزد فقط در صورت وجود provider در allowlist اپراتور؛ allowlist به‌تنهایی اتصال واقعی provider را اثبات نمی‌کند.
- اتصال نامزد به snapshot ذخیره‌شده و بررسی checksum، نماد و تطبیق منبع data_lineage با metadata واقعی snapshot از طریق SnapshotRegistry. گراف وابستگی باید پنج نوع node (snapshot، data provider، model، prompt و feature pipeline)، edgeهای الزامی، DAG بدون cycle و SHA-256 معتبر داشته باشد. این گراف فقط lineage اعلام‌شده را ثبت می‌کند؛ استقلال آماری/محاسباتی را اثبات نمی‌کند. چون snapshot مشترک است، وضعیت صریح SHARED_WITH_EXISTING_FAMILIES باقی می‌ماند.
- دو دفتر SQLite مستقل و append-only برای نامزدها و رأی‌های مدیر ارشد؛ triggerهای پایگاه داده از update/delete جلوگیری می‌کنند.
- رأی‌های مدیر ارشد محدود به `ACCEPT_SHADOW`, `REJECT`, `RETURN_FOR_REVISION`, `HOLD_INSUFFICIENT_EVIDENCE`, `CONFLICT_REVIEW`, `ABSTAIN`.
- ثبت رأی و مشاهده inbox در production علاوه بر `IMI_API_TOKEN` به راز جداگانه `IMI_CHIEF_REVIEW_TOKEN` (از طریق هدر `X-IMI-Chief-Token`) نیاز دارند. شناسه reviewer نیز باید `CHIEF-DECISION-ENGINEER-001` باشد. این یک کنترل bearer-token است، نه احراز هویت سازمانی/کاربرمحور، امضای رمزنگاری‌شده یا سامانه مدیریت کلید؛ توکن‌ها باید جدا، تصادفی و محرمانه تنظیم شوند.
- `ACCEPT_SHADOW` صرفاً پذیرش برای مشاهده و ارزیابی سایه‌ای است و هیچ‌یک از پنج gate علمی را اعطا نمی‌کند.
- اگر عدم‌قطعیت UNCALIBRATED باشد، مقدار عددی و calibration receipt باید null باشند. ادعای CALIBRATED فعلاً fail-closed رد می‌شود؛ وجود رشته receipt به‌تنهایی کافی نیست و تا ایجاد زنجیره receipt معتبر با تأیید مستقل، هیچ confidence عددی پذیرفته نمی‌شود.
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
- قرارداد نامزد v2، بررسی digest گراف وابستگی و رد گراف چرخه‌دار؛
- تطبیق provider داده در graph با lineage اعلام‌شده و metadata snapshot؛
- رد هر ادعای calibration بدون تأیید مستقل معتبر؛
- رد provider تأییدنشده و mismatch افق/scope؛
- idempotent replay و append-only بودن هر دو ledger؛
- manifest چهار scope، inbox مدیر ارشد و workflow رأی مدیر ارشد؛
- رد شناسه reviewer غیر از مدیر ارشد و رد inbox بدون credential اختصاصی Chief در production؛
- fail-closed بودن submission وقتی هیچ provider در allowlist نیست.

## مواردی که هنوز پیاده‌سازی یا اثبات نشده‌اند

1. اتصال واقعی AI خارجی و تأیید توانایی/نسخه مدل‌ها؛ gateway و قرارداد اتصال عمومی سازمان موجود است، اما برای این خانواده هنوز provider-specific candidate endpoint پیکربندی یا متصل نشده و allowlist خالی است.
2. استقلال داده‌ای/محاسباتی در برابر چهار خانواده؛ گراف وابستگی v1 اکنون اجباری و content-addressed است، اما فقط lineage اعلام‌شده را ثبت می‌کند. snapshot مشترک است و استقلال واقعی اثبات نشده.
3. Calibration certification؛ evaluator خارج از نمونه موجود است، اما خروجی آن صریحاً NOT_CERTIFIED است. candidateهای CALIBRATED تا زمانی که receipt با معیارهای نمونه، کلید reviewer مستقل و رأی معتبر statistical review تأیید نشود، رد می‌شوند.
4. اتصال رأی مدیر ارشد به final scientific chain و پنج gate؛ رأی فعلی فقط تصمیم shadow است.
5. اجرای blind/adversarial review و آزمون incremental value با OOS هم‌زمان و هزینه‌های یکسان؛ نیازمند داده‌های کافی، preregistration و reviewer مستقل است.
6. احراز هویت رمزنگاری‌شده برای نقش مدیر ارشد، rate limiting اختصاصی، penetration/red-team tests و بررسی secret management/network egress.
7. استقلال فیزیکی مخزن، VPS و deployment؛ خارج از این مرحله و نیازمند مجوز جداگانه.
8. CI run 2571 (50766846530) روی commit کد c30d34d690740ed28f1295df727d6c066b85ea6b موفق شد: 833 passed, 0 failures, 0 errors, 0 skipped در ۳۳٫۳۳ ثانیه. compileall، بررسی syntax داشبورد، Compose validation، runtime image build، source archive validation و artifact upload نیز موفق شدند.

## مرزهای عملیاتی

`SHADOW_RESEARCH_ONLY` پابرجاست. `signal_emission=DISABLED`، `broker_and_order_routing=DISABLED`، `automatic_promotion=FORBIDDEN` و `trading=DISABLED`. این تغییر صرفاً در شاخه پژوهشی مستقل IMI انجام شده و هیچ تغییری در ELIA QUANT، ELIA98، YK65، Railway یا Render ندارد. PR #15 همچنان Draft و merge نشده است.
