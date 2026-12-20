# منشور جامع سازمان عملیاتی IMI و نقشه تکمیل اجرایی
نسخه 004 | تاریخ 2026-12-20  
مرجع: Independent Market Intelligence — Autonomous Quantitative Research Lab  
وضعیت: طراحی عملیاتیِ قابل ممیزی؛ عملیات زنده بازار تا رفع موانع داده و زیرساخت مسدود است.

## 1. مأموریت و خروجی واقعی
این سازمان برای ساخت داشبورد یا نمایش نقش‌ها نیست. خروجی مأموریتی فقط:
1. سیگنال‌های پژوهشی چهارگانه با کیفیت اثبات‌پذیر و تعداد متناسب با فرصت واقعی: SCALP، SWING، MULTI_DAY و FUTURE_TURNING_POINT.
2. ابزارها و روش‌های جدید با شناسه، نسخه، کاربرد مشخص، فرضیه ابطال‌پذیر و ارزیابی علمی مستقل.

گزارش مدیران، ارزیاب و دفتر کیفیت محصول نهایی نیست؛ کانال کنترل و بهبود برای مدیر ارشد است.

اهداف ظرفیت پژوهشی روزانه (نه سهمیه اجباری و نه تضمین):
- SCALP: حدود ۲۰ تا ۲۵ فرصت واجد شرایط.
- SWING: حدود ۳ تا ۵ فرصت واجد شرایط.
- MULTI_DAY: حدود ۱ تا ۲ فرصت واجد شرایط.
- FUTURE_TURNING_POINT: هر فرصت معتبر خرید نزدیک کف یا فروش نزدیک سقف؛ تعداد ثابت ندارد.

اگر فرصت واجد شرایط وجود نداشته باشد، WAIT/NO_SETUP خروجی درست است. پرکردن سهمیه با سیگنال ضعیف تخلف کیفی است. Win rate بالا هدف اندازه‌گیری است، نه تضمین. نرخ برد باید کنار expectancy خالص، توزیع R، drawdown، نرخ سیگنال ازدست‌رفته، پوشش فرصت و فاصله اطمینان سنجیده شود.

## 2. اصول غیرقابل مذاکره
- فقط داده واقعی، مجاز، زمان‌دار و قابل بازپخش؛ هیچ کندل، خبر یا حجمی جعل نمی‌شود.
- پوشش اسکن باید کل universe پیکربندی‌شده را نشان دهد؛ نماد یا بازه‌ای بی‌صدا حذف نشود.
- هر تحلیل باید snapshot، منبع، timestamp، timezone، نسخه ابزار و پارامتر را ثبت کند.
- خبر و شاخص کلان زمینه و محرک‌اند؛ به‌تنهایی رأی خرید/فروش یا وتوی کور نیستند.
- در فارکس OTC دفتر سفارش واحد و دید کامل از همه market makerها وجود ندارد. رفتار بازارگردان فقط از ردپای مشاهده‌پذیر قیمت، اسپرد، عمق/جریان سفارش مجاز، sweep/rejection و نقدشوندگی استنباط می‌شود؛ استنباط به‌عنوان مشاهده قطعی گزارش نمی‌شود.
- هر خانواده دفتر شواهد، خط مبنا، پارامتر و ارزیابی جداگانه دارد. قرض گرفتن نتیجه یا پارامتر بین خانواده‌ها ممنوع است.
- مخترع ارزیاب نهایی ابزار خود نیست.
- هیچ مدل AI، رأی اکثریت یا مدیر خانواده حق دور زدن gateهای علمی را ندارد.
- یافته مثبت، منفی، اختلاف‌نظر و شکست آزمایش ثبت می‌شوند.
- امتیاز فرایندی، امتیاز پیش‌بینی نیست. امتیاز ابزار، امتیاز سیگنال و آمادگی عملیاتی جدا هستند.
- تا مجوز جداگانه: signal emission، broker، order routing، trading، merge و deployment خاموش می‌مانند.

## 3. ادارات مرکزی

### 3.1 اداره داده و پوشش بازار
تعریف universe نمادها و cross-asset؛ اتصال vendor مجاز قیمت، OHLC، tick/quote، spread، عمق/جریان سفارش در صورت دسترس، هزینه‌ها و تاریخچه revision؛ کنترل شکاف، duplicate، outlier، timestamp، timezone و stale data؛ نگهداری provenance، مجوز ذخیره/replay و پژوهش؛ گزارش پوشش به تفکیک نماد × تایم‌فریم × سشن. شرط کار: provider واقعی، قرارداد داده، مجوز، credential امن و آزمون اتصال. fixture جایگزین feed واقعی نیست.

### 3.2 اداره اسکن و زمان‌بندی
اجرای اسکن چندمرحله‌ای روی تمام universe مجاز؛ زمان‌بندی مستقل افق‌ها؛ غربال سریع و تحلیل عمیق فرصت‌های منتخب؛ ثبت scanner ID/version، latency، timeout، نرخ تکمیل و پوشش؛ retry کنترل‌شده؛ حذف duplicate candidate؛ نتیجه دیرهنگام برای فرصت زنده استفاده نمی‌شود.

### 3.3 اداره اخبار و رویداد
تقویم اقتصادی، بانک مرکزی، سخنرانی، انتشار داده، revision و headline معتبر؛ event ID، زمان برنامه‌ریزی‌شده و واقعی، ارزهای متاثر، سطح اهمیت و منبع؛ تفکیک PRE_RELEASE / RELEASE / POST_RELEASE؛ تحلیل surprise فقط با actual/consensus/previous دارای timestamp؛ جلوگیری از look-ahead.

### 3.4 اداره اقتصاد کلان و نرخ‌ها
نرخ سیاستی، بازده اوراق، انتظارات نرخ، تورم، اشتغال، رشد، سیاست بانک مرکزی و ریسک کلان؛ ثبت release vintage و زمان دسترس‌پذیری واقعی؛ سنجش رابطه‌های پویا بدون تعبیر همبستگی به علیت.

### 3.5 اداره بین‌بازار و شاخص‌ها
شاخص دلار و شاخص‌های معتبر ارز، نرخ‌ها، اوراق، سهام، کالاها و نوسان‌سنج‌ها؛ بررسی divergence و lead/lag و وابستگی به regime؛ ثبت دسترس‌پذیری در زمان تصمیم و کیفیت منبع.

### 3.6 اداره ساختار، موج و تحلیل نموداری
ساختار قیمت، swing high/low، شکست/بازپس‌گیری، pullback، range، trend و volatility؛ موج و چرخه چندمقیاسی با ثبت قواعد و ambiguity؛ ابزارهای طیفی، wavelet، state-space، changepoint و nonlinear فقط با فرضیه و baseline؛ شمارش موج پس از مشاهده نتیجه بازنویسی نمی‌شود.

### 3.7 اداره ریزساختار و نقدشوندگی
Spread، quote dynamics، depth، imbalance، trade flow، liquidity gaps و execution quality در صورت وجود feed؛ شناسایی sweep، absorption، rejection و liquidity vacuum به‌صورت فرضیه قابل آزمون؛ تفکیک مشاهده از استنباط؛ بدون داده order/quote معتبر، abstain؛ OHLC به‌تنهایی order book نیست.

### 3.8 اداره علوم کمی و محاسباتی
ریاضیات سری زمانی، آمار، احتمال، اقتصادسنجی، causal inference، فیزیک آماری، سیستم‌های پیچیده، نظریه اطلاعات، طیف و پردازش سیگنال، ML/DL/RL؛ کنترل multiple testing، dependence، effective sample size، bootstrap بلوکی و calibration. پیچیدگی به‌تنهایی امتیاز نیست.

### 3.9 اداره ریسک، هزینه و هندسه خروج
نقطه ابطال ساختاری، SL/TP پژوهشی، R:R، gap/event risk و holding cost؛ net expectancy پس از spread، commission، slippage، swap و هزینه‌های قابل اعمال؛ بررسی مسیر قیمت و احتمال برخورد اهداف؛ سیاست‌های فعلی خانواده‌ها UNVALIDATED_RESEARCH_POLICY هستند؛ هیچ قیمت یا سطحی حدس زده نمی‌شود.

### 3.10 آزمایشگاه اختراع و مهندسی ابزار
دریافت research need؛ طراحی فرضیه ابطال‌پذیر، فرمول/الگوریتم، baseline و معیار شکست؛ ثبت شناسه/نسخه/خانواده مالک/دامنه کاربرد؛ اجرای ablation، sensitivity، benchmark، walk-forward و آزمون هزینه؛ ارسال candidate tool برای ارزیابی مستقل؛ ممنوعیت self-approval؛ نگهداری نسخه‌های ردشده.

### 3.11 ارزیاب مستقل خارج از زنجیره
از نظر اختیار تصمیم‌گیری مستقل از مدیر خانواده، مخترع، تیم ساخت و مدیر ارشد است. گزارش مستقیم و هم‌زمان برای مدیر ارشد و مالک پروژه.

دامنه: تمام ابزارهای موجود/جدید/قدیمی/فعال/غیرفعال/ردشده؛ تمام candidateها و سیگنال‌های shadow/ردشده/منقضی/resolved؛ تمام ادعاهای مدیران، گزارش اسکن، کیفیت داده و تصمیم‌های قبلی سازمان.

روش: blind review تا حد امکان؛ COI declaration؛ تکرارپذیری ریاضی و کد؛ بررسی آماری، توان آزمون و multiple testing؛ کنترل leakage، look-ahead و selection bias؛ OOS و walk-forward با هزینه کامل و benchmark preregistered؛ پایداری به تفکیک نماد، سشن، رژیم و خبر؛ مقایسه با روش ساده‌تر؛ نمونه ناکافی = inconclusive. نتیجه استاندارد: REJECT، INSUFFICIENT_EVIDENCE، REVISE، CONDITIONAL یا PASS_ALL_GATES. مدل داخلی به‌تنهایی reviewer بیرونی مستقل محسوب نمی‌شود. ارزیاب اختیار ارتقای عملیاتی ندارد.

### 3.12 دفتر بهبود کیفی سازمان
مستقل از تیم تولید و گزارش‌دهنده به مدیر ارشد؛ مالک پروژه دسترسی خواندن دارد. ممیزی هفتگی کل سازمان و پایش رخداد بحرانی؛ ارزیابی خانواده‌ها، مدیران، اسکنرها، ابزارها، اختراعات، داده، gateها و زنجیره candidate؛ مقایسه با baseline و روندهای قبل؛ امتیازدهی جداگانه به فرایند، صحت فنی، اعتبار علمی، ارزش OOS، ارزش اقتصادی خالص، پایداری و بازتولیدپذیری؛ ثبت sample adequacy و confidence؛ گزارش strengths، weaknesses، corrective action، مسئول و deadline؛ ارزیابی outcome فقط پس از تکمیل افق و ثبت نتیجه؛ عدم پاداش/تنبیه خودکار.

گزارش اجباری به مدیر ارشد: خلاصه سازمان؛ نمره چهار خانواده و مدیران؛ رتبه ابزارها در هر context با حجم نمونه و حدود اطمینان؛ عملکرد سیگنال‌ها؛ نتایج اختراعات و علت رد/قبول/inconclusive؛ مشکلات فوری و مالک اصلاح؛ پیشنهاد پژوهش و حذف روش کم‌ارزش.

### 3.13 دفتر گزارش‌دهی و تصمیم مدیر ارشد
تمام گزارش مدیران، ارزیاب مستقل و دفتر کیفیت باید با شناسه، زمان، منبع و اولویت در Chief Inbox قرار گیرند. رخداد بحرانی، خرابی feed، شکست integrity و gate blocker اولویت HIGH دارند. مدیر ارشد تصمیم مدیریتی را با action ID، مسئول، deadline و rationale ثبت می‌کند. تصمیم مدیریتی نمی‌تواند PASS علمی جعل کند یا gate ردشده را دور بزند. اختلاف مدیر ارشد با ارزیاب به‌صورت dissent ثبت و برای reviewer دوم ارسال می‌شود.

### 3.14 اداره قابلیت اطمینان، امنیت و عملیات
پایش uptime، latency، منابع، error rate، queue lag و freshness؛ secrets، least privilege، audit log، backup/restore و incident response؛ outbound allowlist و کنترل DNS/IP؛ version pinning، reproducible builds، dependency/security scans و rollback؛ تفکیک research/validation/production. deploy یا هزینه ابری بدون مجوز جداگانه ممنوع.

## 4. مأموریت چهار خانواده

هر خانواده مدیر، عملیات اسکن، اسکنرها، تحلیل‌گران، دستیار داده/خبر/ریسک، detector نیاز، ابزارهای اختصاصی، مخترع، مدیر خروج و دفتر شواهد مستقل دارد. ارزیاب مستقل و دفتر کیفیت مرکزی و خارج از زنجیره فرماندهی خانواده‌اند.

### 4.1 SCALP
افق اصلی M5؛ تایم‌فریم پایین‌تر فقط با feed معتبر. متخصصان latency/freshness، microstructure، spread/execution، momentum/acceleration، volatility، session، event reaction، short-horizon structure و cost-aware exit. هدف ۲۰–۲۵ candidate روزانه در صورت وجود فرصت. stale snapshot، latency نامناسب، spread بد، هزینه نامعلوم یا داده ناقص موجب رد است.

### 4.2 SWING
افق H1 با context بالاتر و پایین‌تر. متخصصان trend/structure، pullback، breakout/retest، volatility regime، macro/news، cross-asset، holding cost و multi-timeframe. تمرکز بر ادامه روند، اصلاح، شکست معتبر و تغییر ساختار. ظرفیت هدف ۳–۵ candidate روزانه در صورت وجود فرصت.

### 4.3 MULTI_DAY
افق D1 و context هفتگی؛ تایم‌فریم میانی برای timing. متخصصان چرخه و روند کلان، نرخ و بازده، سیاست پولی، اقتصاد کلان، روابط بین‌بازاری، event/overnight/weekend gap و swap. تمرکز بر روند چندروزه و تغییر ساختاری. ظرفیت هدف ۱–۲ candidate روزانه، نه سهمیه اجباری.

### 4.4 FUTURE_TURNING_POINT
تحلیل چندمقیاسی؛ M15 برای مشاهده محلی و H1/H4/D1 برای context. متخصصان exhaustion، divergence، volatility climax، failed breakout، liquidity rejection در صورت داده، changepoint، cycle/multiscale، macro catalyst و reversal confirmation. هدف خرید نزدیک کف یا فروش نزدیک سقف احتمالی فقط پس از تأیید ساختار و شرط ابطال. کف/سقف بدون بازه عدم‌قطعیت و افق زمانی گزارش نمی‌شود؛ تعداد ثابت ندارد.

## 5. خط لوله اجباری
1. Universe & Data Check: مجوز، پوشش، timestamp، freshness، integrity و هزینه.
2. Broad Scan: اسکن کل universe فعال و ثبت coverage.
3. Independent Specialist Passes: اجرای مستقل اسکنرها؛ شکست یک اسکنر، نتیجه دیگران را پنهان نکند.
4. Context Assembly: خبر، macro، شاخص، نرخ، session، regime و liquidity.
5. Opportunity Discovery: candidate یکتا با snapshot ثابت.
6. Family Deep Analysis: تحلیل تخصصی مستقل و سناریوهای مخالف.
7. Risk/Exit Geometry: SL/TP پژوهشی، هزینه و شرط ابطال.
8. Scientific Gates: ریاضی، آماری، OOS/اطلاعاتی، زمانی و اقتصادی.
9. Independent Evaluator: بازبینی blind و challenge.
10. Family Manager Report: candidate، شواهد، dissent، ابزار، نیاز و نتیجه آزمایش به Chief.
11. Chief Arbitration: تصمیم مستقل هر خانواده؛ بدون رأی اکثریت یا قرض شواهد.
12. Quality Office: ارزیابی ابزارها و candidateها و فرایند؛ ارسال همه یافته‌ها به Chief.
13. Outcome Follow-up: فقط پس از افق زمانی و داده outcome، برچسب نتیجه ثبت شود.
14. Controlled Improvement: روش فقط با نسخه جدید، preregistration و آزمون مستقل تغییر کند.

## 6. استاندارد نمره‌دهی

سه کارنامه مستقل:

**الف) ابزار:** صحت ریاضی ۱۵؛ استحکام آماری ۲۰؛ ارزش پیش‌بینی OOS برابر ۲۵؛ سلامت زمانی ۱۵؛ ارزش اقتصادی خالص ۱۵؛ پایداری و بازتولیدپذیری ۱۰. بدون gateهای ضروری، NOT_RATED یا PROVISIONAL؛ نمره عالی از نبود داده ساخته نمی‌شود.

**ب) سیگنال/خانواده:** net expectancy، توزیع R، win rate با confidence interval، drawdown، tail risk، coverage و false-positive/false-negative؛ تفکیک خانواده، نماد، session، regime، خبر و horizon. سیگنال بدون outcome یا نمونه کافی PENDING/INSUFFICIENT_SAMPLE است. win rate بالا با expectancy منفی یا drawdown نامقبول عالی نیست.

**ج) فرایند سازمان:** provenance، پوشش اسکن، تکمیل وظایف، ثبت dissent، رعایت gateها، traceability و ارسال به Chief. این نمره با پیش‌بینی یا سوددهی مخلوط نمی‌شود.

رده‌ها: 95–100 ممتاز فقط با همه شواهد و کفایت نمونه؛ 90–94.99 بسیار قوی؛ 80–89.99 قابل توسعه؛ کمتر از 80 نیازمند اصلاح. هر gate بحرانی fail یا نبود داده حیاتی، BLOCKED/NOT_RATED مستقل از میانگین عددی.

## 7. اطلاع‌رسانی اجباری به مدیر ارشد
موارد اجباری: هر گزارش مدیر و candidate؛ هر ابزار/نسخه/کاربرد و پیشنهاد انتقال؛ نتیجه هر آزمایش حتی منفی؛ تمام ارزیابی‌های مستقل؛ گزارش روزانه/هفتگی کیفیت؛ incident داده و پوشش؛ dissent و اقدام اصلاحی.

مسیر احراز هویت‌شده GET /api/research/organization/chief/inbox گزارش‌های مدیران، self-audit، دفتر کیفیت هفتگی، شواهد OOS ابزارها، ارزیابی ابزارهای قطعه‌بندی‌شده، ارزیابی مستقل اختراعات، ارزیابی زنجیره علمی نهایی و رخدادهای candidate/outcome را تجمیع می‌کند. این inbox از نوع pull است؛ ایمیل، push یا پیام فوری پیاده‌سازی‌شده ادعا نمی‌شود. هر رجیستری ارزیابی جدیدی که بعداً افزوده شود نیز باید به این inbox متصل شود.

## 8. موانع واقعی عملیات بازار
1. provider مجاز و credentials برای market data و پوشش universe تأیید نشده است.
2. feed خبر و macro با timestamp/revision و مجوز ثبت نشده است.
3. spread/commission/slippage/swap واقعی و پوشش هزینه‌ها متصل نشده است.
4. داده order/quote/depth برای ادعای microstructure و market-maker footprint تضمین نشده است.
5. reviewer بیرونی واقعی با credential و COI verification فعال نشده؛ مدل داخلی به‌تنهایی استقلال بیرونی نیست.
6. external AI specialistها و calibration کامل نیستند.
7. repository مستقل هنوز ایجاد نشده؛ PR فعلی در مخزن مشترک موقت است.
8. CI باید روی آخرین commit تأیید شود.
9. deploy، هزینه ابری، انتقال repo یا انتشار عملیاتی به مجوز جداگانه نیاز دارد.

## 9. تعریف عملیاتی شدن
عبور به Shadow بازار فقط وقتی مجاز است که feedهای مجاز در health check واقعی سبز؛ coverage/freshness قابل سنجش؛ خبر/macro و هزینه‌ها provenanceدار؛ هر چهار خانواده در replay واقعی داده مستقل؛ مسیر manager → Chief inbox → evaluator → quality office end-to-end تست؛ candidateها به outcome ledger متصل؛ reviewer مستقل احراز هویت؛ پنج gate در holdout confirmatory عبور؛ CI آخرین HEAD سبز و audit امنیتی تکمیل شده باشد. این سند به‌تنهایی مجوز سیگنال زنده، بروکر یا معامله نیست.

## 10. تعهدات
پروژه مستقل از ELIA QUANT، ELIA98 و YK65 است. هیچ تغییری در پروژه‌های دیگر یا Railway انجام نمی‌شود. PR #15 تا بازبینی امنیت، جداسازی مخزن و مجوز صریح کاربر Draft می‌ماند. هیچ merge/deploy/real-money action انجام نمی‌شود. عنوان اداره یا نقش به معنی وجود نیروی انسانی یا provider متصل نیست؛ اتصال فقط با health check و credentials معتبر اعلام می‌شود. هدف سازمان candidateهای باکیفیت و ابزارهای علمی ممتاز است، نه حجم مصنوعی و گزارش تزئینی.
