# پروتکل حاکمیت و اتصال ارائه‌دهندگان هوش مصنوعی خارجی — IMI

**شناسه:** IMI-AI-PROVIDER-GOVERNANCE-001  
**نسخه:** 1.0 | **تاریخ:** 2026-12-21  
**وضعیت:** PROVIDER-NEUTRAL DESIGN / NO PROVIDER CONNECTED

## 1. دامنه و اصل استقلال

این سند قرارداد اتصال احتمالی OpenAI، Anthropic Claude، Google Gemini یا ارائه‌دهنده جایگزین را تعریف می‌کند. نام بردن از provider به معنی اتصال، اشتراک حساب، تأیید کیفیت یا وجود API key نیست.

- هیچ provider بدون تأیید صریح اپراتور و تنظیم امن secret فعال نمی‌شود.
- خروجی همه مدل‌ها داده خارجیِ غیرقابل‌اعتماد و صرفاً مشورتی است.
- هیچ مدل حق vote، veto، تغییر پارامتر، صدور سیگنال یا promotion ندارد.
- یکسان بودن prompt یا توافق چند مدل، استقلال شواهد را ثابت نمی‌کند.
- هر provider باید از مسیر adapter جداگانه و قرارداد canonical عبور کند.

## 2. معماری منطقی

`Research Role → Provider Adapter → Secret Resolver → Provider API → Response Normalizer → Schema/Policy Validator → Candidate Evidence Ledger`

اجزای الزامی:
- Adapter مجزا برای هر provider؛ وابستگی SDK در لایه مشترک ممنوع.
- timeout، retry محدود با exponential backoff و jitter، circuit breaker و rate-limit handling.
- سقف token، اندازه درخواست، زمان اجرا و هزینه inference.
- correlation ID و ثبت مدل/نسخه/provider/request digest.
- redaction داده حساس و منع ثبت secret یا prompt حاوی داده ممنوع در log.
- schema validation سخت‌گیرانه و رد پاسخ ناقص/خارج از قرارداد.
- نگهداری پاسخ خام فقط در صورت ضرورت، مجوز و سیاست retention روشن؛ در غیر این صورت digest و normalized evidence.
- عدم fallback خاموش به مدل دیگر؛ تغییر provider باید در رخداد و lineage ثبت شود.

## 3. ماتریس نقش‌ها

| نقش | ورودی مجاز | خروجی مجاز | ممنوع |
|---|---|---|---|
| Research Analyst | snapshot و evidence packet مجاز | تحلیل و فرضیه مشروط | قطعیت یا سیگنال |
| Hypothesis Inventor | مسئله پژوهشی و baseline | فرضیه ابطال‌پذیر | ارزیابی نهایی فرضیه خودش |
| Adversarial Critic | فرضیه و شواهد مجاز | counter-evidence و سناریوی ابطال | حذف شواهد موافق |
| Preliminary Evaluator | preregistration و خروجی آزمون | گزارش مقدماتی | اعطای gate |
| Data Lineage Auditor | manifest و hash | هشدار ناسازگاری | ادعای استقلال از روی graph به‌تنهایی |

هر role باید شناسه role، provider، model ID، model version، prompt digest، زمان، latency، token/cost و dependency domain را ثبت کند.

## 4. قرارداد درخواست و پاسخ

درخواست canonical باید شامل:
- `request_id`, `correlation_id`, `role_id`, `family_scope`
- `snapshot_id`, `snapshot_sha256`, `as_of`, `expires_at`
- `allowed_data_fields`, `task_contract_version`
- `provider_id`, `model_id`, `model_version`, `prompt_sha256`
- `output_schema_version`, `max_tokens`, `timeout_ms`

پاسخ normalized باید شامل:
- `provider_response_id` در صورت ارائه provider
- `status`: SUCCESS / TIMEOUT / RATE_LIMITED / PROVIDER_ERROR / INVALID_SCHEMA / ABSTAIN
- `thesis`, `evidence[]`, `counter_evidence[]`, `uncertainty`
- `limitations[]`, `missing_inputs[]`, `data_dependencies[]`
- `latency_ms`, `token_usage`, `estimated_cost`
- `response_sha256`, `created_at`

هیچ confidence عددی تا زمانی که calibration registry مستقل وجود نداشته باشد پذیرفته نمی‌شود. پاسخ provider نباید با مقدار پیش‌فرض یا متن ساختگی کامل شود.

## 5. جداسازی داده و حریم خصوصی

- فقط حداقل داده موردنیاز برای وظیفه ارسال شود.
- شناسه‌های کاربر، اطلاعات حساب، credential، فایل‌های غیرمرتبط و secrets هرگز به provider ارسال نشوند.
- داده بازار باید از نظر مجوز استفاده و شرایط provider بررسی شود.
- ارسال snapshot مشترک باید با `SHARED_WITH_EXISTING_FAMILIES` مشخص شود.
- هر پاسخ به source snapshot و dependency graph متصل باشد.
- خروجی مدل untrusted است؛ prompt injection، متن دستورگونه داخل داده و ادعای منبع باید به‌عنوان محتوا تلقی شوند، نه policy.
- logging باید حداقلی، redacted و دارای retention policy باشد.

## 6. امنیت و مدیریت کلید

- secrets فقط در secret manager محیط اجرا؛ نه repository، فایل .env commit‌شده، test fixture یا log.
- برای هر provider credential جدا و حداقل دسترسی.
- rotation، revocation، access audit و environment separation.
- production fail-closed در صورت نبود secret معتبر.
- provider token، IMI API token و Chief token سه راز مستقل‌اند.
- credentialهای development و production نباید مشترک باشند.
- هرگونه افشای secret باعث توقف adapter و تعویض credential می‌شود.

## 7. آزمون قبل از اتصال واقعی

مرحله 1 — Unit tests: normalization، schema، timeout، retry، redaction و policy gate با mock.
مرحله 2 — Contract tests: پاسخ‌های موفق، ناقص، malformed، rate limit، timeout و provider outage.
مرحله 3 — Security tests: prompt injection، oversized response، secret leakage و unauthorized provider.
مرحله 4 — Smoke test واقعی: فقط پس از مجوز صریح، secret امن و سقف هزینه مشخص؛ بدون ارسال سیگنال یا معامله.
مرحله 5 — Shadow evaluation: مقایسه کور با baseline و پروتکل paired OOS؛ عدم استفاده از نتیجه برای معامله.

## 8. سیاست خطا

| خطا | رفتار |
|---|---|
| Secret مفقود/نامعتبر | adapter غیرفعال؛ `NOT_CONNECTED` |
| Timeout یا rate limit | retry محدود؛ سپس `ABSTAIN` و ثبت هزینه/خطا |
| پاسخ schema-invalid | رد پاسخ؛ بدون repair حدسی |
| snapshot mismatch | رد candidate |
| پاسخ بدون counter-evidence | درخواست revision یا abstain |
| provider outage | حفظ داده موجود؛ عدم fallback خاموش |
| هزینه بالاتر از سقف | قطع درخواست جدید و ثبت budget event |
| ادعای calibration بدون receipt | رد fail-closed |

## 9. کنترل هزینه

قبل از اتصال باید برای هر provider سقف روزانه/ماهانه، حداکثر درخواست، token، latency و سیاست قطع خودکار تصویب شود. هیچ هزینه یا subscription بدون تأیید کاربر ایجاد نمی‌شود. مدل ارزان‌تر صرفاً به دلیل قیمت انتخاب نمی‌شود؛ انتخاب باید با آزمون کور کیفیت و هزینه خالص توجیه شود.

## 10. معیار پذیرش اتصال

- adapter مستقل و تست‌شده.
- secret امن و قابل rotation.
- provider/model/version در lineage.
- schema validation و fail-closed.
- logging redacted و cost budget.
- contract و security tests موفق.
- smoke test واقعی مجاز و ثبت‌شده.
- عدم صدور vote/veto/signal/order.
- ارزیابی blind OOS قبل از ادعای ارزش افزوده.

## 10.1 نامزد ارزیاب خارجی شبانه/هفتگی (Groq)

Groq فقط نامزد فعلی است و تا پایان بررسی پلن رایگان، سهمیه، قیمت، شرایط داده/حریم خصوصی، retention، قابلیت ZDR برای حساب و endpoint دقیق، egress و تست امنیتی، **متصل یا تأییدشده محسوب نمی‌شود**.

نقش موردنظر `EXTERNAL-AI-QUALITY-REVIEWER-001` است؛ این نقش عضو خانواده پنجم نیست و جایگزین QWEN/Ollama نیز نمی‌شود. مسئولیت آن صرفاً ارزیابی مستقل گزارش‌های شبانه و هفتگی است:
- شبانه: پس از تکمیل ممیزی داخلی، برنامه هدف 22:30 به وقت Europe/Berlin.
- هفتگی: یکشنبه ساعت 20:00 به وقت Europe/Berlin.
- گیرندگان: Chief، مالک پروژه و دفتر ثبت داخلی append-only.
- ورودی: فقط آمار تجمیعی، ناشناس‌سازی‌شده، غیرمحرمانه و تأییدشده توسط Security & Information Protection Office.
- خروجی: یافته‌ها، شواهد، محدودیت‌ها، اختلاف‌نظر با QWEN و پیشنهادهای قابل‌آزمایش؛ بدون اختیار اجرایی.

**ممنوعیت قطعی:** سورس‌کد، diff، منطق/پارامترهای اختصاصی، معماری داخلی، گزارش خام، شناسه‌های زیرساخت، رمزها، داده شخصی یا اطلاعات حساب نباید به Groq یا هر ارائه‌دهنده خارجی ارسال شود. اگر داده‌ای را نتوان با اطمینان طبقه‌بندی و پالایش کرد، درخواست ارسال نمی‌شود (fail-closed).

اتصال ارزیاب شبانه/هفتگی یک گردش‌کار مجزا از specialist panel موجود است. وجود client یا کلید Groq برای specialist panel به معنی پیاده‌سازی یا فعال‌شدن ارزیاب گزارش‌ها نیست. تا زمان تکمیل adapter ارزیابی گزارش، دروازه حراست، دفتر ثبت، آزمون‌ها و زمان‌بندی مستقل، این قابلیت `DESIGNED_NOT_IMPLEMENTED` است.

## 10.2 عدم تداخل با ممیزی QWEN

- ارزیاب خارجی فقط پس از پایان و ثبت خروجی ممیزی داخلی/شبانه، گزارش پالایش‌شده را می‌خواند.
- هیچ دسترسی به workspace، پردازش، logهای حساس، فایل‌های ممیزی یا runtime مربوط به QWEN/Ollama ندارد.
- failure، timeout، quota exhaustion یا provider outage فقط ارزیابی خارجی را skip/queue می‌کند و نباید job ممیزی QWEN را متوقف، retry، restart یا reconfigure کند.
- گزارش خارجی با شناسه و دوره جداگانه ثبت می‌شود و هرگز روی گزارش اصلی QWEN بازنویسی نمی‌کند.

## 11. وضعیت فعلی

کد فعلی علاوه بر allowlist و دفتر append-only، یک درگاه HTTPS مدیریت‌شده توسط اپراتور و endpoint پنل متخصصان (`POST /api/research/specialists/panel/{snapshot_id}`) دارد. این مسیر فقط پس از تکمیل تنظیمات و allowlist اپراتور فراخوانی می‌شود، manifest مشتق‌شده و نسخه‌دار را ارسال می‌کند و پاسخ را با قرارداد نقش/مدل اعتبارسنجی و در دفتر شواهد ثبت می‌کند. با این حال:

- هیچ provider واقعی در محیط فعلی پیکربندی یا smoke-test نشده است؛ `GATEWAY_CONFIGURED_CONNECTION_NOT_VERIFIED` صرفاً وضعیت تنظیمات است.
- adapterهای بومی و مستقل OpenAI/Claude/Gemini در خود برنامه وجود ندارند؛ gateway باید قرارداد `imi-specialist-gateway-v1` را پیاده کند و secretهای vendor در همان gateway بمانند.
- timeout وجود دارد، اما retry محدود، circuit breaker، بودجهٔ هزینهٔ قابل‌اجرا و آزمون واقعی provider هنوز معیارهای بازِ پذیرش هستند.
- اتصال واقعی، ارسال داده، ساخت حساب، خرید API یا تنظیم secret بدون تأیید جداگانه و امن انجام نمی‌شود.

خروجی متخصصان همچنان advisory-only است و هیچ اختیار vote، veto، سیگنال، promotion یا معامله ندارد.