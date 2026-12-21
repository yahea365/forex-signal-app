# الحاکمیت و تکمیل کنترل‌شده سازمان IMI — IMI-ORG-CLOSURE-001
تاریخ: 2026-12-21
پروژه: Independent Market Intelligence — Autonomous Quantitative Research Lab
مخزن/شاخه فعلی: yahea365/forex-signal-app / independent-market-intelligence/bootstrap
وضعیت: GOVERNANCE BASELINE DOCUMENTED / SHADOW_RESEARCH_ONLY

> این سند مکمل معماری سازمانی، دفتر عملیاتی، ممیزی سرتاسری و منشور چهار ارزیاب است. این سند هیچ ادعایی درباره اتصال واقعی انسان/فروشنده، اجرای زمان‌بندی دائمی، اعتبار علمی یا آمادگی تولید ایجاد نمی‌کند.

## 1. تعریف نهایی سازمان
سازمان شامل چهار خانواده اصلی افق‌محور و یک خانواده مستقل هوش مصنوعیِ candidate-only است:
1. SCALP — افق اصلی M5.
2. SWING — افق اصلی H1.
3. MULTI_DAY — افق اصلی D1.
4. FUTURE_TURNING_POINT — تشخیص کف/سقف و تغییر رژیم؛ بدون سهمیه اجباری.
5. FAMILY-INDEPENDENT-AI-001 — خانواده پژوهش نامزدهای AI با چهار scope متناظر؛ افق معاملاتی پنجم نیست و رأی/وتو/مجوز اجرا ندارد.

سه مسیر تشخیص موجود عبارت‌اند از Technical/Statistical Scanner Suite، Opportunity Discovery و Turning-Point Detector. این مسیرها روی snapshot معتبر مشترک کار می‌کنند؛ استقلال آماری یا منبع داده برای آن‌ها ادعا نمی‌شود و خروجی‌شان evidence-only است.

## 2. زنجیره پاسخگویی و اختیار
| نقش | شناسه | پاسخگو به | اختیار مجاز | اختیار ممنوع |
|---|---|---|---|---|
| مالک پروژه | PROJECT-OWNER-001 | — | تصویب هزینه، تغییر برگشت‌ناپذیر، انتشار و فعال‌سازی | واگذاری ضمنی مجوز با سکوت |
| سرپرست کل | ORG-SUPERVISOR-001 | مالک | هماهنگی ظرفیت، سلامت و اولویت | تغییر نتیجه علمی |
| Chief Decision Engineer | CHIEF-DECISION-ENGINEER-001 | مالک | داوری Shadow، ثبت dissent و ارجاع | رأی اکثریت، دورزدن gate، معامله |
| Super-Trader Synthesizer | SUPER-TRADER-SYNTHESIZER-001 | Chief | نقشه سناریو بین افق‌ها | سیگنال، سفارش یا veto |
| مدیر هر خانواده | FAMILY-MANAGER-[FAMILY] | سرپرست/Chief | کنترل گزارش و شواهد خانواده | قرض‌گرفتن شواهد یا سیاست خروج خانواده دیگر |
| Data Steward | DATA-STEWARD-001 | سرپرست | provenance، freshness، کیفیت و مجوز ثبت‌شده | اعطای مجوز vendor |
| Quant Statistician | QUANT-STATISTICIAN-001 | Chief | طراحی آزمون، OOS، calibration و uncertainty | ادعای عملکرد از in-sample |
| News/Macro و Cross-Asset | NEWS-MACRO-001 / CROSS-ASSET-001 | Chief | context زمان‌مند و قابل‌ردیابی | veto عمومی |
| Risk/Exit Owner هر خانواده | RISK-EXIT-[FAMILY] | مدیر همان خانواده | طرح پژوهشی SL/TP و هزینه | sizing یا order execution |
| Invention Evaluator | INVENTION-EVALUATOR-001 | Chief | غربال اولیه evidence-intake | گواهی نهایی علمی |
| Independent Scientific Reviewer | INDEPENDENT-SCIENTIFIC-REVIEWER-001 | زنجیره نهایی علمی | بازبینی blind/adversarial مستقل | ارزیابی اختراع خود |
| Nightly Evaluator | NIGHTLY-EVALUATOR-001 | Chief | ممیزی مرحله‌ای و گزارش | تغییر روش/پارامتر |
| Weekly Quality Office | WEEKLY-QUALITY-OFFICE-001 | مالک/Chief | سنجش فرایند و قابلیت ردیابی | امتیازدهی دقت/سودآوری یا اجرای خودکار اصلاح |
| Security/MLOps | SECURITY-MLOPS-001 | مالک | کنترل دسترسی، شبکه، استقرار پس از مجوز | فعال‌سازی provider یا production بدون مجوز |

نقش‌ها شناسه‌های سازمانی‌اند؛ وجود شناسه در کد به معنی انتصاب انسان مستقل یا ارائه‌دهنده واقعی نیست. تعارض منافع، نبود reviewer دوم یا نبود شواهد باید صریح ثبت شود.

## 3. مسئولیت‌های خانواده‌ها
هر مدیر خانواده موظف است: (الف) snapshot و lineage را کنترل کند؛ (ب) اسکنرهای مجاز همان خانواده را اجرا/ثبت کند؛ (ج) خروجی‌های ناقص، دیررس، تکراری یا متناقض را علامت بزند؛ (د) سناریوی پایه، جایگزین و ابطال را ارائه کند؛ (هـ) طرح خروج و هزینه خالص مختص خانواده را ضمیمه کند؛ (و) dissent و abstention را حفظ کند؛ (ز) گزارش نسخه‌دار را به Chief تحویل دهد.
- SCALP: تازگی M5، spread، liquidity، session، latency و هزینه لحظه‌ای.
- SWING: ساختار H1، اصلاح/ادامه، retest، regime و هزینه نگهداری.
- MULTI_DAY: ساختار D1، نرخ‌ها/بین‌بازار، gap، swap و ریسک آخر هفته.
- FUTURE_TURNING_POINT: ناحیه احتمالی کف/سقف، تأیید اولیه/ساختاری، ابطال و شواهد مخالف؛ هیچ نقطه‌ای قطعی نامیده نمی‌شود.
- Independent AI: فقط candidate packet با lineage، provider/model identity و review ledger؛ هیچ اختیار خانواده اصلی را به ارث نمی‌برد.

## 4. قرارداد تحویل و چرخه تصمیم
1. Data Steward فقط snapshot دارای منبع، مجوز، timestamp، checksum و coverage را ثبت می‌کند.
2. هر سه مسیر تشخیص به‌صورت موازی شواهد خود را ثبت می‌کنند؛ عدم دسترسی به داده/اسکنر به GAP، PARTIAL، NO_DATA یا ABSTAIN منتهی می‌شود.
3. هر خانواده گزارش مستقل خود را می‌سازد؛ سهمیه یا اکثریت، جایگزین شواهد نیست.
4. مدیر خانواده بسته را به Chief می‌فرستد؛ Chief هم‌زمانی snapshotها، dissent، هزینه و پنج gate را بازبینی می‌کند.
5. Super-Trader فقط سناریوهای افق‌ها را کنار هم قرار می‌دهد؛ اختلاف افق‌ها حذف یا با رأی حل نمی‌شود.
6. candidate اختراع ابتدا به غربال مقدماتی می‌رود؛ سپس فقط در صورت کفایت شواهد به زنجیره blind/adversarial و آزمون sandbox مجزا ارجاع می‌شود.
7. Nightly Evaluator چرخه و گزارش‌ها را ممیزی می‌کند؛ Weekly Quality Office روند فرایند و پیگیری اقدام‌ها را بررسی می‌کند.
8. همه تصمیم‌ها، عدم‌تصمیم‌ها، خطاها و اصلاحات باید append-only، دارای شناسه و قابل replay باشند.

## 5. دروازه‌های علمی و وضعیت‌های مجاز
هر روش/مدل/پارامتر باید پیش‌ثبت (preregister) شود و پنج gate را جداگانه بگذراند:
1. ریاضی/منطقی: تعریف، واحدها، فرض‌ها، حدود و امکان ابطال.
2. آماری: کفایت نمونه، وابستگی، توان آزمون، multiple testing و uncertainty.
3. اطلاعاتی/OOS: جلوگیری از leakage، جداسازی داده و آزمون خارج از نمونه دست‌نخورده.
4. زمانی: ترتیب زمانی، point-in-time correctness، replay و پایداری walk-forward.
5. اقتصادی: spread، commission، slippage، swap، gap، latency و هزینه واقعی.

وضعیت‌های حداقلی: PROPOSED، PRE_SCREENED، INSUFFICIENT_EVIDENCE، REVISE، REJECTED، SANDBOX_ONLY، PASS_ALL_GATES_PENDING_HUMAN_REVIEW، APPROVED_FOR_RESEARCH_REPLICATION. هیچ وضعیت این سند به‌تنهایی مجوز production، سیگنال یا معامله نیست. «PASS» فقط وقتی مجاز است که هر پنج gate رسید مستقل قابل بازیابی داشته باشند.

## 6. ظرفیت پژوهشی و معیار کیفیت
اهداف روزانه فقط ظرفیت کشف/غربال‌اند: SCALP حدود ۲۰–۲۵، SWING حدود ۳–۵، MULTI_DAY حدود ۱–۲ فرصت بالقوه؛ FUTURE_TURNING_POINT بدون سهمیه. کمبود فرصت هرگز با پایین‌آوردن معیار یا ساخت candidate جبران نمی‌شود.
هدف Win Rate بالاتر از ۷۰٪ صرفاً فرضیه/هدف پژوهشی است و باید روی OOS مستقل، با فاصله اطمینان، expectancy خالص مثبت، توزیع R، drawdown، coverage و false-positive rate سنجیده شود؛ هیچ تضمینی نیست. تا قبل از calibration مستقل، confidence عددی null می‌ماند.

## 7. ممیزی، گزارش و پیگیری
- Nightly: پیش‌فرض روزانه ۲۲:۳۰ در IMI_TIMEZONE (پیش‌فرض Europe/Berlin).
- Weekly: پیش‌فرض یکشنبه ۲۰:۰۰ در همان timezone.
- گزارش کم‌نمونه باید PROVISIONAL/INSUFFICIENT_SAMPLE بماند؛ فرایند خوب معادل دقت پیش‌بینی نیست.
- هر یافته اصلاحی باید owner، severity، evidence، due condition، status و verification receipt داشته باشد. بستن اقدام فقط با آزمون/شاهد مستقل انجام می‌شود؛ پیشنهاد به‌تنهایی بسته‌شدن نیست.
- تحویل فعلی Chief Inbox از نوع pull-based است؛ ایمیل/push ادعا نمی‌شود.

## 8. ماتریس وضعیت پیاده‌سازی
| حوزه | وضعیت مستند | شرط تکمیل واقعی |
|---|---|---|
| چارت چهار خانواده + خانواده AI | قرارداد/کد اولیه موجود | بازبینی نقش‌ها و انتصاب reviewer واقعی |
| سه مسیر تشخیص | در manifest ثبت | تأیید مالک برای نگاشت سه سیستم |
| مدیران و دفترهای خانواده | API/ledger موجود | آزمون سناریوی end-to-end و داده واقعی مجاز |
| اختراع و ارزیابی مقدماتی | موجود | reviewer بیرونی و final scientific chain |
| ارزیابی شبانه/هفتگی | scheduler و ledger موجود | اجرای پایدار میزبان و replay/restore |
| Signal path evaluation | سرویس provenance-gated موجود | feed مجاز پس از سیگنال و outcome مستقل |
| AI specialist client | قرارداد/client موجود | gateway واقعی، route/capability test، calibration receipt و مجوز vendor |
| امنیت شبکه | بخشی از hardening کانتینر | egress firewall/DNS enforcement و red-team |
| بسته VPS | Docker/Compose آماده | VPS مجاز، SSH/TLS/firewall/backup restore و پذیرش سلامت |
| جداسازی مخزن | انجام نشده | مقصد مستقل و مجوز انتقال |
| اعتبار علمی/اقتصادی | اثبات نشده | preregistered OOS/holdout و replication مستقل |

## 9. معیار خروج از مرحله سازمانی
مرحله «طراحی و مستندسازی سازمان» زمانی بسته می‌شود که چارت، مالکیت، مرز اختیار، قراردادهای تحویل، پنج gate، چرخه گزارش، دفترهای ممیزی و فهرست blockers در اسناد مرجع یکسان باشند. این مرحله از نظر اسناد در این سند یکپارچه شده است؛ اما بسته‌شدن مهندسی/عملیاتی/علمی منوط به اجرای آزمون و رفع شروط جدول بخش ۸ است.

## 10. ممنوعیت‌های پایدار
- وضعیت فعلی SHADOW_RESEARCH_ONLY.
- signal_emission، broker، order_routing، trading و automatic_promotion غیرفعال.
- هیچ اتصال/تغییری به ELIA QUANT، ELIA98، YK65، Railway یا Render.
- هیچ provider، داده دارای مجوز، gateway، VPS، هزینه یا secret بدون انتخاب و مجوز صریح.
- PR #15 باز و Draft می‌ماند؛ merge و deployment انجام نمی‌شود.
- هیچ عنوان نظری به‌عنوان روش پیاده‌سازی‌شده، آزموده یا اثبات‌شده معرفی نمی‌شود.

## 11. اقدامات بعدی به ترتیب وابستگی
1. تأیید مالک درباره نگاشت سه مسیر تشخیص و چارت پنج‌خانواده‌ای.
2. ایجاد مخزن مستقل خصوصی و انتقال قابل‌بازگشت با حفظ تاریخچه؛ تا آن زمان این branch فقط محل موقت است.
3. اجرای CI روی HEAD نهایی و ثبت همه jobها؛ CI قدیمی به HEAD جدید تعمیم داده نمی‌شود.
4. انتخاب reviewer علمی/امنیتی مستقل و ثبت تعارض منافع.
5. تأمین مجوز و dataset واقعی point-in-time و طراحی OOS/holdout preregistered.
6. انتخاب gateway/vendor و تکمیل capability، calibration, privacy و cost controls؛ تا آن زمان NOT_CONNECTED.
7. پس از تأیید جداگانه زیرساخت، VPS را provision و runbook را با Shadow smoke test اجرا کنید.
8. فقط پس از تکمیل همه reviewها و مجوز release، درباره هر مرحله عملیاتی تصمیم مستقل گرفته شود.

**نتیجه:** سازمان از نظر طراحی حاکمیت و مستندسازی در یک baseline منسجم ثبت شد؛ این نتیجه را نباید با آماده‌بودن production یا اعتبار علمی اشتباه گرفت.
