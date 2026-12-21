# دفتر عملیاتی تکمیل سازمان مستقل IMI — IMI-ORGANIZATION-OPERATING-MODEL-002

تاریخ: 2026-12-21  
شناسه سازمان: `IMI-FOUR-FAMILY-ORGANIZATION-001`  
وضعیت: `SHADOW_RESEARCH_ONLY`  
محدوده کد: فقط `independent_market_intelligence/`

## 1. هدف و مرز قطعی

این سازمان یک آزمایشگاه پژوهش کمی مستقل برای کشف، سنجش و رد/پذیرش فرضیه‌های بازار است؛ نه سامانه اجرای معامله. چهار خانواده، مدیران، تیم‌های تخصصی، واحدهای کنترل، شورای تصمیم و آزمایشگاه ابداع در یک زنجیره شواهد کار می‌کنند. اختلاف افق‌ها حفظ می‌شود و هیچ رأی اکثریتی جای پنج دروازه علمی را نمی‌گیرد.

این پروژه مستقل از ELIA QUANT، ELIA98 و YK65 است. تا زمان جداسازی فیزیکی مخزن و مجوز جداگانه، هیچ کد، داده، secret، volume، API، سرویس یا حسابی از آن پروژه‌ها وارد IMI نمی‌شود. این سند مجوز merge، deployment، اتصال feed، اتصال AI یا معامله نیست.

## 2. چارت سازمانی و اختیارها

| واحد | شناسه/مالک | مسئولیت اصلی | اختیار ممنوع |
|---|---|---|---|
| سرپرست کل سازمان | ORG-SUPERVISOR-001 | ظرفیت، سلامت سرویس، اولویت و هماهنگی | تغییر نتیجه علمی یا صدور سیگنال |
| ابرمهندس | CHIEF-DECISION-ENGINEER-001 | داوری مستقل چهار بسته، حفظ dissent و تصمیم Shadow | دورزدن gate، رأی‌گیری اکثریتی یا ارتقای خودکار |
| ابرتریدر تصمیم‌یار | SUPER-TRADER-SYNTHESIZER-001 | نقشه سناریو و پیوند افق‌ها | سفارش، اجرا یا تبدیل سناریو به سیگنال |
| مدیر داده | DATA-STEWARD-001 | provenance، freshness، gap، duplicate و کیفیت | تأیید خودسرانه مجوز فروشنده |
| آمار و اعتبارسنجی | QUANT-STATISTICIAN-001 | توان آزمون، وابستگی، OOS، کالیبراسیون و تعدد آزمون | ادعای عملکرد از داده in-sample |
| خبر و اقتصاد کلان | NEWS-MACRO-INTELLIGENCE-001 | رویدادهای point-in-time و اثر زمینه‌ای | veto عمومی یا hindsight |
| بین‌بازار | CROSS-ASSET-INTELLIGENCE-001 | هم‌ترازی شاخص/نرخ/دارایی‌ها | قرض‌گرفتن داده ناهم‌زمان |
| ریزساختار و هزینه | MICROSTRUCTURE-COST-001 | spread، liquidity، slippage، gap و swap | ساخت هزینه فرضی به‌عنوان هزینه واقعی |
| ریسک کل | PORTFOLIO-RISK-001 | وابستگی مواجهه‌ها و stress پژوهشی | position sizing اجرایی |
| بازبینی خصمانه | ADVERSARIAL-REVIEW-001 | تلاش برای ابطال فرضیه و ارائه توضیح جایگزین | حذف dissent |
| تضمین کیفیت | QUALITY-ASSURANCE-001 | schema، تست منفی، replay و regression | تغییر معیار پذیرش پس از دیدن نتیجه |
| آزمایشگاه ابداع | RESEARCH-INVENTION-LAB-001 | پیشنهاد فرضیه و ابزار در sandbox | اجرای کد دلخواه یا promotion خودکار |
| خودارزیابی | SELF-EVALUATION-001 | outcome، خطا، drift و feedback | تغییر بی‌ردپای پارامتر |
| دفتر دانش و ممیزی | KNOWLEDGE-AUDIT-001 | lineage، نسخه و سوابق append-only | ویرایش/حذف تاریخچه |
| MLOps و قابلیت اتکا | MLOPS-RELIABILITY-001 | latency، timeout، هزینه، health و نسخه | دسترسی به کلیدهای vendor یا داده بیش از scope |

نقش‌های مرکزی فوق در manifest سازمان تعریف شده‌اند. نقش مرکزی، «مدل خارجی متصل» محسوب نمی‌شود؛ هر مدل باید جداگانه از registry ارائه‌دهندگان عبور کند.

## 3. چهار خانواده و مسئولیت نهایی

### SCALP — مدیر FAMILY-MANAGER-SCALP-001
- خط داده اصلی M5؛ زمینه مورد انتظار M15 و H1.
- تمرکز: حرکت کوتاه، شتاب، نوسان، شکست/بازپس‌گیری، microstructure، session، رویداد نزدیک و هزینه لحظه‌ای.
- مسئولیت تیم: freshness و latency سخت‌گیرانه، کیفیت spread/liquidity، سنجش لغزش و امکان ابطال سریع.
- اولویت dispatch بالا، اما هیچ gate علمی حذف نمی‌شود.

### SWING — مدیر FAMILY-MANAGER-SWING-001
- خط داده اصلی H1؛ زمینه M15، H4 و D1.
- تمرکز: روند/اصلاح، ساختار، شکست و retest، رژیم نوسان، macro/news و هزینه نگهداری.
- سناریوی اصلی و جایگزین، ابطال، زمان اعتبار و swap/gap باید ثبت شوند.
- تعارض با SCALP به‌تنهایی دلیل رد نیست.

### MULTI_DAY — مدیر FAMILY-MANAGER-MULTI-DAY-001
- خط داده اصلی D1؛ زمینه H4 و W1.
- تمرکز: ساختار بزرگ‌تر، رژیم و چرخه، نرخ‌ها، macro، نگهداری، gap و آخر هفته.
- داده قدیمی هرگز current معرفی نمی‌شود؛ سناریو باید چندمرحله‌ای و point-in-time باشد.

### FUTURE_TURNING_POINT — مدیر FAMILY-MANAGER-TURNING-POINT-001
- خط داده اصلی M15؛ زمینه M5، H1 و H4.
- تمرکز: فرسودگی روند، واگرایی، تغییر رژیم، ساختار برگشت، چرخه و بازبینی خصمانه.
- وضعیت‌ها باید میان «ناحیه احتمالی»، «تأیید اولیه»، «تأیید ساختاری» و «ابطال» تمایز بگذارند.
- هیچ سقف/کفی با نگاه به آینده یا انتخاب پسینی معتبر اعلام نمی‌شود.

هر خانواده snapshot اصلی خودش را مصرف می‌کند. نبود snapshot همان خانواده به WAIT/NO_DATA منجر می‌شود؛ جایگزینی خاموش timeframe یا قرض‌گرفتن شواهد خانواده دیگر ممنوع است.

## 4. واحدهای اختصاصی Risk/Exit

چهار دفتر مستقل موجود:
- `SCALP-RISK-EXIT-001`
- `SWING-RISK-EXIT-001`
- `MULTI-DAY-RISK-EXIT-001`
- `TURNING-POINT-RISK-EXIT-001`

هر واحد باید policy version، ورودی/خروجی، ساختار ابطال، ATR، اهداف مرحله‌ای، هزینه خالص و دفتر شواهد خودش را حفظ کند. پیاده‌سازی فعلی چهار adapter/identity و چهار ledger جدا دارد، اما کتابخانه هندسه پایه مشترک است و پارامترهای policy هنوز `UNVALIDATED_RESEARCH_POLICY` هستند؛ بنابراین چهار الگوریتم علمی مستقل یا بهینه‌شده ادعا نمی‌شوند.

## 5. تیم متخصص و قرارداد نقش

قرارداد فعلی ۱۲ role machine-readable دارد:
`DATA_STEWARD`, `TREND_STRUCTURE`, `VOLATILITY`, `REVERSAL`, `NEWS`, `MACRO`, `CROSS_ASSET`, `MICROSTRUCTURE`, `SESSION`, `QUANT_STATISTICIAN`, `RISK_EXECUTION`, `ADVERSARIAL_AUDITOR`.

این roleها با rosterهای تخصصی خانواده‌ها تطبیق داده می‌شوند. نام‌های تخصصی roster ممکن است چند وظیفه را توصیف کنند؛ فقط roleهایی که در schema و capability registry مجازند می‌توانند به gateway فرستاده شوند. نام‌گذاری یک نقش، اثبات وجود یک انسان/مدل متخصص نیست.

## 6. زنجیره تصمیم و جریان داده

1. Data Steward فقط snapshot ذخیره‌شده، دارای checksum، provenance و timestamp را قابل مصرف می‌داند.
2. Context Steward خبر/macro/شاخص را با زمان انتشار، زمان دریافت، revision و as-of نگه می‌دارد.
3. ResearchDirector چهار خانواده را مستقل dispatch می‌کند؛ هرکدام snapshot و context هم‌زمان خودش را می‌گیرد.
4. Scanner و متخصصان داخلی/خارجی یافته‌های ساختاریافته و dissent را ثبت می‌کنند.
5. Risk/Exit همان خانواده، هندسه و هزینه را می‌سنجد؛ عدم کفایت به abstain منتهی می‌شود.
6. Family Manager بسته گزارش append-only می‌سازد.
7. Chief Decision Engineer هر خانواده را جداگانه داوری می‌کند و اختلاف افق‌ها را نگه می‌دارد.
8. Super-Trader فقط سناریوهای هم‌زمان و مستقل را روی نقشه فرصت ترکیب می‌کند.
9. پنج gate علمی، preregistration، آزمون OOS، multiplicity، هزینه و ممیزی مستقل مسیر پذیرش را کنترل می‌کنند.
10. Outcome/Quality Office نتایج بعدی را ثبت و تحلیل می‌کند؛ تغییر روش فقط از مسیر preregistration و آزمون جدید مجاز است.

## 7. وضعیت واقعی پیاده‌سازی

| جزء | وضعیت فعلی | برای تکمیل واقعی لازم است |
|---|---|---|
| چهار خانواده و مدیر | پیاده‌سازی شده، Shadow | آزمون بار/خرابی و داده point-in-time واقعی |
| سه مسیر تشخیص | در manifest ثبت و به خانواده‌های مربوط نگاشت شده؛ evidence-only | تأیید مالک برای نام‌گذاری نهایی و OOS مستقل هر مسیر |
| تشخیص نیاز و مخترع خانواده | در roster چهار خانواده ثبت شده؛ DSL محدود | ارزیابی اختراع با شواهد واقعی و آزمایش OOS |
| ارزیاب اختراع | pre-screen مرکزی؛ certification نهایی فقط در final-chain/independent-review | reviewer مستقل احراز هویت‌شده و رسیدهای قابل بازیابی |
| Chief و Opportunity Synthesizer | پیاده‌سازی شده | ممیزی مستقل تصمیم‌ها و آزمون‌های تعارض |
| Roster خانواده‌ها | تعریف شده | اتصال role-to-provider و آزمون capability واقعی |
| چهار دفتر Risk/Exit | جدا و append-only | الگوریتم‌های مستقل + OOS جداگانه |
| Self-Audit و Quality Office | API/ledger، ممیزی شبانه سازمان و زمان‌بندی هفتگی append-only پیاده‌سازی شده | گزارش drift، اقدام اصلاحی end-to-end و اجرای پایدار در استقرار مستقل |
| متخصص AI خارجی | قرارداد، gateway client، ledger و family/role-specific multi-provider routing موجود | تنظیم vendor routeها، capability verification، calibration receipt registry، egress firewall و آزمون end-to-end |
| داده بازار/خبر/macro | generic adapters و fail-closed | فروشنده، لایسنس و feed واقعیِ مستقل |
| خودارزیابی outcome | اجزای outcome موجود | feedback کامل به انتخاب ابزار و تحلیل drift |
| invention/sandbox | چرخه پژوهش و sandbox موجود | workflow promotion با بازبینی انسانی و امضای مجزا |
| UI سازمانی | APIها موجود | workspace مدیریتی و نمایش lineage/dissent |
| زیرساخت اجرا | Docker/VPS template آماده | جداسازی repository، VPS مجاز، backup/restore و پایش |
| جداسازی فیزیکی | انجام نشده | مخزن مستقل و بازبینی انتقال کامل تاریخچه/CI/secrets |

**نتیجه:** هسته سازمانی چهارخانواده‌ای و بخش بزرگی از ledger/APIها پیاده‌سازی شده‌اند؛ کل سازمان هنوز کامل نیست. «آماده اتصال» با «متصل» یا «اعتبار علمی» برابر نیست.

## 8. معیار پذیرش سازمان کامل

- تمام نقش‌ها owner، scope، schema، version، timeout و مسیر abstain داشته باشند.
- هیچ دو خانواده داده، policy، دفتر خروج یا evidence را ناخواسته مشترک نکنند.
- همه خروجی‌ها به snapshot/context و نسخه مدل/ابزار hash-bound باشند.
- مدل خارجی امکان SUPPORT، CONTRADICT، NEUTRAL و ABSTAIN داشته باشد.
- هیچ مدل خارجی رأی، veto، سیگنال یا مجوز promotion نداشته باشد.
- calibration فقط با گزارش OOS مستقل و قابل بازیابی مجاز باشد.
- failover، timeout، provider outage، malformed output، prompt injection و data poisoning آزمون شوند.
- audit، backup/restore، retention و هزینه قابل اندازه‌گیری باشند.
- جداسازی مخزن و بازبینی امنیتی/علمی مستقل تکمیل شوند.

## 9. مسیر ادامه کار

1. تعریف و آزمون capability هر role در برابر route واقعی؛ route registry پیکربندی‌پذیر اضافه شده اما اتصال vendor هنوز انجام نشده است.
2. ساخت calibration-report registry با گزارش قابل بازتولید، lineage و اعتبار زمانی؛ ممیزی توصیفی OOS موجود است ولی certification receipt ندارد.
3. آزمون end-to-end gateway چندمسیره با mock و تست عدم نشت secret.
4. اعمال network egress firewall/DNS policy و آزمون مقصد مجاز/غیرمجاز.
5. افزودن circuit breaker، idempotency، request budget و هزینه‌سنجی.
6. آزمون کیفیت/امنیت ورودی و خروجی مدل، حفظ dissent و جلوگیری از prompt injection.
7. تکمیل outcome feedback و drift.
8. جداسازی فیزیکی مخزن؛ سپس بازبینی deployment و استقرار با مجوز مستقل.

## 10. وضعیت عملیاتی ثابت

`SHADOW_RESEARCH_ONLY`; `signal_emission=DISABLED`; `broker/order_routing=DISABLED`; `automatic_promotion=FORBIDDEN`.  
موفقیت CI، آماده بودن Docker یا پاسخ health به‌معنی پیش‌بینی معتبر، Win Rate بالاتر از ۷۰٪ یا سودآوری نیست.

## 11. تکمیل جایگاه سه مسیر تشخیص و نقش‌های اختراع/ارزیابی

در manifest سازمان، سه مسیر تشخیص موجود در کد به‌صورت صریح ثبت شده‌اند. این نگاشت بر اساس ماژول‌های موجود است؛ اگر منظور مالک از «سه سیستم تشخیص» سه سامانه متفاوتی باشد، نام و قرارداد دقیق آن‌ها باید جداگانه تأیید شود و نباید با حدس جایگزین شوند.

1. **سامانه تشخیص فنی و آماری — IMI-DETECTION-TECHNICAL-SUITE-001**: شش تحلیل تشخیصی candle imaging، wave anatomy، spectral، change-point، GARCH و state-space/Kalman را اجرا می‌کند. خروجی آن شواهد توصیفی است، نه رأی یا احتمال موفقیت.
2. **سامانه کشف فرصت بازار — IMI-DETECTION-OPPORTUNITY-DISCOVERY-001**: وضعیت چهار خانواده را روی snapshot معتبر غربال می‌کند و نامزد/اولویت heuristic می‌سازد. امتیاز آن احتمال یا Win Rate نیست.
3. **سامانه تشخیص نقاط چرخش — IMI-DETECTION-TURNING-POINT-001**: فقط در خانواده FUTURE_TURNING_POINT کف/سقف محلی تأییدشده، فاصله ATR و تأیید برگشت را بررسی می‌کند. تشخیص محلی، اثبات برگشت پایدار نیست.

هر سه مسیر از snapshot معتبر مشترک استفاده می‌کنند و از نظر الگوریتمی متمایزند؛ **استقلال آماری یا استقلال منبع داده برای آن‌ها ادعا نمی‌شود**. خروجی‌ها موازی و evidence-only هستند؛ رأی اکثریت، veto و انتقال شواهد بین خانواده‌ها ممنوع است.

### نقش‌های نیاز، اختراع و ارزیابی

- هر خانواده نقش RESEARCH_NEED_DETECTOR برای ثبت نیاز، شدت، شواهد، اثر و معیار موفقیت دارد.
- هر خانواده نقش FAMILY_INVENTOR برای طراحی فرضیه ابطال‌پذیر و نسخه‌دار در DSL محدود دارد؛ تولید و اجرای کد دلخواه یا تغییر مستقیم موتور ممنوع است.
- INVENTION-EVALUATOR-001 در سطح مرکزی و مستقل از مخترع قرار دارد؛ نقش فعلی یک غربال اولیهٔ evidence-intake است و ادعاهای caller یا referenceها را به‌تنهایی مستقل resolve/certify نمی‌کند. ارزیابی blind/adversarial نهایی باید از مسیر independent-review و final scientific chain انجام شود و هر پنج gate ریاضی، آماری، کفایت داده، زمانی/OOS و اقتصادی خالص را با رسیدهای قابل بازیابی بررسی کند.
- INDEPENDENT-SCIENTIFIC-REVIEWER-001 نقش جداگانهٔ بازبینی نهایی blind/adversarial را در final scientific chain دارد؛ غربال‌گر اولیه و بازبین نهایی یک نقش واحد نیستند.
- مخترع حق ارزیابی نهایی اختراع خود را ندارد. verdictهای REJECT، INSUFFICIENT_EVIDENCE، REVISE و PASS_ALL_GATES باید همراه با evidence hash و علت در دفتر append-only ثبت شوند.
- حتی PASS_ALL_GATES مجوز انتشار سیگنال، promotion یا معامله نیست؛ تأیید انسانی و بازآزمایی در هر خانواده مقصد جداگانه لازم است.

### ارزیاب شبانه و دفتر بهبود کیفیت هفتگی

- NIGHTLY-EVALUATOR-001 در چرخه شبانه، ارزیابی snapshotها، outcome/calibration diagnostics، بازبینی پژوهش/اختراع، تقویم مخترع و اکنون ممیزی کامل گزارش‌های ثبت‌شده مدیران خانواده را اجرا می‌کند. شکست هر مرحله باید مستقل ثبت شود تا مرحله دیگر را پنهانی متوقف نکند.
- WEEKLY-QUALITY-OFFICE-001 یک واحد مرکزی مستقل از مدیران خانواده است. هر یکشنبه ساعت ۲۰:۰۰ در timezone تنظیم‌شده IMI_TIMEZONE گزارش هفتگی را تولید و در دفتر append-only ذخیره می‌کند؛ پیش‌فرض timezone برابر Europe/Berlin است.
- امتیاز دفتر کیفیت فقط انضباط فرایندی و قابلیت ردیابی است؛ نه دقت پیش‌بینی، سودآوری، ارزیابی عملکرد فردی یا تأیید علمی. داده/رسید ناقص یا status ناشناخته نباید به‌عنوان PASS شمرده شود.
- گزارش‌های شبانه و هفتگی به‌صورت pull در Chief Inbox و APIهای احراز هویت‌شده در دسترس‌اند؛ ایمیل یا push notification پیاده‌سازی‌شده ادعا نمی‌شود.

### زمان‌بندی قابل تنظیم

- ممیزی شبانه: پیش‌فرض هر روز ساعت ۲۲:۳۰ به وقت IMI_TIMEZONE.
- دفتر کیفیت هفتگی: پیش‌فرض یکشنبه ساعت ۲۰:۰۰ به وقت IMI_TIMEZONE.
- متغیرهای زمان‌بندی هفتگی: IMI_WEEKLY_QUALITY_HOUR و IMI_WEEKLY_QUALITY_MINUTE.
- هر دو زمان‌بندی با IMI_ENABLE_SCHEDULER=false قابل غیرفعال‌سازی‌اند؛ زمان/منطقه زمانی نامعتبر باید در startup fail-closed شود.
