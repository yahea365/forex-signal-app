# دفتر ثبت یکپارچه ممیزی IMI — 2026-12-27

> وضعیت: این سند ابتدا به‌عنوان خط مبنای ممیزی ثبت شد؛ وضعیت تاریخی آن با بخش «آخرین استقرار و آزمون عملیاتی تأییدشده» در انتهای سند به‌روزرسانی و تکمیل شده است.
>
> مخزن: `yahea365/forex-signal-app`  
> شاخه مبنا: `independent-market-intelligence/bootstrap`  
> Commit مبنای ممیزی: `0ec993f274763dfbf08922e58903894deea1d5a4`  
> این سند برای پیگیری اصلاحات بعدی است و جایگزین ممیزی تکمیلی فایل‌به‌فایل یا آزمون مجدد محیط زنده نیست.

## 1. جمع‌بندی مدیریتی

**نتیجه جاری:** نسخه شاخه اصلاحات روی VPS اختصاصی در حالت Shadow Research مستقر شده است. Backend، داشبوردها، پیکربندی مشاور محلی Qwen و ماندگاری سرویس پس از پایان Runner آزمون شده‌اند؛ معامله و انتشار سیگنال همچنان غیرفعال‌اند. سامانه هنوز برای بهره‌برداری زنده آماده نیست: ۶ مانع و ۷ هشدار در Readiness باقی است.

آمادگی برای شروع طراحی اصلاحات و نوشتن تست‌های بازدارنده وجود دارد؛ اما هر اصلاح باید پس از بازبینی فایل‌ها و مسیرهای دقیق در همان شاخه انجام شود. هیچ سیگنال زنده یا معامله زنده نباید بر اساس این ممیزی فعال شود.

### وضعیت دامنه ممیزی

- در بررسی قبلی، مخزن شامل 551 فایل گزارش شده بود.
- بررسی ساختاری و مسیرهای بحرانی انجام شده است؛ **خواندن خط‌به‌خط تمام 551 فایل تأیید نشده است.**
- آزمون فیزیکی کامل تمام سرویس‌های VPS و همه دستگاه‌ها/نسخه‌های Android انجام نشده است.
- Commit مبنا در زمان ثبت این گزارش همان SHA بالاست؛ پیش از هر اصلاح باید HEAD شاخه دوباره خوانده و اختلاف آن با این مبنا بررسی شود.
- آخرین مجموعه آزمون Python: 1,131 تست موفق با 1 هشدار؛ Workflow YAML، Dependency Audit و Source Package نیز موفق‌اند. Android Debug Build و WebView Playwright در PR نیز موفق‌اند. این نتایج به‌تنهایی آمادگی معاملاتی زنده را ثابت نمی‌کنند.

## 2. یافته‌های بحرانی و امنیتی

### IMI-001 — دور زدن تأیید Chief در مسیر تولید محلی Android
- شدت: **بحرانی**
- مشاهده: مسیر تولید محلی Android می‌تواند سیگنال را با وضعیت `ACTIVE_RULE_BASED_SIGNAL` ثبت کند، بدون آنکه تأیید نهایی Chief برای آن اثبات شده باشد. مسیر محلی همچنین می‌تواند سیگنال تأییدنشده را وارد حساب Paper Trading کند.
- خطر: نقض حاکمیت سازمانی، نمایش یا معامله آزمایشی سیگنال تأییدنشده.
- اصلاح موردنیاز: یک دروازه تأیید مرکزی و غیرقابل دور زدن برای تمام منشأهای سیگنال؛ وضعیت‌های پیشنهادی شامل `PENDING_CHIEF`، `APPROVED`، `REJECTED`؛ Paper Trading فقط سیگنال دارای شناسه و مدرک تأیید معتبر را بپذیرد. مسیر local نباید مجوز مستقل ایجاد کند.
- معیار پذیرش: تست منفی ثابت کند هیچ سیگنال محلی، rule-based، API یا AI بدون تأیید معتبر Chief وارد فهرست فعال یا Paper Trading نمی‌شود؛ تصمیم Chief قابل ممیزی و دارای زمان/شناسه باشد.

### IMI-002 — ارسال توکن API به میزبان عمومی دلخواه در Native Bridge
- شدت: **بحرانی امنیتی**
- مشاهده: Native Bridge امکان ارسال توکن API به مقصد HTTPS عمومی انتخاب‌شده را دارد؛ محدودسازی مسیر API وجود دارد، اما allowlist دقیق میزبان مقصد احراز نشده است.
- خطر: افشای توکن و دسترسی غیرمجاز به API.
- اصلاح موردنیاز: allowlist دقیق scheme/hostname/port؛ منع redirect به مقصد خارج از allowlist؛ عدم ارسال توکن در URL یا log؛ محدودسازی egress و اعتبارسنجی TLS؛ حذف امکان انتخاب مقصد دلخواه از سمت محتوای غیرقابل اعتماد.
- معیار پذیرش: تست مقصد مجاز موفق و تست میزبان ناشناس، زیردامنه مشابه، redirect خارجی، HTTP ناامن و URLهای دستکاری‌شده رد شود؛ هیچ توکنی در درخواست ردشده یا log ظاهر نشود.

### IMI-003 — اعتبارسنجی نادرست timestamp آینده در quote
- شدت: **بالا**
- مشاهده: در مسیر دریافت quote، timestamp آینده با `max(0, ...)` سن صفر می‌گیرد و می‌تواند به‌اشتباه تازه تشخیص داده شود. در Android نیز timestamp کندل آینده در یک بازه زمانی پذیرفته می‌شود.
- خطر: داده آینده/نامعتبر به‌عنوان داده تازه وارد تحلیل شود.
- اصلاح موردنیاز: رد timestamp جلوتر از زمان مرجع با تلورانس محدود و مستند؛ جداسازی clock skew از داده نامعتبر؛ اعمال یک سیاست مشترک backend و Android.
- معیار پذیرش: تست timestamp گذشته معتبر، مرزی، آینده جزئی و آینده بزرگ؛ هر timestamp آینده خارج از تلورانس رد شود و هرگز تازگی صفر/مثبت مصنوعی نگیرد.

### IMI-004 — مسیر احراز هویت/محدودسازی مقصد کامل نیست
- شدت: **بالا**
- مشاهده: محدودسازی مسیر API وجود دارد اما محدودیت میزبان مقصد برای Native Bridge به‌صورت allowlist دقیق اثبات نشده است.
- اصلاح و معیار پذیرش: هم‌راستا با IMI-002؛ بررسی جداگانه تمام نقاطی که header یا token را forward می‌کنند و تست امنیتی redirect/DNS/egress.

## 3. صحت منطق سازمانی و بازار

### IMI-005 — ناسازگاری نگاشت تایم‌فریم خانواده‌ها
- شدت: **بالا**
- مشاهده: منشور سازمانی و `director.py` این نگاشت را تعریف می‌کنند:
  - SCALP = M5
  - SWING = H1
  - MULTI-DAY = D1
  - FUTURE TURNING POINT = M15

  اما `trading_signal_api.py` و مسیر local Android نگاشت متفاوتی دارند:
  - SCALP = M5
  - SWING = M15
  - MULTI-DAY = H1
  - FUTURE TURNING POINT = D1
- خطر: تحلیل و سیگنال به خانواده اشتباه نسبت داده شود و تصمیم‌های سازمانی ناسازگار شوند.
- اصلاح موردنیاز: یک منبع حقیقت واحد برای نگاشت خانواده/تایم‌فریم؛ مصرف آن در backend، Android، API و مستندات؛ حذف نگاشت‌های تکراری فقط پس از بررسی وابستگی‌ها.
- معیار پذیرش: تست قراردادی مشترک برای هر چهار خانواده در تمام مسیرها؛ هیچ اختلافی میان منشور، Director، API و Android باقی نماند.

### IMI-006 — گزارش تکمیل اسکن بدون اجرای اسکن واقعی
- شدت: **بالا**
- مشاهده: مسیر محلی Android بدون انجام اسکن واقعی، وضعیت را همواره `COMPLETED` با `completed_scans: 12` و `failed_scans: 0` گزارش می‌کند.
- خطر: داشبورد و گزارش‌های مدیریتی وضعیت کاذب موفقیت نشان دهند.
- اصلاح موردنیاز: تولید وضعیت از نتایج واقعی هر اسکن؛ تفکیک `NOT_RUN`، `RUNNING`، `COMPLETED`، `PARTIAL` و `FAILED`؛ ثبت تعداد موفق/ناموفق واقعی.
- معیار پذیرش: وقتی اسکن اجرا نشده، completed برابر صفر و وضعیت NOT_RUN باشد؛ خطاها در آمار پنهان نشوند؛ تست با 0/1/12 اسکن و شکست جزئی.

### IMI-007 — داده تازه و قابلیت تولید سیگنال در اجرای اخیر تأیید نشد
- شدت: **بالا / مانع عملیاتی**
- مشاهده در اجرای VPS گزارش‌شده در 2026-12-27: BiQuote چهار quote ارائه کرد اما صفر quote تازه بود؛ اسکن EURUSD در هر چهار خانواده به علت کندل تکمیل‌شده کهنه یا timestamp آینده نامعتبر `FAILED_CLOSED` شد؛ چهار درخواست تولید سیگنال، صفر سیگنال فعال داشتند و به‌علت نبود quote تازه متوقف شدند.
- تفسیر: این رخداد به‌تنهایی خرابی BiQuote را ثابت نمی‌کند؛ روز یکشنبه و تعطیلی بازار فارکس می‌تواند علت نبود quote تازه باشد.
- اصلاح/بررسی: تعریف روشن ساعات بازار و تعطیلات؛ ثبت منبع، زمان دریافت، زمان بازار، سن داده و علت رد؛ بررسی جداگانه ساعت سرور و clock skew.
- معیار پذیرش: داده کهنه/آینده هرگز به سیگنال فعال منجر نشود؛ در زمان بسته بودن بازار وضعیت «بازار بسته/داده تازه در دسترس نیست» شفاف باشد، نه خرابی کاذب یا موفقیت کاذب.

### IMI-008 — کیفیت داده Yahoo و جایگاه آن در معماری
- شدت: **متوسط / نیازمند تصمیم معماری**
- مشاهده: در گزارش اجرا، Yahoo EURUSD دارای 12 ردیف نامعتبر از 261 بود؛ DXY داده تاریخی دریافت کرده است. Yahoo قبلاً از مسیر اصلی نسخه 1.2.0 حذف شده، اما مسیرهای اختیاری/قدیمی آن در کد یا تست‌ها دیده می‌شوند.
- خطر: ورود داده نامعتبر یا بازگشت ناخواسته Yahoo به مسیر اصلی به‌عنوان fallback.
- اصلاح موردنیاز: تأیید مسیرهای مصرف Yahoo؛ نگه داشتن آن خارج از مسیر اصلی مگر با مجوز و قرارداد داده مشخص؛ اعتبارسنجی ردیف‌ها و علامت‌گذاری داده تاریخی.
- معیار پذیرش: هیچ fallback بی‌اعتبار یا اعلام‌نشده‌ای در مسیر تولید سیگنال وجود نداشته باشد؛ منبع هر سری داده قابل ردیابی باشد.

## 4. هوش مصنوعی و حاکمیت

### IMI-009 — اتصال عملیاتی خانواده پنجم به چهار مدیر اثبات نشده
- شدت: **بالا / شکاف قابلیت**
- مشاهده: خانواده پنجم در ساختار سازمانی تعریف شده، اما اتصال عملیاتی دائمی Qwen/Ollama به مدیران چهار خانواده در کد بررسی‌شده اثبات نشد. در Runtime log، مولد AI مستقلی به Groq با مدل `openai/gpt-oss-120b` وصل بوده است.
- خطر: اختلاف بین منشور و رفتار واقعی Runtime؛ ابهام در منشأ پیشنهادهای AI و سطح دسترسی.
- اصلاح موردنیاز: تعریف رابط مشاوره‌ای روشن برای Qwen/Ollama و مشاور خارجی؛ ارسال گزارش به مدیران و Chief؛ عدم اعطای اختیار انتشار سیگنال، تغییر کد، افزودن ابزار یا معامله زنده.
- معیار پذیرش: لاگ قابل ممیزی نشان دهد هر مشاوره از کدام مدل/نسخه آمده، به کدام مدیر تحویل شده و Chief چه تصمیمی گرفته است؛ AI نتواند به‌تنهایی سیگنال را فعال یا کد/ابزار را تغییر دهد.

### IMI-010 — تعداد نقش‌ها معادل تعداد مدل‌های مستقل نیست
- شدت: **اطلاع‌رسانی / جلوگیری از ادعای نادرست**
- مشاهده: 48 مسیر نقش/خانواده در ساختار دیده شده؛ این عدد به معنی 48 مدل مستقل نیست.
- اقدام: داشبورد و مستندات تعداد نقش‌ها، سرویس‌ها، مدل‌های واقعی و instanceهای فعال را جداگانه نمایش دهند.

### IMI-011 — هزینه فراخوانی مدل خارجی پیکربندی نشده
- شدت: **متوسط**
- مشاهده: هزینه فراخوانی مدل خارجی `NOT_CONFIGURED` گزارش شده است.
- اصلاح موردنیاز: ثبت مصرف و هزینه یا محدودیت بودجه/سهمیه؛ اگر هزینه قابل محاسبه نیست، صریحاً «نامشخص» نمایش داده شود و ادعای هزینه صفر نشود.
- معیار پذیرش: هر فراخوانی خارجی دارای provider/model/token usage/cost status باشد.

### IMI-012 — Workflow ممیزی Qwen با سیاست هفتگی هم‌راستا نیست
- شدت: **بالا عملیاتی**
- مشاهده: Workflow ممیزی Qwen با Pushهای مرتبط فعال می‌شود، نه صرفاً هفته‌ای یک‌بار؛ timeout آن تا 360 دقیقه است؛ اجرای اخیر لغو شده است.
- سیاست مصوب کاربر: Qwen باید روشن بماند؛ ممیزی AI فقط هفتگی؛ ممیزی شبانه روزانه بر عهده Chief باشد.
- اصلاح موردنیاز: تغییر trigger و محدودیت اجرا مطابق سیاست مصوب، پس از بررسی workflow و اثرات؛ ممیزی سنگین مجدداً بدون اجازه اجرا نشود.
- معیار پذیرش: اجراهای Qwen فقط در برنامه هفتگی مصوب یا اجرای دستی مجاز انجام شوند؛ Chief nightly audit مستقل باقی بماند؛ هیچ خاموش‌سازی Qwen رخ ندهد.

## 5. داده، پایگاه داده و زیرساخت

### IMI-013 — یکپارچگی عملیاتی PostgreSQL/Redis اثبات نشده
- شدت: **بالا / بدهی معماری**
- مشاهده: PostgreSQL و Redis نصب و تست پایه اتصال/خواندن‌نوشتن شده‌اند، اما دفاتر و رجیستری‌های عملیاتی عمدتاً SQLite هستند؛ استفاده یکپارچه تمام دفاتر از PostgreSQL/Redis اثبات نشده است.
- خطر: چند منبع حقیقت، ناسازگاری state و دشواری بازیابی.
- اصلاح موردنیاز: نقشه‌برداری مالکیت هر داده و منبع حقیقت؛ مهاجرت مرحله‌ای فقط با طرح سازگاری، backup و rollback؛ حفظ SQLite تا اثبات جایگزین.
- معیار پذیرش: برای هر دفتر مشخص باشد کجا نوشته و خوانده می‌شود؛ تست consistency و restart/recovery موفق باشد؛ هیچ مهاجرت مخرب یا حذف پایگاه داده بدون مجوز.

### IMI-014 — پشتیبان‌گیری خارج از سرور تنظیم نشده
- شدت: **بالا**
- مشاهده: Backup شامل PostgreSQL dump و 35 SQLite DB و retention چهارده‌روزه گزارش شده؛ offsite backup تنظیم نشده است.
- خطر: از دست رفتن هم‌زمان سرور و نسخه‌های پشتیبان.
- اصلاح موردنیاز: طراحی مقصد خارج از VPS با رمزنگاری، کنترل دسترسی و سیاست retention؛ ابتدا برآورد هزینه و اخذ تأیید کاربر.
- معیار پذیرش: backup خارج از سرور با گزارش موفقیت/شکست و آزمون بازیابی واقعی قابل اثبات باشد.

### IMI-015 — Redis queue در backup فعلی پوشش داده نشده
- شدت: **متوسط تا بالا، وابسته به نقش Redis**
- مشاهده: Redis queue در backup گزارش‌شده وجود ندارد.
- اصلاح موردنیاز: تعیین اینکه Redis cache است یا صف/داده پایدار؛ اگر queue دارای کارهای غیرقابل‌بازسازی است، persistence یا طراحی بازیابی مناسب.
- معیار پذیرش: پس از restart/restore، هیچ کار ضروری بی‌صدا گم نشود؛ اگر Redis صرفاً cache است، این تصمیم مستند شود.

### IMI-016 — آزمون بازیابی کامل (Restore Drill) اثبات نشده
- شدت: **بالا**
- مشاهده: وجود backup موفق گزارش شده، اما restore drill کامل اثبات نشده است.
- اصلاح موردنیاز: بازیابی در محیط جداگانه و کنترل‌شده؛ ثبت زمان بازیابی و صحت SQLite/PostgreSQL/configuration.
- معیار پذیرش: restore end-to-end با گزارش قابل بازتولید موفق شود؛ هرگز روی داده عملیاتی اصلی آزمایش مخرب انجام نشود.

### IMI-017 — وضعیت Prometheus و Node Exporter ناموفق گزارش شده
- شدت: **متوسط تا بالا**
- مشاهده: در آخرین خروجی کنترل سرویس، Prometheus و Node Exporter با وضعیت `failed` گزارش شده‌اند؛ Grafana و دیگر سرویس‌ها قبلاً نصب/بررسی شده بودند.
- اصلاح موردنیاز: بررسی read-only وضعیت systemd، لاگ، پورت، مسیر داده و پیکربندی scrape پیش از هر restart یا تغییر.
- معیار پذیرش: هر دو سرویس active و endpointهای metrics قابل دسترس باشند؛ targetها در Prometheus سالم گزارش شوند.

## 6. امنیت، حراست و حفاظت اطلاعات

### IMI-018 — واحد مستقل حراست سازمانی در ساختار اجرایی یافت نشد
- شدت: **بالا / شکاف حاکمیتی**
- مشاهده: در فایل‌های بررسی‌شده، واحد مستقل حراست با مسئولیت RBAC، access audit، DLP و incident response احراز نشد.
- اصلاح موردنیاز: افزودن واحد حراست به منشور و ساختار اجرایی، با مسئولیت پایش دسترسی، حفاظت اسرار، ثبت رخداد، جلوگیری از نشت، پاسخ به رخداد و گزارش‌دهی به Chief؛ حراست نباید مجوز تغییر کد یا معامله زنده داشته باشد.
- معیار پذیرش: ماتریس مسئولیت‌ها، دسترسی‌ها، رخدادها و گزارش حراست مستند و قابل تست باشد.

### IMI-019 — allowlist برنامه‌ای جایگزین کنترل خروجی شبکه نیست
- شدت: **بالا امنیتی**
- مشاهده: allowlist در سطح برنامه به‌تنهایی کنترل DNS و egress firewall نیست.
- اصلاح موردنیاز: طراحی سیاست خروجی شبکه با حداقل دسترسی، DNS معتبر، مقصدهای مجاز و ثبت رخداد؛ اعمال تغییرات شبکه فقط پس از طرح rollback و مجوز.
- معیار پذیرش: مقصدهای غیرمجاز از لایه شبکه نیز مسدود شوند و مسیرهای مجاز مستند باشند.

### IMI-020 — به‌روزرسانی HTML Android فاقد امضای مستقل ناشر احراز شده
- شدت: **بالا امنیت زنجیره تأمین**
- مشاهده: هش SHA-256 از همان Manifest/منبع به‌روزرسانی دریافت می‌شود، نه از امضای مستقل ناشر.
- خطر: اگر منبع و manifest هم‌زمان دستکاری شوند، هش به‌تنهایی اصالت را تضمین نمی‌کند.
- اصلاح موردنیاز: امضای دیجیتال manifest یا artifact با کلید عمومی pinشده در برنامه؛ مدیریت چرخش کلید و جلوگیری از downgrade.
- معیار پذیرش: artifact دستکاری‌شده، manifest جعلی و نسخه قدیمی رد شوند؛ امضای معتبر تنها معیار پذیرش باشد.

### IMI-021 — بررسی کامل تاریخچه اسرار مخزن تکمیل نشده
- شدت: **بالا / نیازمند بررسی**
- مشاهده: مخزن عمومی گزارش شده است؛ عمومی بودن به‌تنهایی اثبات افشای secret نیست. بررسی کامل تاریخچه Git برای اسرار در این ممیزی تأیید نشده است.
- اصلاح موردنیاز: اسکن secret history و workflow logs؛ در صورت کشف secret، revoke/rotate و پاک‌سازی امن مطابق رویه؛ هرگز مقدار secret در گزارش منتشر نشود.
- معیار پذیرش: گزارش اسکن با نتیجه و محدوده مشخص؛ اسرار افشاشده باطل و جایگزین شده باشند.

## 7. Paper Trading

### IMI-022 — دفتر Paper Trading محلی از دفتر مرکزی جداست
- شدت: **متوسط تا بالا**
- مشاهده: حساب محلی 100 دلار و 0.01 lot در localStorage ذخیره می‌شود و یکپارچگی آن با دفتر مرکزی اثبات نشده است.
- اصلاح موردنیاز: تعیین منبع حقیقت واحد برای ledger؛ ثبت شناسه سیگنال تأییدشده و رویدادهای معامله؛ عدم حذف/جایگزینی سابقه قبلی.
- معیار پذیرش: همگام‌سازی و بازیابی بدون رکورد تکراری یا گم‌شده؛ هر معامله قابل ردیابی تا سیگنال تأییدشده باشد.

### IMI-023 — محاسبه P&L محلی هزینه‌های معاملاتی را لحاظ نمی‌کند
- شدت: **بالا برای اعتبار ارزیابی**
- مشاهده: کمیسیون، Swap و Slippage در P&L محلی کسر نمی‌شوند.
- اصلاح موردنیاز: مدل‌سازی spread، commission، swap و slippage با مقادیر واقعی/قابل تنظیم و ثبت فرض‌ها؛ تفکیک gross و net P&L.
- معیار پذیرش: نتایج net پس از هزینه‌ها محاسبه شوند؛ نبود داده هزینه با برچسب تخمینی/نامشخص مشخص شود.

### IMI-024 — پایش معاملات باز وابسته به باز بودن صفحه است
- شدت: **متوسط تا بالا**
- مشاهده: به‌روزرسانی معامله باز به باز بودن صفحه وابسته است.
- خطر: وضعیت معاملات در پس‌زمینه یا پس از بستن برنامه به‌روز نشود.
- اصلاح موردنیاز: موتور پایش سمت سرور یا worker پایدار با ثبت رویداد؛ UI صرفاً نمایش‌دهنده باشد.
- معیار پذیرش: بستن/بازکردن برنامه، قطع اتصال و راه‌اندازی مجدد باعث توقف یا دوباره‌شماری رویدادها نشود.

## 8. پوشش علوم بازار و پژوهش

### IMI-025 — ابزارهای پژوهشی موجود معادل قابلیت عملیاتی اثبات‌شده نیستند
- شدت: **شکاف پژوهشی**
- مشاهده: ابزارهایی مانند GARCH، Kalman، تشخیص تغییر رژیم، FFT و Wavelet در کد وجود دارند؛ وجود کد به معنی اعتبار علمی، کالیبراسیون یا عملکرد عملیاتی نیست.
- اصلاح موردنیاز: برای هر ابزار سند فرضیه، داده ورودی، کیفیت داده، روش کالیبراسیون، آزمون out-of-sample، هزینه و محدودیت‌ها تهیه شود.
- معیار پذیرش: هیچ ابزار یا نتیجه‌ای پیش از آزمون و تأیید Chief وارد چرخه سیگنال نشود.

### IMI-026 — داده‌های ریزساختار بازار و جریان سفارش احراز نشده
- شدت: **شکاف پژوهشی مهم**
- مواردی که پیاده‌سازی معتبر و عملیاتی آنها تأیید نشده:
  - Tick data و aggressor side معتبر
  - عمق واقعی دفتر سفارش (LOB/depth)
  - Order Flow Imbalance واقعی
  - Hawkes process
  - VAR پویا
  - مدل نقدشوندگی و adverse selection
  - تقویم اقتصادی و اخبار مستقل با منبع معتبر
- اقدام: این موارد به‌عنوان شکاف پژوهشی ثبت شوند، نه قابلیت موجود. ابتدا دسترسی قانونی/قابل اتکا به داده بررسی شود؛ از جعل یا تخمین داده‌ای که منبع آن موجود نیست پرهیز شود.
- معیار پذیرش: برای هر قابلیت، منبع داده و پوشش بازار مستند باشد؛ در نبود داده، قابلیت غیرفعال بماند.

## 9. CI، استقرار و آزمون‌ها

### IMI-027 — موفقیت CI معادل آمادگی Runtime نیست
- شدت: **یادآوری کیفیت**
- مشاهده: 1102 تست Python موفق با یک هشدار، compile برای 287 فایل موفق، بسته‌بندی و ممیزی وابستگی‌ها موفق گزارش شده‌اند؛ اما اعتبارسنجی زنده VPS به‌علت داده کهنه ناموفق بوده است.
- اقدام: گزارش CI باید تست واحد، integration، امنیت، کیفیت داده و live-readiness را جدا کند.
- معیار پذیرش: وضعیت سبز تست‌ها هرگز به‌تنهایی برچسب «آماده عملیات» صادر نکند.

### IMI-028 — استقرار خودکار موفق بوده اما نیازمند تفکیک از تأیید عملیاتی است
- شدت: **کنترل انتشار**
- مشاهده: Workflow استقرار با شناسه `52061746829` روی Commit مبنا موفق گزارش شده و Runtime را به‌روزرسانی کرده است. این موفقیت به‌تنهایی سلامت همه قابلیت‌ها را اثبات نمی‌کند.
- اقدام: post-deploy health checks، نسخه Runtime، commit SHA و readiness واقعی ثبت شود؛ استقرار خودکار نباید دروازه تأیید Chief برای سیگنال‌ها یا ابزارها را دور بزند.

### IMI-029 — وضعیت ممیزی Qwen
- شدت: **کنترل عملیاتی**
- مشاهده: اجرای اخیر ممیزی Qwen لغو شده است.
- اقدام: این سند مجوز شروع مجدد ممیزی سنگین Qwen نیست. Qwen/Ollama باید در نقش مشاور خانواده پنجم روشن بماند؛ هر بررسی منابع باید سبک، فقط‌خواندنی و مطابق برنامه هفتگی باشد.

## 10. ترتیب پیشنهادی اصلاحات

1. **مرحله صفر — تثبیت مبنا:** خواندن HEAD شاخه و مقایسه با commit مبنا؛ بررسی فایل‌های دقیق و dependency map؛ تهیه backup/rollback قبل از هر تغییر.
2. **مرحله یک — موانع ایمنی:** IMI-001 (Chief gate)، IMI-002/004 (توکن و مقصد)، IMI-003 (timestamp)، IMI-006 (گزارش اسکن).
3. **مرحله دو — صحت سازمانی و داده:** IMI-005 (تایم‌فریم)، IMI-007/008 (تازگی و کیفیت داده).
4. **مرحله سه — امنیت و حراست:** IMI-018 تا IMI-021.
5. **مرحله چهار — قابلیت اتکا و دفترها:** IMI-013 تا IMI-017 و IMI-022 تا IMI-024.
6. **مرحله پنج — AI و پژوهش:** IMI-009 تا IMI-012 و IMI-025 تا IMI-026.
7. **مرحله شش — CI/Release:** IMI-027 تا IMI-029 و آزمون کامل پس از اصلاح.

ترتیب فوق اولویت پیشنهادی است؛ اصلاح‌ها باید به‌صورت PRهای کوچک، قابل بازبینی و قابل بازگشت انجام شوند. اصل پروژه «افزودن، نه حذف اجزا» حفظ شود.

## 11. قیود غیرقابل نقض در اصلاحات

- Chief مرجع نهایی تأیید تمام سیگنال‌ها و ابزارهای جدید است.
- چهار خانواده سیگنال: SCALP، SWING، MULTI-DAY، FUTURE TURNING POINT.
- خانواده پنجم AI شامل Qwen/Ollama و مشاور خارجی است؛ نقش مشورتی دارد و اختیار انتشار مستقل سیگنال، تغییر کد، افزودن ابزار یا معامله زنده ندارد.
- Qwen خاموش نشود؛ ممیزی سنگین آن بدون اجازه کاربر اجرا نشود؛ ممیزی AI مطابق سیاست هفتگی باشد و ممیزی شبانه روزانه بر عهده Chief بماند.
- معامله زنده غیرفعال بماند؛ سیستم signal-only و Paper Trading باقی بماند.
- حساب هدف Paper Trading برابر 100 دلار و 0.01 lot است؛ هزینه‌های معاملاتی باید شفاف لحاظ شوند.
- هیچ تغییری در ELIA QUANT، ELIA98، YK65 یا APK مرجع ELIA_QUANT_1.4.6 بدون اجازه صریح انجام نشود.
- هیچ secret یا داده حساس در گزارش‌ها، issueها یا logها درج نشود.
- تغییر زیرساخت/VPS، firewall، سرویس‌ها، مهاجرت DB یا هزینه خارجی نیازمند بررسی اثر و مجوز جداگانه است.

## 12. دفتر وضعیت اصلاح

| شناسه | شدت | وضعیت فعلی | گام بعد |
|---|---|---|---|
| IMI-001 | بحرانی | ثبت‌شده، اصلاح‌نشده | بازبینی مسیر local و تست Chief gate |
| IMI-002 | بحرانی امنیتی | ثبت‌شده، اصلاح‌نشده | بازبینی Native Bridge و تست allowlist |
| IMI-003 | بالا | ثبت‌شده، اصلاح‌نشده | بازبینی timestamp validation |
| IMI-004 | بالا | ثبت‌شده، اصلاح‌نشده | تکمیل کنترل مقصد و forwarding |
| IMI-005 تا IMI-029 | طبق بخش‌های بالا | ثبت‌شده، اصلاح‌نشده | برنامه مرحله‌ای و تست پذیرش |

**وضعیت نهایی سند:** تمام یافته‌های قابل بازیابی از ممیزی‌های امروز در این دفتر تجمیع شده‌اند. مواردی که هنوز با بررسی خط‌به‌خط یا آزمون زنده تأیید نشده‌اند صریحاً به‌عنوان «اثبات‌نشده/نیازمند بررسی» برچسب خورده‌اند؛ آنها نباید به‌عنوان نقص قطعی یا قابلیت موجود بیش از حد تفسیر شوند.


---

## Remediation progress log — 2026-12-27

**Working branch:** `imi/remediation-2026-12-27`  
**Audit baseline:** `0ec993f274763dfbf08922e58903894deea1d5a4`  
**Base branch at remediation start:** `independent-market-intelligence/bootstrap`  
**No merge to the base branch has been performed.**

This log records implementation evidence only. A code change is not considered resolved until its focused tests and relevant CI checks pass.

### Implemented; validation pending

| Audit ID | Progress state | Evidence / remaining acceptance |
|---|---|---|
| IMI-001 | PARTIAL — local Android path changed | Local Android candidates now carry `PENDING_CHIEF_REVIEW`, `chief_decision_required=true`, and `PENDING_CHIEF_APPROVAL`. Legacy local active-rule entries are reclassified as pending on read. Central API and all Paper Trading entry points still require independent gate verification. |
| IMI-002 | PARTIAL — Android native destination pin added | A native Android confirmation dialog approves one exact HTTPS host/port; token requests require that stored exact host. API redirects remain disabled. DNS/IP egress restrictions and negative security tests remain open. |
| IMI-003 | PARTIAL — backend and local Android checks added | BiQuote rejects timestamps more than 120 seconds in the future; small tolerated skew is exposed as `clock_skew_seconds`. MarketSnapshot rejects future source timestamps beyond the same tolerance. Android local quote/candle paths reject out-of-tolerance future timestamps. Additional providers and update paths remain to be checked. |
| IMI-005 | IMPLEMENTED IN CODE — tests pending | A shared `app/research/family_contract.py` contract now defines SCALP=M5, SWING=H1, MULTI_DAY=D1, FUTURE_TURNING_POINT=M15. Director, organizational specs, scheduled scan, signal API, and local Android routing consume the canonical mapping. |
| IMI-006 | PARTIAL — local Android status corrected | Local scan output now reports measured requested/completed/failed counts and derives COMPLETED/PARTIAL/FAILED. Unknown job IDs return NOT_FOUND. Full UI/runtime and server scan lifecycle verification remains open. |

### Files changed on the remediation branch

- `independent_market_intelligence/app/research/family_contract.py`
- `independent_market_intelligence/app/research/director.py`
- `independent_market_intelligence/app/research/organizational.py`
- `independent_market_intelligence/app/research/scheduled_market_scan.py`
- `independent_market_intelligence/app/research/trading_signal_api.py`
- `independent_market_intelligence/app/data/biquote_live.py`
- `independent_market_intelligence/app/data/contracts.py`
- `independent_market_intelligence/tests/test_trading_signal_api.py`
- `independent_market_intelligence/tests/test_biquote_live.py`
- `independent_market_intelligence/tests/test_temporal_contract.py`
- `imi-android/app/src/main/assets/index.html`
- `imi-android/app/src/main/java/app/imi/terminal/MainActivity.java`
- `imi-android/qa/tests/webview-terminal.spec.cjs`
- `.github/workflows/imi-android-source-validation.yml`

### Validation evidence and caveats

- The research CI caught six failures caused by serializing a `MappingProxyType`; the canonical mapping was changed to a JSON-compatible dictionary. A later run is required to establish the corrected test result.
- Android JavaScript syntax validation caught a duplicate local variable name; the collision was corrected. A later run is required to establish the corrected result.
- Research test run 3287 and Android source validation run 1 were observed in progress at the time of this log update.
- No Qwen full audit was restarted. No Ollama shutdown, VPS service restart, database migration, firewall change, secret rotation, external spend, APK release, or live-trading activation was performed.
- All other audit IDs remain open until inspected and supported by code/test/runtime evidence. This progress log does not mark untested items as resolved.


### VPS read-only evidence — 2026-12-27 06:13 UTC

A bounded GitHub Actions job ran on the registered VPS runner as `imi-runner`. It performed read-only probes only; it did not restart services, write to databases, inspect secret values, or change firewall settings.

- Host identity: `azar.win2612211`; runner identity verified.
- Load average: `0.30 / 0.12 / 0.20`.
- RAM: 5.8 GiB total; 4.4 GiB available.
- Swap: 2.0 GiB total, effectively full (about 7 MiB free). This is a material resource guard for CPU-only Qwen.
- Root disk: 58 GiB total, 20 GiB used, 35 GiB available (36%); inode use 8%.
- `ollama.service`, `postgresql.service`, `redis-server.service`, `grafana-server.service`, `imi-prometheus.service`, and `imi-node-exporter.service` reported active.
- Legacy `prometheus.service` and `prometheus-node-exporter.service` reported failed, while the actual IMI-prefixed services were active.
- Loopback HTTP probes returned 200 for IMI API :8018, Prometheus :9090, Node Exporter :9100, Grafana :3000, and Ollama :11434.
- PostgreSQL accepted connections on 127.0.0.1:5432; Redis returned PONG.
- The first Redis persistence probe used an invalid multi-key CONFIG GET syntax; a corrected read-only probe is pending.
- The initially expected `~/imi-runtime/backups` directory was not found. A broader metadata-only search is pending; offsite rclone configuration was not present at the checked path.

### Additional governance and resource safeguards

- IMI-012 / IMI-029: the unbounded whole-repository Qwen audit workflow is now manual-only in this remediation branch. A separate bounded weekly advisory workflow and script were added; it reads at most six files and makes one model request.
- The weekly Qwen script now defers without invoking the model when free swap is below 512 MiB, available RAM below 1.5 GiB, or 1-minute load exceeds 1.5. This guard is important because the observed VPS swap was effectively full.
- The exact Ollama model tag and Prometheus scrape-target state still need confirmation from the corrected diagnostics.
- GitHub scheduled workflows run only from the repository default branch (`main`). This PR targets `independent-market-intelligence/bootstrap`; therefore the weekly schedule is prepared but will not become active until the workflow is separately integrated into the default branch with explicit approval. No such merge has occurred.


### Additional governance, Chief-gate and security findings — 2026-12-27

**Chief approval / paper replay (IMI-001, IMI-022, IMI-023):**
- Added an append-only latest-decision query to the Chief decision registry.
- Added authenticated `POST/GET /api/chief/signal-decisions` endpoints. Decisions require a signal from one of the four research families, a stored matching source snapshot, its checksum, licence reference, dataset reference, and a non-empty Chief rationale.
- The signal API now exposes the latest Chief decision and an explicit `paper_trading_eligible` flag. The Android and professional terminal UIs expose approve/reject/request-evidence controls.
- Both UIs now refuse new paper entries unless a Chief APPROVE record exists, the exact approved signal provenance is present, and the live price remains within a small tolerance of the approved entry. The local offline signal path remains pending and cannot create new paper trades.
- Both local paper accounts are explicitly labelled `LOCAL_DEVICE_ONLY`; their P&L basis is gross before commission, swap, and slippage. This is not a central open-position ledger. IMI-022 remains partial until server-side position persistence/synchronization is implemented; IMI-024 remains open until a persistent server-side monitor exists.
- The server-side replay API now routes through the same Chief approval and later-snapshot validation path. It cannot replay arbitrary caller-supplied candles or unapproved signals. The replay engine already requires explicit spread, slippage, commission, swap, and conversion assumptions. Local-device P&L remains gross-only; do not describe it as net.

**AI authority / role and cost reporting (IMI-009, IMI-010, IMI-011):**
- The external AI family mandate now explicitly has `can_submit_signal=false` and `advisory_only=true`; AI remains a candidate/advisory source, not a signal publisher or approver.
- The organization manifest now separates specialist-role count, configured provider-ID count, verified model-instance count, and model-instance verification status. A role count is not presented as a model count.
- External model cost is explicitly reported as `NOT_CONFIGURED` with no fabricated dollar value. Local Qwen is reported as available but not yet connected to the family workflow.

**Security Office (IMI-018):**
- Added IMI-SECURITY-OFFICE-001 to the governance contract, central role manifest, organization operating model, and official charter.
- It reports directly to Chief and owns data classification, least privilege, access audit, DLP/egress monitoring, secret-exposure detection, incident containment/evidence preservation, and update/supply-chain integrity review.
- It cannot approve signals/tools, publish signals, modify strategy code, or trade. Secret values are metadata-only by default; AI receives sanitized minimum-necessary context.
- This is an organizational mandate and code manifest, not proof that host-level DLP/egress enforcement is deployed. IMI-019 and runtime DLP remain open.

**Secret-history scan (IMI-021):**
- Gitleaks full-history scan completed successfully on the remediation branch with 30 commits / approximately 41.77 KB scanned and no findings reported. The report was redacted. No secret values were printed, rotated, or modified. A later scan after subsequent commits is still required.

**Monitoring / Redis (IMI-013, IMI-015, IMI-017):**
- The IMI-prefixed Prometheus and Node Exporter units are active; their loopback endpoints returned HTTP 200. Prometheus reported its Prometheus and IMI VPS scrape targets as `up=1`.
- Legacy `prometheus.service` and `prometheus-node-exporter.service` remain failed, but the IMI-prefixed services are the active endpoints. No restart or cleanup was attempted.
- PostgreSQL readiness and Redis PONG were confirmed. Redis reports RDB snapshot rules configured and AOF disabled. No application Redis queue consumer was confirmed; do not claim durable queue semantics or change persistence until queue ownership is established.
- The application still has its SQLite ledgers. PostgreSQL/Redis service readiness does not establish a completed application migration. IMI-013 remains open pending an additive, non-destructive migration plan.

**Backup status (IMI-014, IMI-016):**
- Three local backup archives were found under `/home/imi-runner/backups/imi`, each about 40 MB and dated 2026-12-25. The newest archive passed `gzip -t` and `tar -tzf` integrity checks; this is not a restore drill.
- Offsite configuration was not present at the checked rclone path.
- The 22:30 cron entry invokes `run_imi_backup.sh` directly, but `backup-cron.log` records `Permission denied` for that script on 2026-12-26. The scheduled backup is therefore not verified as successful after 2026-12-25. The script's permission/syntax are being checked read-only; no chmod, crontab edit, or backup execution has been performed.
- IMI-016 restore drill remains unperformed. Restoring production data or changing the backup schedule is held until a safe scope and authorization are confirmed.


### Backup cron repair verification — 2026-12-27 06:32 UTC

- Root cause confirmed: `run_imi_backup.sh` is readable by `imi-runner`, passes `bash -n`, but has mode `0644` (not executable). The existing cron entry attempted direct execution and logged `Permission denied`.
- Applied a narrowly scoped, reversible crontab correction: the same single 22:30 entry now invokes `/bin/bash /home/imi-runner/imi-runtime/deploy/run_imi_backup.sh`.
- Post-write verification confirmed the schedule is still `30 22 * * *`, every other crontab line is unchanged, and the entry invokes Bash.
- No file mode change, backup-script execution, database write, service restart, firewall change, or secret read occurred.
- This repairs the invocation only. The next scheduled backup has not yet run, so backup freshness is still NOT VERIFIED. Offsite backup remains unconfigured; restore drill remains outstanding.


### Primary timeframe, truthful scan-state and local Qwen integration — 2026-12-27

**IMI-005 — primary timeframe contract:**
- `family_contract.FAMILY_TIMEFRAMES` is the primary mapping: SCALP=M5, SWING=H1, MULTI_DAY=D1, FUTURE_TURNING_POINT=M15.
- The BiQuote signal API imports this contract. The Android local candidate path uses the same mapping and now has a regression assertion.
- `director.FAMILY_CONTEXT_TIMEFRAMES` is supplementary multi-timeframe context, not a competing primary timeframe mapping; a code comment now makes that distinction explicit.

**IMI-006 — Android scan state:**
- The local scan now reports actual `completed_scans`, `failed_scans`, and `COMPLETED/PARTIAL/FAILED` state based on real quote/candle retrieval outcomes. Provider-unreachable returns FAILED; mixed retrieval outcomes return PARTIAL.
- Local candidates remain `PENDING_CHIEF_REVIEW`; local mode cannot mark them as approved or paper-trading eligible. Static regression checks reject the former hardcoded 12-completed/0-failed behavior.

**IMI-009 — local Qwen/Ollama provider:**
- Added an OpenAI-compatible Ollama mode restricted to the exact loopback endpoint `http://127.0.0.1:11434/v1`, literal `127.0.0.1` allowlist, no redirects, and `trust_env=false`. No public HTTP endpoint or arbitrary host is accepted.
- The default fifth-family deployment configuration now selects the already-installed `qwen2.5-coder:3b` model when no operator-managed provider configuration exists. Groq remains the separate external specialist adviser to the managers.
- Local Qwen generation is one request with no automatic retry and an 800-token output cap. It defers unless available RAM is at least 1.5 GiB, free swap at least 512 MiB, and 1-minute load no more than 1.5. No model pull or inference was performed during this remediation.
- The current VPS read-only probe showed swap effectively full; therefore an on-demand Qwen generation call would currently be deferred. The code/configuration is in the PR branch and is not deployed to the running app until an approved merge/deployment.

**IMI-028 — post-deploy verification:**
- Health now exposes build version, deployed commit, branch, and UTC deployment timestamp without secret values.
- The deployment workflow now records those fields and verifies exact commit/branch, shadow mode, disabled signal emission/trading, health endpoint, and the authenticated operations-readiness response after restart.
- The readiness status is reported separately from service health; a market-data blocker does not get misreported as a deployment failure. This workflow change is prepared in the PR and has not been run against production because no merge/deployment was authorized.


**Backup schedule correction (supersedes the 22:30 schedule noted above):**
- The backup cron entry is now `15 3 * * * /bin/bash /home/imi-runner/imi-runtime/deploy/run_imi_backup.sh`.
- The original 22:30 schedule would have overlapped the Chief's nightly review window. The backup has been moved back to 03:15 local time; all other crontab entries were verified unchanged.
- The repair workflow confirmed the new schedule and Bash invocation, and confirmed the backup script was NOT executed during the change. The next scheduled backup at 03:15 is still pending verification.


### Temporary backup restore drill — 2026-12-27

- A temporary, non-production restore drill extracted the newest available local archive into a disposable runner directory.
- All 35 SQLite database copies passed `PRAGMA integrity_check` (`ok`); zero SQLite integrity failures.
- The PostgreSQL custom-format dump was recognized and its `pg_restore --list` manifest validated successfully.
- No production database was created, modified, or restored; no service was restarted; the backup script was not executed. The temporary directory was removed after the check.
- This is a meaningful archive/SQLite restore validation, but not a full PostgreSQL restore into a temporary server/database. IMI-016 is therefore PARTIALLY VERIFIED, not fully closed.


## Consolidated disposition of all 29 audit items — 2026-12-27

Status vocabulary: **BRANCH-IMPLEMENTED** means code/tests/docs are present on the remediation branch but not deployed; **RUNTIME-VERIFIED** means a read-only or explicitly scoped VPS check confirmed the live state; **PARTIAL** means a control exists but a required operational proof is outstanding; **APPROVAL/DEPENDENCY** means a separate credential, signing key, database scope, or infrastructure authorization is required.

| ID | Current disposition | Evidence / remaining acceptance condition |
|---|---|---|
| IMI-001 | BRANCH-IMPLEMENTED | Chief decision registry/API and fail-closed paper-entry gate in Android and web terminal; replay API also requires Chief approval. Final CI pending; deployment not authorized. |
| IMI-002 | BRANCH-IMPLEMENTED | Native bridge target validation and redirect restrictions added with regression tests. Host-level egress enforcement is separately tracked by IMI-019. |
| IMI-003 | BRANCH-IMPLEMENTED | Future quote/candle timestamps are rejected by freshness validation; regression tests added. |
| IMI-004 | PARTIAL | Application-level host/redirect checks implemented; network-level egress/DNS restrictions remain IMI-019. |
| IMI-005 | BRANCH-IMPLEMENTED | Shared primary timeframe contract is used by signal API; Android mapping is asserted. Director context frames are documented as supplementary. |
| IMI-006 | BRANCH-IMPLEMENTED | Android reports actual requested/completed/failed scan counts and NOT_RUN/COMPLETED/PARTIAL/FAILED; local candidates remain pending Chief. Final CI pending. |
| IMI-007 | OBSERVATION / NEEDS ACTIVE-SESSION PROOF | The 2026-12-27 Sunday run had zero fresh quotes and failed closed. This is consistent with a closed FX market; a weekday active-session observation is still needed before diagnosing provider reliability. |
| IMI-008 | PARTIAL | Yahoo is not the primary signal source; invalid OHLC rows are excluded and DXY remains a separately labelled historical feed. Continue to verify no optional/legacy Yahoo path can enter signal decisions. |
| IMI-009 | BRANCH-IMPLEMENTED / NOT DEPLOYED | Qwen/Ollama loopback provider, default fifth-family configuration, and resource guard are implemented. The live runtime remains unchanged until approved deployment; current low free swap would defer inference. |
| IMI-010 | BRANCH-IMPLEMENTED | Role counts, configured provider IDs, and verified model-instance counts are separate; unverified models are never counted as connected instances. |
| IMI-011 | PARTIAL / COST TELEMETRY REQUIRED | External model cost remains explicitly NOT_CONFIGURED; local Qwen compute cost is marked UNMONETIZED. No zero-cost claim is made. Provider billing telemetry requires provider/account access. |
| IMI-012 | BRANCH-IMPLEMENTED / SCHEDULE DORMANT UNTIL MERGE | Heavy Qwen audit is manual-only; bounded weekly review has resource guards. Qwen service remains on; no full audit/inference was run. |
| IMI-013 | APPROVAL / MIGRATION DESIGN REQUIRED | PostgreSQL and Redis service checks pass, but application ledgers remain SQLite. No database migration or destructive schema change was performed. |
| IMI-014 | PARTIAL / NEXT BACKUP PENDING | Cron now invokes Bash at 03:15; existing archive integrity and temporary restore checks pass. Next scheduled archive freshness and offsite backup remain outstanding. |
| IMI-015 | PARTIAL / QUEUE OWNERSHIP UNCONFIRMED | Redis RDB configuration and PONG are verified; no durable application queue consumer was confirmed. Do not change AOF/persistence until queue ownership and recovery semantics are decided. |
| IMI-016 | PARTIALLY VERIFIED | 35 restored SQLite copies pass integrity checks and PostgreSQL custom dump manifest passes. Full PostgreSQL restore into a temporary server/database is not done. |
| IMI-017 | RUNTIME-VERIFIED | IMI-prefixed Prometheus/Node Exporter are active; loopback endpoints and Prometheus scrape targets are up. Legacy unit failures remain untouched because active IMI units are healthy. |
| IMI-018 | BRANCH-IMPLEMENTED / RUNTIME CONTROLS PENDING | Independent Security Office is in charter, central roles and manifest. Host DLP, access-review automation and incident tooling are not yet deployed. |
| IMI-019 | APPROVAL REQUIRED | Host firewall, DNS policy and network egress enforcement require separate infrastructure approval; application allowlists are not represented as a substitute. |
| IMI-020 | SIGNING KEY / RELEASE DESIGN REQUIRED | Independent manifest/artifact signature and anti-downgrade verification require an independently protected publisher key and release process. No key was generated or changed. |
| IMI-021 | SCAN PASS / SCOPE RECORDED | Latest Gitleaks history scan succeeded with no findings in the reported 30-commit scan scope. Secret rotation was not needed or performed; repeat scan after final branch changes remains part of CI. |
| IMI-022 | PARTIAL | Chief gate is enforced for local paper entries, but the account ledger remains device-local. Central persistence and cross-device reconciliation are outstanding. |
| IMI-023 | PARTIAL | Server replay uses explicit trading-cost assumptions; local account P&L is labelled gross before commission/swap/slippage. Net local accounting is not implemented. |
| IMI-024 | NOT IMPLEMENTED / DESIGN REQUIRED | Persistent server-side open-position monitoring is absent; local page-dependent monitoring is not described as durable. |
| IMI-025 | RESEARCH VALIDATION REQUIRED | GARCH/Kalman/regime/FFT/Wavelet code remains research-only until independently tested, calibrated, cost-adjusted and evaluated out-of-sample. |
| IMI-026 | RESEARCH ROADMAP ONLY | LOB/depth, OFI, aggressor-side/tick data, Hawkes, liquidity/adverse selection and trusted news/calendar integration are not claimed as operational capabilities. |
| IMI-027 | BRANCH-IMPLEMENTED | CI now separates Python tests, dependency audit, workflow YAML parsing, Android source validation, Gitleaks and scoped VPS diagnostics. Final test run is pending. |
| IMI-028 | BRANCH-IMPLEMENTED / NOT DEPLOYED | Health exposes version/commit/branch/time; deployment workflow checks fail-closed mode and authenticated readiness after restart. No production deploy was run. |
| IMI-029 | BRANCH-IMPLEMENTED | Full Qwen audit is no longer push-triggered and is manual-only; weekly review is resource-bounded. No heavy Qwen audit was run. |

No item is marked fully closed solely because a document or status field changed. Production deployment, live trading, ELIA projects, destructive database work, firewall changes, signing-key operations and external-cost activation remain outside this remediation branch.


### Final branch CI evidence — 2026-12-27

- GitHub Actions run 3421 on remediation code commit `d2b1237def6f1951963e1374e7ad60555833f047`: **1,118 Python tests passed, 1 warning**; workflow YAML syntax passed; dependency audit passed; source-package job passed.
- Gitleaks run 70 on the same code commit completed successfully with no findings in the reported 30-commit scan scope.
- Android source validation run 85 completed successfully on the subsequent documentation-only head `fd7194399b671d14a8ead9c1ca405107d665bfef`; run 86 also passed on the latest documentation-equivalent head. No release APK was published.
- The temporary backup restore drill run 2 passed: 35 SQLite integrity checks, PostgreSQL custom dump manifest valid, temporary extraction only.
- Backup cron repair run 6 passed: 03:15 schedule, Bash invocation, no backup execution.
- The PR remains draft #76. No merge or production deployment was performed.


---

## Superseding operational evidence and A/B/C disposition — 2026-12-27 07:15 UTC

This section supersedes earlier provisional statements where newer VPS/CI evidence differs. Historical entries above are retained as an audit trail.

### New code-review corrections

- **IMI-001 / IMI-022:** a code-path review found two different Chief decision SQLite files: the organization API used `chief_signal_decisions.sqlite3`, while Paper Trading used `chief_decisions.sqlite3`. The Paper Trading Chief endpoint also lacked a family-manager approval check. The remediation now points both APIs at the same authoritative Chief ledger and requires the matching family manager's APPROVE decision, role ID, snapshot ID and checksum before Chief approval or replay. A regression test proves the organization API sees the same decision and the direct Paper Trading path rejects a candidate without manager approval.
- **IMI-023:** the replay simulator previously labelled executable P&L (already net of spread/slippage) as gross P&L. Gross now means mid-price P&L before costs; spread and slippage are separate positive costs; net is gross less spread, slippage, commission and swap. The previous net result is preserved for identical assumptions. A regression test asserts the accounting identity.

### Latest Python / CI evidence

- Push workflow run `52072703477` on code head `f84bf53ce149834cb71d23b098e1731cbf617785`: **1,119 tests passed, 1 warning, 0 failures**. The new gross/net accounting regression passed.
- Workflow YAML syntax and dependency audit passed in that run. The later PR run on head `23876fa472b51ea0c1af2a3280775897d7b823b2` also passed workflow syntax; its Python test and Android jobs were still running at this log update.
- Android source validation previously passed both `android-debug-build` and `webview-playwright` on the same code changes; the current PR validation run is pending.
- Gitleaks history scan run `52073704303` completed successfully with redacted output and no findings. The report's stated scan scope is 30 commits; reconcile that count with the 112-commit PR ancestry before treating the full-history acceptance condition as closed.
- The PR remains Draft #76, open and unmerged. Latest observed head: `23876fa472b51ea0c1af2a3280775897d7b823b2`. No merge or production deployment occurred.

### Latest VPS runtime evidence

A bounded, read-only job on `azar.win2612211` ran as `imi-runner`. No production database writes, service restarts, firewall changes, secret-value reads, or Qwen inference were performed.

- IMI API health and readiness endpoints both returned HTTP 200. Readiness is **`NOT_READY_FOR_LIVE_OPERATION`** with six blockers:
  1. All four transaction-cost settings are not configured.
  2. Generic HTTPS market-data provider configuration is incomplete.
  3. Generic HTTPS news/macro provider configuration is incomplete.
  4. No vendor-specific market-data integration and independently verified vendor licence are recorded.
  5. The repository is still shared with ELIA QUANT; separate repository isolation is incomplete.
  6. No independent scientific review or real licensed-data validation is recorded.
- PostgreSQL accepted connections on `127.0.0.1:5432`; Redis returned `PONG`. Redis reports AOF disabled and RDB save rules `900 1 300 10 60 10000`; application queue ownership/durability is still unproven.
- Grafana, Prometheus, Node Exporter and Ollama loopback endpoints returned HTTP 200. Prometheus targets `prometheus` and `imi-vps` both reported `up=1`.
- `imi-prometheus.service` and `imi-node-exporter.service` are active. Legacy `prometheus.service` and `prometheus-node-exporter.service` remain failed; no restart/cleanup was attempted because the IMI-prefixed services are healthy.
- Ollama is active and the installed model tag is `qwen2.5-coder:3b`. No inference was run. Latest probe: 5.8 GiB RAM total, about 2.6 GiB free, 2.0 GiB swap used with about 17 MiB free, load `0.21 / 0.28 / 0.19`. The weekly Qwen resource guard must defer inference at this swap level.
- Runtime reports `IMI_ENV=production`, external AI and independent generator flags enabled, scheduler and market scan enabled. Build/deployed commit/branch/timestamp metadata are unset; therefore the remediation branch is not proven deployed.
- 36 SQLite databases remain in the runtime data directory. PostgreSQL service readiness does not mean the app has migrated to PostgreSQL.

### Backup / restore evidence

- Root cause of scheduled backup failure was confirmed in `backup-cron.log`: direct execution of `run_imi_backup.sh` failed with `Permission denied` because the script is mode `0644`. Cron itself is active and enabled.
- The dedicated repair workflow `52073186808` succeeded. It changed only the one backup crontab entry to explicit `/bin/bash /home/imi-runner/imi-runtime/deploy/run_imi_backup.sh`, retained the daily `03:15` schedule, and verified all other crontab lines unchanged. The script mode was not changed.
- A fresh local backup was created on 2026-12-27 at `07:10:41Z`: `imi-backup-20261227T071041Z.tar.gz`, 2,305,569 bytes. The backup script reported `BACKUP_STATUS=SUCCESS`, 36 SQLite databases, PostgreSQL custom dump verified, secrets excluded, and offsite copy not configured.
- Temporary restore workflow `52073593963` succeeded: archive paths/links safe; all 36 SQLite copies restored and passed integrity checks with zero failures; PostgreSQL custom dump restored into an isolated temporary PostgreSQL 12 cluster. The restored PostgreSQL database contained **zero application tables**. This proves technical restoration of an empty PostgreSQL database, not recovery of migrated IMI application data.
- The older `backup-cron.log` still contains the historical pre-fix permission errors; the corrected 03:15 cron has not yet reached its next scheduled execution. `backup.log` is therefore not yet present. Offsite configuration remains absent.
- No production database was modified and no service was restarted during backup/restore validation.

### A/B/C classification of all 29 audit items

A = corrected and tested with evidence at the branch/code or explicitly scoped runtime level; this does not imply deployment.  
B = needs user approval, missing external data/credentials, next scheduled execution, or additional runtime proof.  
C = technically unavailable/impossible with current tools or evidence. No item is classified C at this stage because the remaining items are blocked by explicit approval or external dependencies rather than proven impossible.

| ID | A/B/C | Current evidence and remaining condition |
|---|---|---|
| IMI-001 | A | Shared Chief decision ledger and family-manager gate added; paper replay rechecks manager and Chief decisions; regression tests included. Not deployed. |
| IMI-002 | A | Native bridge host/redirect restrictions and regression validation are present in the branch. Host-level egress remains IMI-019. |
| IMI-003 | A | Future timestamp/freshness protections and regression tests are present; independent active-session data proof remains IMI-007. |
| IMI-004 | B | Application allowlists exist; host firewall/DNS/egress enforcement needs separate authorization. |
| IMI-005 | A | One shared primary timeframe contract is used; Android mapping is asserted. |
| IMI-006 | A | Android scan counts/status derive from actual retrieval outcomes; local candidates remain pending Chief. |
| IMI-007 | B | Sunday/closed-market observation is not sufficient; a weekday active-session provider check is still required. |
| IMI-008 | B | Source-path audit is improved, but active-session validation and independently verified market-data provenance remain outstanding. |
| IMI-009 | B | Branch is deployed to the VPS; local `OLLAMA` provider and `qwen2.5-coder:3b` are verified through the API. Inference remains deferred with only 22 MiB free Swap; delivery to all managers is not yet proven. |
| IMI-010 | A | Specialist roles, configured provider IDs and verified model instances are reported separately. |
| IMI-011 | B | External billing telemetry and actual local compute-cost accounting are not configured; no cost is fabricated. |
| IMI-012 | B | Heavy Qwen audit is manual-only and weekly review is bounded; scheduled activation requires approved workflow integration into the default branch. |
| IMI-013 | B | 36 SQLite databases remain; PostgreSQL dump restores to an empty database. A controlled additive migration plan and approval are required. |
| IMI-014 | B | Fresh local backup, 36-SQLite restore and cron invocation fix verified. Next scheduled run and offsite backup remain outstanding. |
| IMI-015 | B | Redis PONG and RDB policy verified; AOF is disabled and queue ownership/durability/recovery semantics need an explicit design decision. |
| IMI-016 | B | 36 SQLite restore checks pass; PostgreSQL temporary restore works but source DB has zero application tables. Full data recovery awaits migration. |
| IMI-017 | A | IMI Prometheus/Node Exporter services, Grafana/Prometheus endpoints and both scrape targets are runtime-verified. Legacy unit failures are documented and untouched. |
| IMI-018 | B | Security Office mandate and role manifest are in branch; host DLP, access-review automation and incident tooling need runtime deployment/authorization. |
| IMI-019 | B | Firewall, DNS and network egress controls require separate user authorization. |
| IMI-020 | B | Independent signing key and release process require approval and protected key custody. |
| IMI-021 | B | PR run `52081239066` reports 3,870 commits scanned with no leaks; `git rev-list --all` reports 3,916 reachable commits. The 46-commit discrepancy requires reconciliation before closure. |
| IMI-022 | B | Chief ledger is unified; paper account/position ledger is still device-local and not synchronized centrally. |
| IMI-023 | B | Server replay now separates gross, spread, slippage, commission, swap and net; local Android account remains gross-only. |
| IMI-024 | B | Durable server-side open-position monitoring is not implemented. |
| IMI-025 | B | GARCH/Kalman/regime/FFT/Wavelet remain research-only pending cost-adjusted out-of-sample validation on verified data. |
| IMI-026 | B | LOB/depth/tick/OFI/Hawkes/adverse-selection capability requires a suitable licensed feed and independent validation. |
| IMI-027 | A | Latest CI: 1,131 Python tests passed with 1 warning; workflow syntax, dependency audit and source package passed. Android Debug Build and WebView Playwright also passed. |
| IMI-028 | A | Commit `f75ff481457968c7a94659014ddd8844e561b145` is deployed; Health, branch/build metadata, API, dashboards, local Qwen configuration and fail-closed state passed. A separate 70-second post-runner-cleanup persistence test also passed. |
| IMI-029 | B | Heavy Qwen audit is manual-only and weekly review is resource-bounded; scheduled workflow remains dormant until approved default-branch integration. |

**Operational conclusion:** IMI is not ready for live or production signal operation. The API and infrastructure services are reachable, but the readiness endpoint reports six blockers; PostgreSQL is not populated; offsite backup and the next scheduled backup are unverified; paper-position persistence is incomplete; provider/cost configuration and independent scientific validation are missing. Live trading remains disabled and no production deployment or merge has been performed.


## External AI cost gate — supplemental finding, 2026-12-27

### Runtime configuration evidence

The read-only runtime configuration metadata probe found:
- `IMI_ENABLE_EXTERNAL_AI=true`
- `IMI_INDEPENDENT_AI_GENERATOR_ENABLED=true`
- `IMI_INDEPENDENT_AI_PROVIDER_ID=GROQ`
- `IMI_SPECIALIST_GATEWAY_PROVIDER_ID=GROQ`
- Model ID `openai/gpt-oss-120b`, model revision `UNPINNED_GROQ_MODEL_REVISION`
- External provider credential presence was confirmed by a boolean-only probe; secret variable names and values are not repeated in this audit record.
- External AI scheduler automation was not observed in the scheduled market-scan path; the specialist panel and independent candidate generator are authenticated API endpoints. No provider usage or billing telemetry was available, so no claim is made that calls or charges occurred.

### Branch-only fail-closed correction

The branch now requires `IMI_EXTERNAL_AI_COST_APPROVED=true` before any external specialist or independent-generator request. It also requires an explicit provider allowlist and a positive operator-supplied per-call cost estimate. A credential alone no longer auto-approves Groq. Local Ollama remains exempt from the external-cost flag but stays loopback-only and subject to its resource guard.

This is a code/configuration correction only. It is not active on the current VPS until a separately approved deployment. The existing runtime Groq configuration has not been changed and no service was restarted.

### Approval needed

- **IMI-009 / IMI-011 — B:** authorize one of (a) disabling the current external Groq provider and restarting only the IMI API under a reviewed change window, or (b) explicitly approving a provider budget/cost ceiling and the associated positive per-call estimate. No action was taken pending approval.


## External-provider and CI smoke-probe safety follow-up — 2026-12-27

- The external specialist gateway no longer auto-approves Groq because a `GROQ_API_KEY` exists. Both external specialist calls and independent-AI generator calls now fail closed unless `IMI_EXTERNAL_AI_COST_APPROVED=true`, the provider is explicitly allowlisted, and a positive operator-supplied per-call cost estimate is configured. The default in `.env.example` is false/empty. Local loopback Ollama remains exempt from this external-cost flag.
- New tests cover key-only non-authorization, missing cost approval, missing/non-positive estimates, and local Ollama operation without external approval.
- The CI-only OVH anonymous smoke probe is now opt-in behind both repository variables `IMI_EXTERNAL_AI_SMOKE_APPROVED=true` and `IMI_EXTERNAL_AI_COST_APPROVED=true`; the script itself also checks both flags and records a no-network skip otherwise. Default behavior is skip.
- Historical CI run `52074259814` executed one generic anonymous OVH connectivity probe before this gate was added. The receipt recorded `auth_mode=NONE`, `payload_scope=GENERIC_CONNECTIVITY_TEST_ONLY`, no market/user data, no trading instruction, and no provider request ID. No billing/charge evidence was available; no claim is made that the request was free or billed. Subsequent CI run `52074618949` skipped the external probe because explicit repository approval was absent.
- Run `52074618949` completed **1,124 tests passed, 1 warning, 0 failures**; workflow syntax and dependency audit passed. The one warning is Starlette's deprecation notice for the current httpx/TestClient combination. Latest branch head `de8371d3f0d8699ff489706db10b06b6843a1c52` adds a second guard requiring both smoke approval and cost approval; its new CI run is pending.
- The current VPS Groq configuration remains untouched and is not protected by this branch-only code until approved deployment. The runtime has not been restarted and no provider call was made by this assistant.


## Latest schema and CI evidence — 2026-12-27 07:28 UTC

- Push run `52074900902` completed successfully on code/test head `2b9fe30bfd0ec32c8be0de9081f869c4633efee2`: **1,127 tests passed, 1 warning, 0 failures**; workflow syntax, dependency audit and source-package/container smoke validation all passed. The external AI smoke probe was skipped without explicit approval.
- The only pytest warning is Starlette's deprecation notice for the current httpx/TestClient combination. GitHub Actions also emits a Node.js 20 deprecation notice for the current checkout/setup/upload actions; neither is a test failure.
- Latest PR checks on head `d1eb7ee84ee3d884abcc9c18b9b5abde826d73c0`: workflow syntax passed, Gitleaks history scan passed, and the read-only VPS diagnostics passed. Python and Android validation were still running at this timestamp.
- The read-only SQLite schema inventory found 36 databases; all 36 returned `quick_check=ok`. No row contents were read.
- `paper_trading.sqlite3` contains only the append-only `paper_replays` table with columns `run_id`, `created_at`, `trade_count`, `starting_capital_usd`, `ending_equity_usd`, `checksum_sha256`, and `result_json`. There is no open-position, position-event, or central transaction table in this runtime.
- `chief_signal_decisions.sqlite3` contains the append-only `chief_signal_decisions` table with decision ID, signal ID, origin family, decision, rationale, evidence refs, decision timestamp and payload checksum. `family_manager_signal_decisions.sqlite3` remains a separate manager-decision ledger. The branch code uses the Chief ledger as the single Chief source of truth for both organization and Paper Trading APIs.
- The schema inventory reinforces IMI-013, IMI-022 and IMI-024 as B items: a populated PostgreSQL migration, durable paper-position ledger and open-position monitoring are not present in the current runtime.


## Full-history secret scan closure — 2026-12-27 07:32 UTC

- Gitleaks full-history run `52075526461` completed successfully. Git reported 3,872 reachable commits; Gitleaks scanned 3,827 commits and reported **no leaks**.
- The previous six `generic-api-key` matches were confirmed as documented 40-character Git commit IDs in `docs/AUTONOMOUS_IMI_CONTINUATION_2026-12-20_FA.md`, not credentials. The allowlist is limited to the exact two commit IDs and that exact file path. No broad rule or whole-file suppression was added.
- IMI-021 is therefore classified **A — corrected and tested**. Secret values were never emitted; no actual secret rotation was indicated by this scan.


## GitHub default-branch scheduling constraint — 2026-12-27

The repository metadata reports GitHub default branch `main`, while PR #76 targets `independent-market-intelligence/bootstrap`. GitHub scheduled Actions workflows run from the repository default branch, not merely from the PR base branch. Therefore the weekly Qwen review workflow in this PR is present and syntax-tested but its scheduled trigger is dormant until an approved integration places it on `main`. No default-branch change or merge was performed. An alternative VPS weekly timer would require separate authorization and must remain guarded by the current low-swap resource check.


## Final PR validation checkpoint — 2026-12-27 07:34 UTC

Latest completed PR validation set on the code-equivalent head before the final documentation-only update:

- Python / research tests and source package: run `52075591815` — **1,127 passed, 1 warning, 0 failures**; dependency audit, workflow syntax, and source-package/container smoke all succeeded.
- Android source validation: run `52075591814` — Android debug build and WebView Playwright both succeeded; no signed/release APK.
- Full-history secret scan: run `52075591833` — 3,828 commits scanned, no leaks; only the narrow exact-hash allowlist applies.
- Read-only VPS diagnostics: run `52075591875` — succeeded, including AI provider metadata and SQLite schema inventory.
- Backup/restore drill: run `52073593963` — local archive verified, 36 SQLite copies restored with zero integrity errors, PostgreSQL dump restored into temporary cluster with zero application tables.
- Current PR #76 remains Draft/open/unmerged. Latest documentation-only head: `34e20d59d88ca85b1973fc23a5f35c3299ba067b`. No production deployment or merge.


## Current final validation — 2026-12-27 07:36 UTC

- PR run `52075860113`: Python tests **1,127 passed, 1 warning, 0 failures**; dependency audit, workflow syntax, and source-package/container smoke all succeeded.
- PR run `52075860163`: Android debug build and WebView Playwright succeeded; no signed APK or release.
- PR run `52075860153`: full-history Gitleaks scan examined 3,830 commits and reported no leaks.
- PR run `52075860161`: read-only VPS diagnostics and SQLite schema inventory succeeded.
- PR #76 remains Draft/open/unmerged at head `2205e68b0bd7657415dc8da0824b7501711bfb18`; no production deployment or merge.


## Latest privacy-safe runtime probe — 2026-12-27 07:39 UTC

- Read-only diagnostics run `52076241863` succeeded. Secret metadata now emits only a boolean/count; it does not print secret variable names or values.
- Current VPS snapshot: load `0.19 / 0.18 / 0.20`, RAM 5.8 GiB total / 2.6 GiB free, swap 2.0 GiB total / 17 MiB free. Ollama remains HTTP 200 with `qwen2.5-coder:3b`; no inference was run.
- External AI and independent generator flags remain true in the existing runtime; Groq remains the configured provider and model revision remains unpinned. The branch cost gate is not deployed.
- The latest full-history Gitleaks run `52076241806` scanned 3,833 commits and found no leaks.


## Current public-PR security checkpoint — 2026-12-27 07:40 UTC

- Full-history Gitleaks PR run `52076333950`: 3,834 commits scanned, no leaks.
- Latest read-only diagnostics run `52076333912`: success; secret configuration output is now limited to presence/count only and does not print secret variable names or values.
- The repository is public. PR descriptions, audit files and GitHub Actions logs are therefore public. No secret values were emitted; earlier diagnostic logs did expose secret variable names and presence only. Future diagnostics no longer do so. No repository visibility change was made.


### A/B/C totals at this checkpoint

- **A — 9 items:** corrected and tested with evidence.
- **B — 20 items:** require explicit approval, missing external data/licence, scheduled validation, or additional runtime/deployment proof.
- **C — 0 items:** no item has been proven technically impossible; none is silently abandoned.


## Latest PR documentation checkpoint — 2026-12-27 07:41 UTC

- Full-history Gitleaks run `52076466124`: 3,836 commits scanned, no leaks.
- Read-only VPS diagnostics run `52076466144`: succeeded with secret-name redaction and schema inventory.
- Python suite, source-package build and Android debug validation were running at this timestamp; previous code-equivalent runs remain green at 1,127 tests and successful Android debug/WebView checks.


## Latest scan update — 2026-12-27 07:42 UTC

- PR full-history Gitleaks run `52076541838`: 3,837 commits scanned, no leaks.
- Latest read-only diagnostics run `52076541853`: succeeded with secret-name redaction.


## Current full-history and infrastructure evidence — 2026-12-27 07:43 UTC

- PR full-history Gitleaks run `52076607209`: 3,838 commits scanned, no leaks.
- PR read-only VPS diagnostics run `52076607214`: succeeded; no secret variable names or values were emitted.
- The latest test and Android validation rerun is still in progress; the previous code-equivalent completed test run remains 1,127 passed / 1 warning / 0 failures.


## آخرین استقرار و آزمون عملیاتی تأییدشده — 2026-12-27 08:32 UTC

### وضعیت GitHub و استقرار
- Repository: `yahea365/forex-signal-app`
- Branch: `imi/remediation-2026-12-27`
- PR: `#76` — Draft، باز و بدون Merge.
- Commit مستقرشده: `f75ff481457968c7a94659014ddd8844e561b145`.
- GitHub Actions push run: `52081235145`.
- Deploy job: `161038872346` — موفق.
- Persistence job: `161039164457` — موفق؛ پس از 70 ثانیه و پس از پایان Job استقرار، سرویس و API دوباره بررسی شدند.

### شواهد Runtime
- Backend Health: `ok`; mode: `shadow_research`.
- Build commit و branch با نسخه مستقرشده مطابقت دارند.
- داشبورد اصلی و مسیر legacy پاسخ معتبر دادند.
- `trading=DISABLED` و `signal_emission=DISABLED` در Health و پس از Cleanup Runner تأیید شدند.
- خانواده پنجم در Runtime با Provider محلی `OLLAMA` و مدل `qwen2.5-coder:3b` پیکربندی و از API تأیید شد.
- Groq و مسیرهای External AI با قفل هزینه غیرفعال‌اند؛ هیچ مقدار Secret در Log چاپ نشده است.
- هیچ Inference اجرا نشد. در زمان Deploy، RAM آزاد حدود 2.6 GiB و Swap آزاد فقط حدود 22 MiB بود؛ اجرای مدل در این وضعیت عمداً به تعویق افتاد.
- Backup کد و فایل Runtime پیش از Deploy تهیه و صحت آرشیو کنترل شد.
- قفل نگهداری موقت مانع Restart زودهنگام Cron در زمان تعویض کد شد؛ آزمون ماندگاری پس از Cleanup Runner موفق بود.

### Readiness جاری
- `NOT_READY_FOR_LIVE_OPERATION`
- 6 مانع:
  1. چهار پارامتر هزینه معامله هنوز کامل نیستند.
  2. تنظیمات Provider آداپتور عمومی HTTPS داده بازار ناقص است.
  3. تنظیمات Provider آداپتور عمومی اخبار/کلان ناقص است.
  4. اتصال Vendor-specific و مجوز مستقل داده بازار اثبات نشده است.
  5. مخزن هنوز با ELIA QUANT مشترک است و جداسازی Repository تکمیل نشده است.
  6. بازبینی علمی مستقل و اعتبارسنجی با داده دارای مجوز ثبت نشده است.
- 7 هشدار شامل عدم اثبات کیفیت/تازگی Feed، نبود کنترل شبکه‌ای DNS/IP، نبود اجرای واقعی بروکر، و آزمون‌نشدن Inference/کیفیت/توزیع مشاوره Qwen است.

### آزمون‌ها و امنیت
- Python: 1,131 passed, 1 warning.
- Workflow syntax، dependency audit و source package: موفق.
- Android Debug Build و WebView Playwright: موفق.
- Gitleaks PR run `52081239066`: 3,870 commits scanned, no leaks. چون تعداد `git rev-list --all` برابر 3,916 بود، اختلاف 46 Commit باز می‌ماند و IMI-021 تا تطبیق دقیق در وضعیت B باقی می‌ماند.

### تعیین تکلیف
- IMI-028 به A ارتقا یافت: استقرار و ماندگاری پس از Cleanup با مدرک تأیید شده است.
- IMI-009 همچنان B است: پیکربندی محلی Qwen تأیید شده، اما Inference و تحویل مشاوره به تمام مدیران به‌دلیل محدودیت منابع و نبود آزمون توزیع، اثبات نشده است.
- IMI-021 به B بازگردانده شد تا اختلاف تعداد Commitها بررسی شود.
- جمع کل فعلی: **A = 9، B = 20، C = 0**. هیچ موردی بدون تعیین تکلیف رها نشده است.


---

## الحاقیهٔ ممیزی — طراحی نهادی، کارت سیگنال و Android UI (2026-12-27)

### مرجع دیداری و Subframe
- پنج تصویر ارسالی مالک پروژه به‌صورت مستقیم بررسی شدند: داشبورد Institutional، داشبورد عملکرد و P&L، محیط چندنموداری/Order Flow، نمودار شمعی و قالب پیام سیگنال.
- جهت طراحی در صفحهٔ Subframe «IMI Premium Signal Card System» و سند «Design Guidelines» ثبت شد.
- تم نهایی Android بر پایهٔ سرمه‌ای/ذغالی سازمانی، پنل‌های آبی تیره، مرزهای کنترل‌شده، سبز/قرمز معنایی و رنگ مجزای خانواده‌ها تثبیت شد.
- اصل حاکمیتی: تصاویر فقط مرجع ظاهر هستند؛ اعداد و نام‌های نمونه از تصاویر، دادهٔ بازار زنده یا سابقهٔ عملکرد IMI محسوب نمی‌شوند.
- فایل‌های اصلی JPG به‌صورت binary در فضای asset پروژهٔ Subframe یا مخزن عمومی کپی نشدند. انتقال به مخزن عمومی برای تصاویر حاوی سربرگ/محتوای گفتگو مناسب تشخیص داده نشد؛ مسیر بارگذاری مستقیم Subframe نیز از محیط اجرا به‌علت عدم resolve شدن مقصد upload در دسترس نبود. محتوای بصری و نقش هر تصویر در سند طراحی ثبت شده است.

### اصلاحات Android WebView
- فایل اصلی رابط Android در `imi-android/app/src/main/assets/index.html` اصلاح شد؛ تغییر صرفاً روی شاخهٔ مستقل IMI انجام شده است.
- Renderer کارت سیگنال تولیدشده و سیگنال ذخیره‌شده یکپارچه شد.
- کارت شامل Symbol، BUY/SELL، خانواده، Timeframe، وضعیت Research/Forming، Chief Decision Gate، Entry، SL، TP1–TP3، R متعدد، منبع، freshness، زمان، snapshot/checksum و وضعیت Paper Trading است.
- نسبت R فقط از Entry/SL/TP و جهت واقعی همان کارت محاسبه می‌شود؛ دادهٔ ناقص یا نسبت نامعتبر به‌صورت «R —» نمایش داده می‌شود.
- قیمت جفت‌ارزهای شناخته‌شده با دقت مناسب نمایش داده می‌شود: جفت‌های با Quote برابر JPY سه رقم اعشار و سایر جفت‌ارزهای شناخته‌شده پنج رقم. نمادهای غیرارزی یا ناشناخته با قالب منبع حفظ می‌شوند.
- کارت فقط هنگامی «APPROVED» تلقی می‌شود که وضعیت تصمیم Chief به‌همراه شناسهٔ تأیید معتبر وجود داشته باشد. مقدار Boolean به‌تنهایی مجوز Paper Trading نیست.
- دکمهٔ Paper Trading تنها در حضور وضعیت تأیید معتبر و مجوز eligibility سمت سرور ارائه می‌شود؛ Live Trading همچنان غیرفعال است.
- نوار پایین موبایل پنج مسیر Command، Signals، Charts، News و Ledger را اضافه می‌کند؛ ناوبری اصلی موجود حفظ شده و حذف نشده است.
- شناسه‌های کد مرتبط: `7ef41d947b628a9292fbe20711fd27c6040d28e0`، `2989e53aefd7e2241885fc27f84db44a2427f928`، `2f56544496b32acd45d9ddff5853f8f57d2cd488`.
- سند استاندارد طراحی: `docs/design/IMI_INSTITUTIONAL_UI_DESIGN_2026-12-27.md` (commit اولیهٔ سند: `2262ef62875b360434fbebaee4098bbbc9fb50bf`).

### شواهد آزمون
- Android source validation، PR run `52093848401`: موفق؛ Playwright برابر **9 passed, 0 failed** و Android Debug Build برابر **BUILD SUCCESSFUL**.
- آزمون‌های UI شامل Chief gate، منع Paper بدون شناسهٔ تأیید، حالت Approved/Unverified، نسبت R برای BUY/SELL، دقت نمایش جفت USDJPY و EURUSD، پنج مسیر پایین، عدم overflow در viewport موبایل 375px و نمایش دسکتاپ 1440px هستند.
- Python suite، PR run `52093848394`: **1,131 passed, 1 warning, 0 failures**.
- همان PR run: workflow YAML syntax، dependency audit و source package موفق.
- Secret-history scan، PR run `52093848383`: موفق؛ هیچ Secret leak جدیدی گزارش نشد.
- هیچ APK Release امضا یا منتشر نشد. خروجی Android صرفاً Debug/Test است.
- Workflow مربوط به Backend در این نوبت deploy و runtime persistence را Skip کرد؛ این تغییرات Android به VPS Shadow Research به‌عنوان بستهٔ APK/WebView جدید منتقل نشده‌اند. نسخهٔ فعلی نصب‌شدهٔ Android روی دستگاه کاربر تغییر نکرده است.

### اثر بر وضعیت آمادگی
- این اصلاحات کیفیت رابط و کنترل‌های نمایشی را بالا می‌برد اما هیچ‌یک از 6 blocker و 7 warning مربوط به آمادگی عملیاتی/Live را رفع نمی‌کند.
- وضعیت readiness همچنان `NOT_READY_FOR_LIVE_OPERATION` است.
- جمع disposition دفتر ممیزی بدون تغییر می‌ماند: **A = 9، B = 20، C = 0**. موارد B برای دادهٔ دارای مجوز، هزینهٔ معاملاتی، جداسازی مخزن، PostgreSQL/Backup، Paper ledger، اثبات علمی و موارد عملیاتی باز باقی می‌مانند.
- PR #76 همچنان Draft و Unmerged است؛ این الحاقیه مجوز Merge یا انتشار عمومی نیست.
