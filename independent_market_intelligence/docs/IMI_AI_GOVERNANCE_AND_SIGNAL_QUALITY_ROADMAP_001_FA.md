# سیاست حاکمیت هوش مصنوعی، ابداع علمی و ارتقای کیفیت خروجی — IMI-AI-GOVERNANCE-AND-SIGNAL-QUALITY-001

تاریخ: 2026-12-21  
پروژه: Independent Market Intelligence — Autonomous Quantitative Research Lab  
وضعیت: تصمیم معماری مصوب برای توسعه در حالت پژوهشی  
حالت اجرایی: `SHADOW_RESEARCH_ONLY`

## 1. تصمیم اصلی

سازمان از الگوی **Hybrid Research Intelligence with Independent Scientific Governance** استفاده می‌کند:

- موتورهای داخلی، داده‌ها، محاسبات، ثبت شواهد و ارزیابی نتیجه، مرجع قابل بازتولید سازمان هستند.
- متخصصان AI خارجی می‌توانند مشاور، منتقد، تحلیلگر، تولیدکننده فرضیه و پیشنهاددهنده روش ریاضی/آماری جدید باشند.
- AI خارجی یا داخلی حق تأیید نهایی روش خود، تغییر مستقیم معیار پذیرش، حذف شواهد مخالف، صدور سیگنال عملیاتی یا اجرای معامله را ندارد.
- قطع یا خطای ارائه‌دهنده خارجی نباید کل سازمان را متوقف کند؛ سازمان به حالت داخلی و ثبت‌شده `INDEPENDENT_MODE` بازمی‌گردد.
- خروجی مدل زبانی، حتی اگر با اطمینان بیان شود، «شاهد علمی» محسوب نمی‌شود؛ فقط ادعای قابل آزمون و منبع احتمالی برای طراحی آزمون است.

## 2. اختیارهای مجاز AI

AI می‌تواند:
1. کمبود داده، ضعف روش، تعارض شواهد و نیاز پژوهشی را شناسایی کند.
2. فرضیه جدید، مدل ریاضی، ویژگی، آزمون آماری یا الگوریتم جایگزین پیشنهاد کند.
3. برای فرضیه، فرمول، فرض‌ها، محدوده اعتبار، شرایط شکست، داده لازم و آزمون ابطال‌پذیر ارائه دهد.
4. کد آزمایشی محدود و قابل بازبینی در sandbox تولید کند؛ اجرای کد فقط در محیط ایزوله، با محدودیت منابع و بدون شبکه/secret مجاز است.
5. نتایج آزمون را نقد کند، تحلیل حساسیت و توضیح جایگزین ارائه دهد.
6. گزارش خانواده‌ها را از منظر نشت اطلاعات، خطای نمونه‌گیری، سوگیری انتخاب، تعدد آزمون و هزینه معامله به چالش بکشد.
7. روش موجود را پیشنهاد به اصلاح/تعلیق/رد بدهد، اما خودش وضعیت نهایی را تغییر ندهد.

AI مجاز نیست:
- داده، قیمت، خبر، p-value، شناسه شاهد، نتیجه آزمون یا calibration receipt جعل کند.
- داده آینده را به تحلیل گذشته وارد کند یا از داده revised بدون point-in-time lineage استفاده کند.
- به‌تنهایی روش را از Research به Validated/Approved/Operational ارتقا دهد.
- از خانواده دیگر رأی، veto یا شواهد قرض بگیرد.
- مستقیم به broker، حساب معاملاتی، سفارش، secret یا سرویس تولیدی دسترسی داشته باشد.
- در نبود داده معتبر، عدد یا سیگنال جایگزین بسازد.

## 3. چرخه رسمی اختراع تا پذیرش

`NEED_DETECTED -> HYPOTHESIS_PROPOSED -> PREREGISTERED -> SANDBOXED -> INTERNAL_REVIEW -> INDEPENDENT_BLIND_REVIEW -> FIVE_GATES -> SHADOW_OBSERVATION -> ELIGIBLE_FOR_SEPARATE_APPROVAL`

هر فرضیه باید قبل از دیدن نتیجه آزمون، این موارد را ثبت کند:
- شناسه یکتا، خانواده، افق و مالک فرضیه؛
- مسئله‌ای که حل می‌کند و روش/خط پایه‌ای که با آن مقایسه می‌شود؛
- فرمول دقیق، فرض‌ها، ورودی‌ها، پارامترها و دامنه کاربرد؛
- فرضیه صفر و جایگزین، معیار اصلی و معیارهای ثانویه؛
- اندازه نمونه/توان موردنیاز، روش تقسیم زمانی و طرح OOS؛
- هزینه‌های spread، commission، slippage، swap، latency و gap؛
- معیار توقف، ابطال، نسخه کد و hash داده/پیکربندی.

هر تغییر پس از preregistration یک نسخه و آزمون تازه می‌خواهد. نتیجه ناموفق حذف نمی‌شود و در دفتر append-only باقی می‌ماند.

## 4. پنج دروازه علمی غیرقابل دورزدن

1. **ریاضی:** تعریف، ابعاد، فرض‌ها، پایداری عددی، امکان بازتولید و سازگاری فرمول.
2. **آماری:** توان آزمون، وابستگی نمونه‌ها، تعدد آزمون، عدم‌قطعیت، confidence interval و مقایسه با baseline.
3. **کفایت داده:** حجم و کیفیت داده، missingness، provenance، point-in-time، عدم leakage و نمایندگی رژیم‌ها.
4. **زمانی/OOS:** walk-forward، purged/embargo در صورت نیاز، holdout دست‌نخورده، پایداری در دوره‌ها و رژیم‌های متفاوت.
5. **اقتصادی خالص:** expectancy و توزیع R پس از همه هزینه‌ها، drawdown، tail risk، turnover، ظرفیت، لغزش و امکان‌پذیری اجرا.

رد یا ناکافی‌بودن هر gate به معنی عدم پذیرش است. امتیاز کلی یا رأی اکثریت نمی‌تواند شکست یک gate را جبران کند.

## 5. سیاست چهار خانواده

- SCALP، SWING، MULTI_DAY و FUTURE_TURNING_POINT مأموریت، داده as-of، مدیر، ریسک/خروج، دفتر شواهد و معیارهای OOS خود را حفظ می‌کنند.
- هر خانواده نیاز و اختراع خود را مستقل ثبت می‌کند.
- یک روش فقط در خانواده‌ای آزمایش می‌شود که برای آن preregister شده است. تعمیم به خانواده دیگر، فرضیه و آزمون مستقل می‌خواهد.
- اختلاف خانواده‌ها حذف نمی‌شود؛ در synthesis فقط به‌صورت زمینه و dissent مستند می‌شود.
- نبود داده معتبر به `NO_DATA/ABSTAIN` منجر می‌شود، نه جایگزینی خاموش.

## 6. معماری AI خارجی و استقلال

- نقش‌های تخصصی با کلید `(family, role)` مسیریابی می‌شوند؛ route خانواده‌محور بر route عمومی همان role اولویت دارد.
- هر provider/model/version باید capability test، family scope، latency، quota، cost و نسخه قابل ممیزی داشته باشد.
- دو persona از یک endpoint یک مدل مستقل محسوب نمی‌شوند؛ وابستگی provider/model باید ثبت شود.
- خروجی مدل‌ها `SUPPORT/CONTRADICT/NEUTRAL/ABSTAIN` و evidence-only است.
- confidence عددی فقط با calibration receipt مستقل مبتنی بر داده OOS منجمدشده مجاز است؛ در غیر این صورت null و `UNCALIBRATED`.
- هر فراخوانی باید request ID، input hash، snapshot hash، provider/model/version، زمان، latency، هزینه و status داشته باشد.
- در timeout، 429، 5xx، schema mismatch یا قطع provider، نتیجه `ABSTAIN/UNAVAILABLE` ثبت می‌شود؛ خروجی ساختگی یا fallback پنهان ممنوع است.
- ارسال داده به vendor تا بررسی privacy، retention، training-use، محل پردازش، مجوز داده و سقف هزینه غیرفعال می‌ماند.

## 7. معیارهای ارتقای کیفیت فرصت و سیگنال

سازمان باید ابتدا «فرصت کشف‌شده» را از «سیگنال واجد شرایط» جدا کند. تعداد هدف روزانه فقط معیار coverage و ظرفیت جست‌وجو است، نه quota تولید سیگنال.

برای هر خانواده و افق، داشبورد باید حداقل این موارد را جداگانه گزارش کند:
- تعداد فرصت‌های کشف‌شده، واجد شرایط، ردشده و abstain؛
- پوشش بازار/زمان و علت نبود فرصت؛
- precision/recall در تعریف برچسب از پیش ثبت‌شده، false-positive rate و calibration؛
- expectancy خالص، میانگین/میانه R، توزیع برد/باخت و confidence interval؛
- max drawdown، tail loss، exposure overlap و زیان‌های دنباله‌ای؛
- spread/commission/slippage/swap و حساسیت به هزینه؛
- عملکرد walk-forward و holdout، تفکیک‌شده بر اساس رژیم، session و نماد؛
- تأخیر داده و محاسبه، عمر فرصت و نرخ stale/expired؛
- نرخ disagreement و abstention، همراه با دلایل.

هیچ Win Rate یا کیفیت بالاتر از ۷۰٪ تضمین یا واقعیت تلقی نمی‌شود مگر تعریف برچسب، نمونه، بازه اطمینان و آزمون مستقل آن را پشتیبانی کند. معیارهای متعدد نباید پس از مشاهده نتایج برای انتخاب بهترین روایت تغییر کنند.

## 8. نقشه توسعه فنی به ترتیب اولویت

### فاز A — شواهد و کالیبراسیون
1. ساخت calibration receipt registry مستقل، immutable و versioned برای هر family/role/model/version.
2. اتصال رسیدها به outcomeهای OOS منجمدشده؛ جلوگیری از استفاده مجدد از holdout.
3. ثبت reliability، Brier، log-loss، calibration bins، sample count و confidence interval؛ منع صدور receipt در نمونه ناکافی.
4. افزودن dependency map برای کشف مدل/داده/ویژگی مشترک میان نقش‌ها و جلوگیری از ادعای استقلال کاذب.

### فاز B — آزمون‌پذیری اختراع
1. تکمیل schema preregistration و hypothesis ledger.
2. sandbox محدود برای کد ابداعی با ورودی/خروجی قراردادی، محدودیت CPU/RAM/time و بدون secret/network.
3. runner بازتولیدپذیر برای baseline، ablation، sensitivity و walk-forward.
4. گزارش مستقل blind/adversarial و حفظ تمام verdictها و dissentها.

### فاز C — کیفیت کشف فرصت
1. ممیزی snapshot freshness، missing bars، timestamp alignment و point-in-time context.
2. ممیزی برچسب outcome و افق زمانی؛ جلوگیری از برچسب‌گذاری پسینی و leakage.
3. جداسازی opportunity coverage از signal eligibility و risk feasibility.
4. ارزیابی family-specific و regime-aware؛ بدون انتقال نتیجه یک خانواده به دیگری.

### فاز D — AI خارجی
1. ابتدا mock gateway و تست امنیتی کامل.
2. انتخاب vendor فقط پس از بررسی privacy، retention، data rights و هزینه.
3. پیاده‌سازی gateway server و adapterهای provider در سرویس جدا و secret manager مستقل.
4. capability verification، budget/quota، circuit breaker، idempotency و egress firewall.
5. اتصال آزمایشی advisory-only پس از مجوز صریح همان vendor و همان scope.

### فاز E — آمادگی اجرا (صرفاً طراحی، نه فعال‌سازی)
1. طراحی execution simulator با قیمت قابل‌ردیابی، latency، partial fill، rejection و slippage.
2. تست reconciliation و idempotency و duplicate-order prevention در محیط mock.
3. طراحی risk kill-switch، max exposure، daily loss، stale-data block و manual override.
4. آزمون طولانی Shadow و سپس paper/demo با مجوز جداگانه.
5. live trading فقط پس از بررسی حقوقی/کارگزاری، آزمون مستقل، کنترل دسترسی و مجوز صریح جداگانه؛ این سند مجوز live trading نیست.

## 9. دروازه‌های حساب واقعی و توقف اضطراری

در نسخه فعلی، broker integration، order routing و live execution خاموش می‌مانند. پیش از هر فعال‌سازی آتی باید دست‌کم این موارد مستقل تأیید شوند:
- هویت حساب و نوع حساب و مجوز broker؛
- نماد، contract size، tick/pip value، precision، min/max volume و trading hours؛
- محاسبه مستقل مارجین، ریسک، stop distance و ارز پایه؛
- hard limits برای exposure، زیان روزانه، سفارش هم‌زمان و تکراری؛
- kill-switch مستقل و توقف هنگام stale/missing data، clock drift، disconnect یا اختلاف وضعیت حساب؛
- reconciliation سفارش/معامله/موجودی با broker و audit trail؛
- آزمون demo/paper طولانی، سناریوهای خرابی و تأیید انسانی؛
- تأیید صریح جداگانه مالک برای live account و حدود ریسک.

## 10. وضعیت و محدودیت‌های این تصمیم

این سند سیاست و نقشه توسعه را تثبیت می‌کند؛ به‌خودی‌خود پیاده‌سازی قابلیت‌های ذکرشده را ثابت نمی‌کند.

- وضعیت سازمان همچنان `SHADOW_RESEARCH_ONLY`.
- `signal_emission`, broker/order routing و trading همچنان `DISABLED`.
- automatic promotion همچنان `FORBIDDEN`.
- AI vendor و market/news/macro provider هنوز متصل نیستند.
- VPS خریداری یا provision نشده است.
- هیچ merge، deployment یا تغییر در Railway/Render انجام نمی‌شود.
- هیچ تغییر یا اتصالی به ELIA QUANT، ELIA98 یا YK65 مجاز یا انجام نشده است.
- این سند مجوز خرید، پرداخت، اتصال سرویس بیرونی یا معامله نیست.

## 11. معیار پایان فاز بعد

فاز بعد زمانی کامل اعلام می‌شود که calibration registry و preregistration/evidence linkage پیاده‌سازی، تست‌های مثبت و منفی افزوده، تست‌های کل suite سبز و گزارش دقیق CI روی commit نهایی ثبت شده باشد. صرف ایجاد فایل یا پاس‌شدن تست‌های نرم‌افزاری، اعتبار علمی یا سودآوری را اثبات نمی‌کند.
