# مشخصات دفتر مرکزی شواهد و زنجیره ممیزی — IMI

**شناسه:** IMI-EVIDENCE-LEDGER-001  
**نسخه:** 1.0 | **تاریخ:** 2026-12-21  
**وضعیت:** SPECIFICATION / EXISTING SCOPED LEDGERS / UNIFIED EVENT CHAIN NOT IMPLEMENTED

## 1. هدف

ایجاد یک نمای ممیزی‌پذیر از شواهد پژوهشی بدون ادغام یا مخلوط کردن مالکیت دفترهای مستقل خانواده‌ها. «دفتر مرکزی» به معنی یک فهرست و زنجیره ارجاع مشترک است؛ نه یک دیتابیس مشترک که استقلال خانواده‌ها را از بین ببرد.

## 2. موجودی فعلی کد

در شاخه پژوهشی، این رجیستری‌های محدود از قبل وجود دارند:
- `FamilyExitPlanRegistry`: دفتر جداگانه برای هر خانواده؛ append-only با hash رکورد و کنترل integrity.
- `OrganizationReportRegistry`: گزارش‌های مدیران خانواده؛ append-only، hash و بازیابی گزارش.
- `IndependentAIFamilyRegistry`: دفتر مستقل candidateها و رأی‌های shadow مدیر ارشد؛ append-only.
- رجیستری‌های دیگر پژوهش (اختراع، ارزیابی اختراع، ابزار و sandbox) دارای دامنه و قرارداد جداگانه‌اند.

این‌ها هنوز یک event ledger واحد با شناسه رخداد سراسری، زنجیره hash بین رخدادها، replay کامل و ارتباط تضمین‌شده با پنج gate تشکیل نمی‌دهند. این سند طراحی مرحله بعد است، نه ادعای تکمیل آن.

## 3. معماری پیشنهادی: federated ledgers + central index

- هر خانواده مالک دیتابیس، کلیدهای دامنه، سیاست نگهداری و داده‌های خودش باقی می‌ماند.
- AI candidate ledger مستقل می‌ماند و هر candidate فقط با شناسه ارجاعی به شواهد خانواده‌ها مرتبط می‌شود؛ دسترسی مستقیم یا قرض‌گیری شواهد بدون مجوز ممنوع است.
- دفتر مرکزی فقط event envelope، شناسه artifact، digest، مالک، زمان، نسخه قرارداد و وضعیت ممیزی را نگه می‌دارد.
- payload کامل می‌تواند در رجیستری مالک بماند؛ index مرکزی نباید payload محرمانه یا داده خام بازار را بی‌دلیل تکثیر کند.
- نبود دسترسی به رجیستری مالک باید `SOURCE_UNAVAILABLE` شود، نه اینکه محتوا از روی خلاصه بازسازی یا حدس زده شود.

## 4. قرارداد Event Envelope نسخه 1

فیلدهای الزامی:
- `event_id`: UUID/ULID یکتا.
- `event_type`: نوع رخداد از فهرست کنترل‌شده.
- `aggregate_type` و `aggregate_id`: نوع و شناسه candidate، hypothesis، evaluation، gate یا review.
- `aggregate_version`: عدد صحیح افزایشی برای همان aggregate.
- `owner_scope`: یکی از چهار خانواده، `INDEPENDENT_AI` یا `CENTRAL_GOVERNANCE`.
- `occurred_at`: زمان UTC با timezone.
- `actor_id`، `actor_role` و `actor_kind`: عامل انسانی/سرویس/مدل.
- `source_commit`: commit دقیق کد مولد رخداد.
- `contract_version` و `policy_version`.
- `payload_sha256`: digest محتوای canonical.
- `artifact_refs`: فهرست ارجاع‌ها با owner scope، artifact ID، version و digest.
- `previous_event_hash` و `event_hash`.
- `correlation_id`: شناسه چرخه پژوهش.

فیلدهای ممنوع: API key، bearer token، secret، داده شخصی غیرضروری، متن prompt محرمانه بدون سیاست نگهداری، و اطلاعاتی که مجاز به ذخیره‌سازی نیستند.

## 5. زنجیره integrity

Canonical JSON باید کلیدهای مرتب، UTF-8، جداکننده ثابت و رد NaN/Infinity داشته باشد. تعریف پیشنهادی:

`event_hash = SHA256(canonical(event_without_event_hash))`

رکورد اول هر partition از genesis hash نسخه‌دار استفاده می‌کند. هر partition باید scope مالک مشخص داشته باشد. hash chain دستکاری را آشکار می‌کند اما به‌تنهایی امضای هویت، عدم انکار یا جلوگیری از حذف کل دیتابیس را تضمین نمی‌کند؛ برای آن‌ها امضای کلیددار، backup مستقل و کنترل دسترسی لازم است.

## 6. انواع رخدادهای پایه

`SNAPSHOT_VERIFIED`, `CANDIDATE_CREATED`, `EVIDENCE_ATTACHED`, `COUNTER_EVIDENCE_ATTACHED`, `REVIEW_RECORDED`, `PREREGISTRATION_LOCKED`, `EVALUATION_STARTED`, `EVALUATION_COMPLETED`, `EVALUATION_INVALIDATED`, `GATE_RESULT_RECORDED`, `SHADOW_AUTHORIZED`, `SHADOW_SUSPENDED`, `CORRECTION_SUPERSEDES_EVENT`, `SOURCE_UNAVAILABLE`.

رخداد اصلاحی باید به رخداد قبلی اشاره کند و هرگز آن را حذف یا بازنویسی نکند.

## 7. کنترل‌های ثبت و بازیابی

1. تراکنش `BEGIN IMMEDIATE` یا معادل transactional برای جلوگیری از نسخه‌های هم‌زمان ناسازگار.
2. قید unique روی `event_id` و ترکیب scope/aggregate/version.
3. triggerهای منع UPDATE/DELETE در دیتابیس SQLite.
4. idempotency key برای retryهای شبکه.
5. اعتبارسنجی hash هنگام read و export.
6. replay از genesis تا آخرین رخداد برای بازسازی state.
7. export دوره‌ای signed manifest و backup رمزگذاری‌شده خارج از ماشین.
8. آزمون corruption، حذف، تکرار، reorder، concurrency و بازیابی backup.

## 8. سیاست مالکیت و استقلال

| داده/رخداد | مالک | اشتراک مجاز |
|---|---|---|
| شواهد SCALP | SCALP | فقط شناسه و digest در index مرکزی |
| شواهد SWING | SWING | فقط شناسه و digest در index مرکزی |
| شواهد MULTI_DAY | MULTI_DAY | فقط شناسه و digest در index مرکزی |
| شواهد FUTURE_TURNING_POINT | FUTURE_TURNING_POINT | فقط شناسه و digest در index مرکزی |
| خروجی مدل مستقل | INDEPENDENT_AI | فقط ارجاع با dependency disclosure |
| رأی Chief | CENTRAL_GOVERNANCE | دسترسی کنترل‌شده، بدون اعطای gate |
| نتایج gate | SCIENTIFIC_REVIEW | ارجاع به preregistration و evaluator |

اگر snapshot یا provider مشترک است، وابستگی مشترک صریح باقی می‌ماند. دفتر مستقل به‌تنهایی استقلال آماری یا اطلاعاتی ایجاد نمی‌کند.

## 9. مسیر مهاجرت بدون تخریب

- فاز A: فقط ساخت read-only inventory و شناسه‌گذاری رجیستری‌های موجود؛ بدون تغییر schema.
- فاز B: افزودن event envelope در یک ماژول جدید و ثبت رخدادهای جدید؛ عدم بازنویسی تاریخچه قدیمی.
- فاز C: ساخت central index از ارجاع‌ها و digestها.
- فاز D: replay و integrity verifier با تست corruption و concurrency.
- فاز E: اتصال evaluator و gate registry با قرارداد مستقل.
- هر فاز باید تست، گزارش تغییر و راه بازگشت داشته باشد. مهاجرت دیتابیس‌های خانواده‌ها یا ادغام آن‌ها در دامنه این سند نیست.

## 10. معیار پذیرش

- تست‌های مثبت/منفی schema و canonical hash.
- رد duplicate و aggregate-version gap.
- اثبات منع update/delete.
- replay دقیق و deterministic.
- تست hash mismatch، missing source و backup restore.
- عدم نشت payload بین خانواده‌ها.
- ثبت source commit و policy version برای تمام رخدادها.
- نبود endpoint اجرایی، سیگنال، order routing یا معامله.

**وضعیت:** طراحی ثبت شد؛ event ledger یکپارچه و hash chain هنوز پیاده‌سازی نشده است.