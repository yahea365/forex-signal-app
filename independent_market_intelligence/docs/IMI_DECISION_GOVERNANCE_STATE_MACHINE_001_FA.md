# ماشین حالت حاکمیت تصمیم و گردش شواهد — IMI

**شناسه:** IMI-DECISION-GOVERNANCE-001  
**نسخه:** 1.0  
**تاریخ:** 2026-12-21  
**شاخه:** `independent-market-intelligence/bootstrap`  
**وضعیت:** DESIGN SPECIFICATION / NOT YET IMPLEMENTED AS A COMPLETE END-TO-END STATE MACHINE

> این سند قرارداد طراحی برای یکسان‌سازی گردش تصمیم است. مسیر مستقل AI در کد فقط ثبت candidate و ثبت رأی shadow مدیر ارشد را انجام می‌دهد؛ مراحل کامل زیر، از discovery تا پنج دروازه علمی، هنوز به‌صورت یک state machine واحد و end-to-end پیاده‌سازی و آزموده نشده‌اند.

## 1. هدف و مرز اختیار

این ماشین حالت باید تصمیم‌ها را قابل‌ردیابی، قابل‌بازتولید و قابل‌ممیزی کند؛ نه اینکه رأی‌گیری را جایگزین شواهد کند.

- چهار خانواده اصلی: `SCALP`، `SWING`، `MULTI_DAY` و `FUTURE_TURNING_POINT`.
- لایه مستقل AI یک منبع تحلیل مشورتی است، نه خانواده پنجم سیگنال‌دهنده.
- هیچ رأی مدیریتی، خروجی AI، پذیرش shadow یا عبور از یک gate به‌تنهایی مجوز اجرای معامله نیست.
- هیچ state transition نباید به‌صورت خودکار سیگنال، سفارش، اتصال بروکر یا promotion عملیاتی ایجاد کند.
- نبود داده، تضاد حل‌نشده یا شواهد ناکافی باید با وضعیت صریح ثبت شود؛ نه با تخمین ساختگی.

## 2. اصول طراحی ماشین حالت

1. **Append-only:** رخدادهای تصمیم حذف یا بازنویسی نمی‌شوند. اصلاح با رخداد جدید و ارجاع به رخداد قبلی ثبت می‌شود.
2. **Versioned:** هر candidate، روش، prompt، مدل، feature pipeline، snapshot و معیار آزمون دارای شناسه/نسخه و hash است.
3. **Time-aware:** زمان ایجاد، زمان داده، زمان ارزیابی، انقضا و timezone ثبت می‌شوند.
4. **No silent transition:** هر تغییر وضعیت باید actor، زمان، دلیل، شواهد و شناسه رخداد داشته باشد.
5. **No retroactive preregistration:** فرضیه و معیارها پس از مشاهده نتایج آزمون قابل‌تغییر نیستند؛ اصلاح فقط با preregistration جدید و مجموعه ارزیابی جدید.
6. **Fail-closed:** اعتبار نامعلوم، خطای checksum، داده stale، هزینه ناقص یا گراف lineage نامعتبر مانع عبور می‌شود.
7. **Separate verdicts:** رأی مدیریتی، نتیجه آماری، وضعیت پنج gate و مجوز عملیاتی چهار چیز مستقل‌اند.
8. **No evidence laundering:** خروجی AI یا تأیید چند متخصص که از یک مدل/داده مشترک استفاده کرده‌اند، چند شاهد مستقل شمرده نمی‌شود.
9. **No forced consensus:** اختلاف خانواده‌ها حذف نمی‌شود؛ سناریوهای مخالف و دامنه اختلاف در بسته شواهد باقی می‌مانند.
10. **Reproducible evaluation:** ارزیابی باید با نسخه داده، کد، پارامتر، هزینه و محیط دقیقاً قابل‌بازتولید باشد.

## 3. لایه‌های وضعیت

برای جلوگیری از مخلوط شدن مفاهیم، وضعیت‌ها در چهار محور جدا ثبت می‌شوند.

### 3.1 وضعیت گردش پژوهش

| وضعیت | معنی | شرط ورود | خروج مجاز |
|---|---|---|---|
| `DISCOVERED` | فرصت یا فرضیه شناسایی شده | شناسه، خانواده و timestamp ثبت شده | `DATA_QUALIFICATION` |
| `DATA_QUALIFICATION` | کنترل snapshot، منبع، تازگی و checksum | بسته داده دریافت شده | `EVIDENCE_BUILDING` یا `BLOCKED_DATA` |
| `BLOCKED_DATA` | داده نامعتبر/ناقص/stale یا lineage ناسازگار | شکست کنترل داده | فقط بررسی مجدد با snapshot/رخداد جدید |
| `EVIDENCE_BUILDING` | ساخت شواهد موافق و مخالف | داده واجد شرایط | `INDEPENDENT_REVIEW` |
| `INDEPENDENT_REVIEW` | بازبینی مستقل و خصمانه | بسته شواهد نسخه‌دار | `PREREGISTRATION`، `REVISION_REQUIRED` یا `REJECTED_RESEARCH` |
| `REVISION_REQUIRED` | نقص قابل‌اصلاح در thesis، evidence یا قرارداد | ایراد مشخص و مستند | candidate نسخه جدید؛ نه ویرایش تاریخچه |
| `PREREGISTRATION` | قفل فرضیه، baseline، معیار و طرح آزمون | بازبینی اولیه پذیرفته شده | `EVALUATION_READY` یا `HOLD_INSUFFICIENT_EVIDENCE` |
| `EVALUATION_READY` | طرح آزمون قفل شده و داده آزمون مجاز است | preregistration hash معتبر | `EVALUATING` |
| `EVALUATING` | اجرای walk-forward/OOS و محاسبه هزینه | آزمون با نسخه مشخص آغاز شده | `GATE_REVIEW` یا `EVALUATION_INVALID` |
| `EVALUATION_INVALID` | نشت زمانی، نقص داده یا نقض پروتکل | آزمون قابل‌اعتماد نیست | آزمون جدید با ثبت دلیل و نسخه جدید |
| `GATE_REVIEW` | بررسی پنج دروازه علمی | artifactهای ارزیابی موجود | `RESEARCH_APPROVED`، `REJECTED_RESEARCH` یا `HOLD_INSUFFICIENT_EVIDENCE` |
| `RESEARCH_APPROVED` | عبور علمی از معیارهای ازپیش‌ثبت‌شده | هر پنج gate قبول شده‌اند | فقط shadow monitoring و replication |
| `SHADOW_MONITORING` | مشاهده بدون اثر اجرایی | مجوز shadow جداگانه | `SHADOW_SUSPENDED` یا بازبینی دوره‌ای |
| `SHADOW_SUSPENDED` | توقف مشاهده به دلیل drift، data fault یا تضاد | رخداد توقف مستند | فقط پس از بازبینی مستقل |
| `REJECTED_RESEARCH` | فرضیه با معیارهای مشخص رد شده | شواهد ابطال/شکست ثبت شده | فقط فرضیه جدید با شناسه جدید |
| `HOLD_INSUFFICIENT_EVIDENCE` | شواهد برای نتیجه‌گیری کافی نیست | نمونه/داده/توان آماری ناکافی | ادامه جمع‌آوری یا آزمون جدید؛ نه قبول ضمنی |

### 3.2 وضعیت رأی مدیر ارشد برای candidateهای AI

کد فعلی مجموعه verdictهای زیر را می‌پذیرد:

- `ACCEPT_SHADOW`
- `REJECT`
- `RETURN_FOR_REVISION`
- `HOLD_INSUFFICIENT_EVIDENCE`
- `CONFLICT_REVIEW`
- `ABSTAIN`

معنای آن‌ها:

| رأی | اثر مجاز | اثر غیرمجاز |
|---|---|---|
| `ACCEPT_SHADOW` | اجازه ورود به مشاهده سایه‌ای، در صورت وجود کنترل جداگانه | عبور از gate علمی یا انتشار سیگنال |
| `REJECT` | ثبت رد candidate مشخص | حذف candidate یا شواهد آن |
| `RETURN_FOR_REVISION` | درخواست candidate جدید با رفع نقص مشخص | بازنویسی candidate قبلی |
| `HOLD_INSUFFICIENT_EVIDENCE` | توقف تصمیم تا رسیدن شواهد بیشتر | تبدیل خودکار به قبول |
| `CONFLICT_REVIEW` | ارجاع تضاد به بررسی مستقل | حل تضاد با میانگین‌گیری یا رأی اکثریت |
| `ABSTAIN` | خودداری از داوری به دلیل نبود صلاحیت/اطلاعات | ثبت آن به‌عنوان رد علمی |

**نکته اجرایی:** رأی‌های فعلی در دفتر append-only ثبت می‌شوند و inbox آخرین رأی را نمایش می‌دهد. state machine کاملِ انتقال بین مراحل بالا هنوز در کد یکپارچه نشده است. تکرار رأی جدید نباید رأی قبلی را پاک کند؛ مصرف‌کننده باید تاریخچه را نگه دارد و آخرین رأی را فقط به‌عنوان وضعیت فعلی نمایشی در نظر بگیرد.

### 3.3 وضعیت پنج دروازه علمی

هر gate باید نتیجه مستقل، نسخه معیار، reviewer، artifact و دلیل داشته باشد. نتیجه مجاز هر gate:

- `NOT_RUN`
- `PASS`
- `FAIL`
- `INCONCLUSIVE`
- `INVALID`

پنج gate:

1. **Mathematical validity:** تعریف ریاضی، ابعاد، فرض‌ها، قیود و امکان بازتولید.
2. **Statistical validity:** آزمون فرض، اندازه نمونه، توان، فاصله اطمینان، کنترل چندآزمونی و مقایسه با baseline.
3. **Out-of-sample / information validity:** جداسازی زمانی، عدم نشت، walk-forward و آزمون اطلاعات افزوده خارج نمونه.
4. **Temporal robustness:** پایداری در رژیم‌ها، پنجره‌ها و دوره‌های مختلف و بررسی drift.
5. **Net economic validity:** نتیجه پس از spread، commission، slippage، swap، latency و قیود اجرایی واقع‌بینانه.

قانون عبور:
- فقط `PASS` در هر پنج gate می‌تواند `RESEARCH_APPROVED` ایجاد کند.
- `INCONCLUSIVE` یا `NOT_RUN` به `HOLD_INSUFFICIENT_EVIDENCE` منجر می‌شود.
- هر `FAIL` منجر به `REJECTED_RESEARCH` یا بازطراحی با فرضیه جدید می‌شود.
- `INVALID` به معنی نامعتبر بودن اجرای آزمون است و نباید به‌عنوان شکست یا موفقیت علمی تعبیر شود.

### 3.4 وضعیت عملیاتی

محور عملیاتی مستقل از همه وضعیت‌های پژوهشی است:

- `DISABLED`
- `SHADOW_ONLY`
- `LIVE_AUTHORIZATION_PENDING`
- `LIVE_AUTHORIZED`

در وضعیت فعلی پروژه، مقدار مجاز فقط `DISABLED` یا در صورت مجوز جداگانه `SHADOW_ONLY` است. این سند هیچ مجوزی برای تغییر آن صادر نمی‌کند. `LIVE_AUTHORIZED` خارج از دامنه این برنامه است و به تأیید کتبی جداگانه، بازبینی امنیتی، مجوز کاربر و سیاست مستقل نیاز دارد؛ عبور از پنج gate به‌تنهایی کافی نیست.

## 4. قرارداد رخدادهای ممیزی

هر transition باید حداقل این فیلدها را داشته باشد:

- `event_id`: شناسه یکتای رخداد.
- `aggregate_id`: شناسه candidate یا فرضیه.
- `aggregate_version`: شماره نسخه افزایشی.
- `from_state` و `to_state`.
- `actor_id` و `actor_role`.
- `occurred_at`: زمان UTC با timezone.
- `reason_code` و توضیح قابل‌فهم.
- `evidence_refs`: شناسه artifactها و hashها.
- `source_commit`: commit کد ارزیابی/ثبت.
- `policy_version`: نسخه سیاست و state machine.
- `correlation_id`: اتصال رخدادهای یک چرخه.
- `previous_event_hash` و `event_hash` برای زنجیره tamper-evident.

این طراحی، پیشنهاد تکمیلی است؛ جدول فعلی AI ledger فقط hash رکورد candidate و review را نگه می‌دارد و زنجیره hash بین رخدادها و تمام فیلدهای بالا هنوز اثبات نشده است.

## 5. قواعد انتقال و کنترل

- هیچ انتقالی از `DISCOVERED` مستقیماً به `RESEARCH_APPROVED` مجاز نیست.
- candidate بدون snapshot تأییدشده، checksum منطبق و lineage روشن از مرحله داده عبور نمی‌کند.
- اگر snapshot بین خانواده‌ها مشترک باشد، برچسب `SHARED_WITH_EXISTING_FAMILIES` حفظ می‌شود؛ نباید ادعای استقلال داده‌ای ثبت شود.
- provider در allowlist فقط اجازه ثبت هویت provider را می‌دهد؛ اتصال واقعی و توانایی مدل باید جداگانه آزموده شود.
- uncertainty با وضعیت `UNCALIBRATED` نباید estimate عددی یا calibration receipt داشته باشد.
- تا ایجاد calibration receipt registry و تأیید مستقل، candidate کالیبره‌شده پذیرفته نمی‌شود.
- هیچ candidate خارجی صرفاً به دلیل توافق چند مدل، چند agent یا رأی مدیر معتبر تلقی نمی‌شود؛ وابستگی داده/مدل/ویژگی باید بررسی شود.
- هر نتیجه OOS باید به preregistration، dataset fingerprint، code commit و هزینه‌ها متصل باشد.
- اگر داده/هزینه/کد پس از شروع آزمون تغییر کرد، نتیجه قبلی معتبر برای نسخه جدید نیست.
- در اختلاف بین خانواده‌ها، هر خروجی جداگانه حفظ شود؛ شورای تصمیم فقط می‌تواند درخواست بررسی بیشتر یا ثبت سناریوهای موازی کند.

## 6. نمونه گردش کار مرجع

1. خانواده SCALP فرصت را کشف و با شناسه یکتا ثبت می‌کند.
2. واحد داده snapshot را از نظر timestamp، checksum، منبع و تازگی بررسی می‌کند.
3. مدیر خانواده thesis، شواهد موافق/مخالف، نقطه ابطال و افق را تکمیل می‌کند.
4. ممیز خصمانه فرضیه جایگزین و شواهد نقض‌کننده را ثبت می‌کند.
5. واحد آمار preregistration را قفل می‌کند؛ baseline، معیارها، پنجره OOS و کنترل multiple testing مشخص می‌شوند.
6. evaluator آزمون walk-forward را اجرا می‌کند و هزینه کامل را محاسبه می‌کند.
7. هر پنج gate مستقل رأی PASS/FAIL/INCONCLUSIVE/INVALID می‌گیرند.
8. شورای تصمیم نتیجه را به‌عنوان پژوهش تأییدشده، ردشده یا ناکافی ثبت می‌کند.
9. در صورت مجوز جداگانه، نتیجه می‌تواند وارد shadow monitoring شود؛ هیچ سیگنال یا معامله‌ای ایجاد نمی‌شود.

## 7. سناریوهای توقف امن

| رخداد | اقدام الزامی | وضعیت |
|---|---|---|
| snapshot مفقود یا checksum نادرست | توقف ارزیابی و ثبت علت | `BLOCKED_DATA` |
| داده stale یا timezone نامعلوم | عدم استفاده تا اصلاح منبع | `BLOCKED_DATA` |
| preregistration پس از دیدن نتیجه تغییر کرد | باطل‌کردن run و ثبت تخلف پروتکل | `EVALUATION_INVALID` |
| شواهد مخالف ثبت نشده یا حذف شده | بازگرداندن بسته برای تکمیل | `REVISION_REQUIRED` |
| اختلاف حل‌نشده در reviewerها | حفظ هر دو دیدگاه و ارجاع مستقل | `CONFLICT_REVIEW` |
| نمونه ناکافی | عدم ادعای موفقیت/شکست | `HOLD_INSUFFICIENT_EVIDENCE` |
| شکست یک gate | جلوگیری از research approval | `REJECTED_RESEARCH` یا بازطراحی |
| drift در shadow | توقف مشاهده و بررسی مجدد | `SHADOW_SUSPENDED` |
| خطای امنیتی یا افشای secret | قطع دسترسی و توقف امن | `DISABLED` |

## 8. معیار پذیرش پیاده‌سازی آینده

پیاده‌سازی این سند تنها زمانی پذیرفته می‌شود که:

1. مدل داده و state transitionها با schema نسخه‌دار و migration قابل‌بازگشت پیاده شوند.
2. transition غیرمجاز در لایه سرویس و پایگاه داده رد شود.
3. رخدادها append-only و زنجیره integrity قابل‌بررسی داشته باشند.
4. تست مثبت و منفی برای تمام transitionها، نقش‌ها و وضعیت‌های توقف وجود داشته باشد.
5. replay رخدادها، وضعیت فعلی را دقیقاً بازسازی کند.
6. آزمون concurrency مانع رأی/transition ناسازگار شود.
7. هیچ endpoint یا worker نتواند سیگنال یا سفارش ایجاد کند.
8. آزمون end-to-end از discovery تا gate review روی داده آزمایشی کنترل‌شده اجرا شود.
9. نتیجه تست به commit دقیق متصل باشد.
10. اسناد manifest و gap register با وضعیت واقعی کد همگام شوند.

## 9. کارهای بعدی و وابستگی‌ها

- ابتدا قرارداد event و state machine را در قالب schema مستقل طراحی و review کنید.
- سپس فقط در شاخه IMI، migration و service layer را افزایشی اضافه کنید.
- مسیر AI موجود را بدون شکستن قرارداد فعلی به event ledger متصل کنید.
- آزمون‌های transition و replay را قبل از تغییر API عمومی اضافه کنید.
- final scientific chain و پنج gate را به‌صورت جدا از Chief shadow verdict نگه دارید.
- هیچ provider واقعی یا سرویس خارجی تا اخذ مجوز و آماده شدن secrets متصل نشود.

## 10. وضعیت صریح در پایان

- **مستند شده:** طرح state machine، وضعیت‌ها، قوانین انتقال و معیار پذیرش.
- **در کد موجود:** ثبت candidate و ثبت رأی‌های shadow در دفترهای append-only؛ رأی‌ها فقط `CHIEF_SHADOW_REVIEW_ONLY` هستند.
- **هنوز پیاده‌سازی/اثبات نشده:** state machine end-to-end، event hash chain، اتصال به پنج gate، replay کامل، احراز هویت سازمانی و استقلال داده‌ای.
- **غیرفعال:** سیگنال‌دهی، broker، order routing، معامله و promotion خودکار.

این سند هیچ تغییری در سرویس‌های عملیاتی یا محصولات دیگر ایجاد نمی‌کند و مجوز merge/deploy محسوب نمی‌شود.
