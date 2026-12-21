# IMI — ممیزی کشف فرصت و اختراع فرضیه، کارهای قابل انجام بدون VPS
تاریخ: 2026-12-21

## محدوده و وضعیت ایمنی
- پروژه: Independent Market Intelligence — Autonomous Quantitative Research Lab (IMI).
- Branch: `independent-market-intelligence/bootstrap`؛ PR #15 همچنان Draft.
- این سند ممیزی کد فعلی و پیشنهاد آزمون/اصلاحات پژوهشی است؛ نتیجه سودآوری یا اعتبار پیش‌بینی را اثبات نمی‌کند.
- وضعیت عملیاتی: `SHADOW_RESEARCH_ONLY`؛ سیگنال‌دهی، order routing، بروکر، معامله و promotion خودکار غیرفعال.
- هیچ VPS، deploy، merge یا اتصال داده/بروکر انجام نشده؛ پروژه‌های ELIA QUANT، ELIA98 و YK65 خارج از دامنه‌اند.

## کد بررسی‌شده
`app/research/opportunity_intelligence.py`

### آنچه واقعاً پیاده شده
1. `discover_opportunities(snapshot)` چهار خانواده SCALP، SWING، MULTI_DAY و FUTURE_TURNING_POINT را روی snapshot اعتبارسنجی‌شده بررسی می‌کند.
2. سه خانواده اول از هم‌جهتی momentum کوتاه/بلند برای جهت تشخیصی BUY/SELL استفاده می‌کنند؛ نبود هم‌جهتی به WAIT می‌انجامد.
3. FUTURE_TURNING_POINT یک تشخیص بسیار محدود تغییر علامت momentum کوتاه‌مدت را می‌سنجد؛ این تشخیص به‌تنهایی «کف/سقف» یا برگشت قابل معامله را اثبات نمی‌کند.
4. امتیاز `diagnostic_priority_score` ترکیبی heuristic از alignment، شدت momentum نسبت به volatility و efficiency است؛ کد به‌درستی آن را probability یا win-rate معرفی نمی‌کند.
5. `invent_hypotheses` شش recipe ثابت DSL را روی خانواده‌های منتخب اعمال می‌کند. خروجی مشخصات declarative و غیرقابل اجراست؛ Python/SQL/shell تولید نمی‌کند و promotion را ممنوع اعلام می‌کند.
6. `evaluate_oos_trades` timestamp، ترتیب زمانی، date cluster، fold و تطبیق gross return با هزینه‌های spread/commission/slippage/swap را بررسی و net return را محاسبه می‌کند.

## شکاف‌ها و ریسک‌های پژوهشی شناسایی‌شده
1. **اختراع فرضیه هنوز ترکیب‌گر محدود است، نه کشف مستقل/تطبیقی:** شش recipe از پیش نوشته‌شده به‌صورت ثابت برای هر خانواده تولید می‌شوند؛ novelty واقعی، ضدتکرار در سطح کل دفتر، و تولید فرضیه بر اساس شواهد رد/قبول قبلی در این تابع دیده نمی‌شود.
2. **DSL فعلاً specification است:** نام‌هایی مانند `VOLATILITY_STATE`، `RANGE_BREAK`، `CHANGEPOINT_CONFIRMATION` و `EXPECTED_MOVE` در رشته‌های DSL آمده‌اند؛ این تابع آن‌ها را اجرا یا از داده محاسبه نمی‌کند. نباید ادعا شود فرضیه‌ها در این مرحله قابل backtest مستقیم هستند.
3. **Turning Point بسیار ابتدایی است:** تغییر علامت دو بازه momentum به‌تنهایی از noise، range-bound chop، زودهنگام‌بودن برگشت یا قیمت ورود/خروج واقعی تفکیک نمی‌کند؛ هیچ تایید ساختار قیمت یا معیار peak/trough مستقل در این discovery function وجود ندارد.
4. **امتیاز discovery بدون کالیبراسیون است:** ranking score را نمی‌توان به احتمال موفقیت، confidence یا درصد دقت تبدیل کرد.
5. **OOS trade evaluator ورودی مشاهده‌شده را reconcile می‌کند، نه صحت ساخت trade را:** این تابع به‌تنهایی اثبات نمی‌کند trade از داده‌ای که فقط تا زمان تصمیم در دسترس بوده ساخته شده، یا ورود/خروج با OHLC و قواعد از قبل ثبت‌شده قابل بازتولید است.
6. **توالی fold/date cluster هنوز اثبات استقلال آماری نیست:** وجود برچسب‌های fold و cluster به‌تنهایی تضمین نمی‌کند foldها واقعاً purged/embargo شده‌اند، clusterها مستقل‌اند یا هیچ selection leakage رخ نداده است.
7. **آستانه‌های شواهد باید در لایه assessment هم بررسی شوند:** در این فایل حداقل 30 معامله و 10 date cluster برای نمایش یک probability توصیفی تعریف شده، اما این حداقل‌ها جایگزین power analysis، multiplicity correction، کالیبراسیون یا validation مستقل نیستند.

## کارهای بعدی قابل انجام بدون VPS
### اولویت 1 — تست‌های fail-closed و contract
- آزمون snapshot کوتاه‌تر از 120 close، close غیرمثبت، داده NaN/Inf، timestamp بدون timezone و ورودی نامعتبر.
- آزمون اینکه discovery هیچ probability/win-rate/confidence یا سیگنال اجرایی تولید نکند.
- آزمون recipe DSL فقط specification است و به‌عنوان strategy executable پذیرفته نمی‌شود.
- آزمون deduplication بر اساس invention hash و حفظ provenance snapshot/family/grammar.
- آزمون OOS evaluator برای duplicate/overlap trades، هزینه منفی، net-return mismatch، cluster/fold نامعتبر و timestamp خارج از ترتیب.

### اولویت 2 — بازتولیدپذیری و ثبت پیش‌فرض
- تعریف schema نسخه‌دار برای hypothesis spec شامل baseline، feature windows، threshold source، costs، outcome definition و زمان ثبت.
- ثبت pre-registration قبل از مشاهده نتیجه holdout؛ immutable record و hash برای فرضیه، dataset manifest و experiment plan.
- تفکیک discovery sample، tuning/walk-forward، untouched temporal holdout و forward shadow observations؛ هیچ holdoutی برای tuning دوباره استفاده نشود.

### اولویت 3 — Turning Point به‌عنوان پژوهش، نه سیگنال
- تعریف outcome مستقل برای turning point (مثلاً peak/trough بعدی با horizon و excursion/ drawdown مشخص) و تعریف برچسب فقط با داده آینده در مرحله evaluation.
- بررسی false-positiveها در range/chop و تفکیک early reversal، confirmed reversal و continuation.
- آزمون baselineهای ساده و no-trade؛ هزینه‌ها و تأخیر تأیید باید لحاظ شوند.
- تا پیش از evidence gates، خروجی فقط candidate/research hypothesis باقی بماند.

### اولویت 4 — بررسی یکپارچگی زنجیره
- اطمینان از اینکه invention → preregistration → evaluation → assessment → independent review → Chief shadow decision، همه با ID/hash و timestamp قابل ردیابی‌اند.
- هر گسست provenance، داده ناقص یا evidence ناکافی باید به `REJECTED` یا `DEFERRED` منجر شود، نه promotion.
- گزارش‌های شبانه/هفتگی نباید sample کوچک، نتایج انتخاب‌شده یا recipe تکراری را به‌عنوان پیشرفت علمی قطعی معرفی کنند.

## مواردی که بدون VPS حل نمی‌شوند
- داده بازار دارای مجوز، provider credentials و snapshotهای واقعی مستقل.
- اجرای دائمی nightly/weekly در میزبان 24/7.
- untouched holdout و forward validation واقعی با spread/commission/slippage/swap بازار هدف.
- reviewer علمی/امنیتی بیرونی و replication مستقل.
- جداسازی فیزیکی repository و ممیزی شبکه/egress/secrets/backup روی زیرساخت واقعی.
- MT4/Alpari Demo و تست gateway/EA در محیط broker.

## تصمیم فعلی
- این ممیزی به معنی تأیید علمی یا readiness production نیست.
- هیچ روش یا recipe به معماری عملیاتی اضافه یا promote نمی‌شود.
- Gate ثابت: `SHADOW_RESEARCH_ONLY`; signal emission / broker / order routing / trading / automatic promotion = `DISABLED`.
- کار بعدی پیشنهادی: ابتدا تست‌های contract و provenance فوق را اضافه و در GitHub Actions اجرا کنیم؛ سپس بر اساس نتیجه، اصلاحات محدود و برگشت‌پذیر انجام شود.
