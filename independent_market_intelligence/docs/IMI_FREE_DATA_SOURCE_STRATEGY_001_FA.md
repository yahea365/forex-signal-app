# IMI — برنامه و دفتر منابع دادهٔ رایگان و کم‌هزینه
**شناسه:** IMI-FREE-DATA-PLAN-001  
**تاریخ:** 2026-12-20  
**شاخه:** `independent-market-intelligence/bootstrap`  
**وضعیت:** سیاست و نقشهٔ اجرایی؛ هیچ provider هنوز متصل یا تأییدشده نیست.

## 1. تصمیم مالی و عملیاتی
- بودجهٔ داده در وضعیت فعلی: **صفر**؛ هیچ خرید، trial پولی، تعهد پرداخت یا ارتقای خودکار مجاز نیست.
- هیچ API key، حساب ارائه‌دهنده یا credential به‌صورت خودکار ایجاد نشده است.
- استفاده از free tier فقط پس از بررسی Terms، سقف درخواست، مجوز ذخیره‌سازی/replay و ثبت provenance مجاز است.
- رسیدن به quota به معنی مجاز بودن عبور از quota نیست؛ توقف/کاهش نرخ باید fail-closed باشد.
- «رایگان برای مشاهده» لزوماً به معنی مجاز بودن ذخیره‌سازی، بازتوزیع یا استفادهٔ تجاری نیست.

## 2. طبقه‌بندی منابع

### A. بازار ارز و قیمت
| منبع | قابلیت رایگان مستند/قابل بررسی | محدودیت و وضعیت IMI |
|---|---|---|
| Twelve Data Basic | صفحهٔ رسمی FX اعلام می‌کند Basic رایگان با 800 درخواست روزانه، بدون کارت اعتباری و دادهٔ تاریخی/نرخ FX؛ API key لازم است. | گزینهٔ اول برای ارزیابی adapter قیمت FX. قبل از استفاده باید endpoint/interval دقیق، پوشش نماد، freshness، intraday entitlement و Terms فعلی دوباره کنترل شود. سهمیه برای اسکن پرتکرار چهار خانواده کافی فرض نمی‌شود. **NOT CONNECTED** |
| Alpha Vantage | API key رایگان؛ مستندات رسمی FX_DAILY و FX_WEEKLY را نشان می‌دهد. FX_INTRADAY در مستندات به‌عنوان Premium مشخص شده است. | فقط منبع کمکی برای daily/weekly در صورت تأیید quota و Terms؛ برای M5/M15 مبنای رایگان فرض نشود. **NOT CONNECTED** |
| ECB Data Portal / SDMX | API رسمی و دسترسی رایگان به آمار منتشرشده؛ شامل نرخ‌های مرجع ارز و داده‌های اقتصاد یورو. | نرخ مرجع روزانه، نه feed لحظه‌ای FX یا کندل intraday؛ برای context و کنترل sanity مناسب است. **PUBLIC SOURCE — NOT INGESTED** |
| Frankfurter | API عمومی نرخ‌های مرجع روزانه، مبتنی بر داده‌های بانک‌های مرکزی. | منبع نرخ مرجع/تبدیل روزانه؛ نه نرخ معاملاتی، spread، tick یا intraday. پیش از ingestion، Terms و attribution بررسی شود. **CANDIDATE** |
| Stooq / دانلودهای عمومی تاریخی | ممکن است برای بعضی سری‌های روزانه قابل استفاده باشد. | پوشش، کیفیت، مجوز، timestamp و شرایط استفاده باید برای هر dataset جداگانه بررسی شود؛ منبع پایهٔ تاییدشده نیست. **UNVERIFIED** |

**محدودیت مهم:** بازار OTC فارکس یک قیمت/حجم متمرکز واحد ندارد. نرخ‌های providerها ممکن است از نظر venue، bid/ask/mid، تجمیع، timestamp و کندل‌سازی متفاوت باشند. هیچ feed رایگان به‌عنوان حقیقت جهانی بازار معرفی نمی‌شود.

### B. اقتصاد کلان، نرخ‌ها و داده‌های رسمی
| منبع | داده | وضعیت |
|---|---|---|
| FRED / ALFRED | سری‌های اقتصادی، نرخ‌ها و vintageهای تاریخی؛ API رایگان با API key. | مناسب برای macro و point-in-time با رعایت Terms و محدودیت هر سری. ALFRED برای جلوگیری از look-ahead ضروری است. **CANDIDATE** |
| ECB Data Portal SDMX | نرخ‌های مرجع، نرخ‌های بهره و آمار پولی/اقتصادی منطقه یورو. | منبع رسمی رایگان؛ timestamp انتشار و دورهٔ مرجع جداگانه ثبت شود. **CANDIDATE** |
| Eurostat API | آمار رسمی اتحادیه اروپا؛ endpointهای عمومی. | برای macro با تناوب و تأخیر انتشار؛ نه قیمت زنده. مجوز و attribution dataset-specific بررسی شود. **CANDIDATE** |
| بانک‌های مرکزی و نهادهای آماری رسمی | تقویم انتشار، تصمیم نرخ، بیانیه، سخنرانی و RSS/صفحات رسمی. | منبع اولویت‌دار برای eventهای رسمی؛ پوشش بین‌المللی پراکنده است و تقویم یکپارچهٔ کامل ایجاد نمی‌کند. **CANDIDATE** |

### C. اخبار و تقویم رویداد
1. اولویت اول: تقویم‌ها، RSS و اطلاعیه‌های رسمی بانک‌های مرکزی و نهادهای آماری (Fed, ECB, BoE, BoJ, BLS, BEA, Eurostat و سایر نهادهای رسمی).
2. اولویت دوم: خبرگزاری‌ها یا تجمیع‌کنندگان فقط اگر API/Feed رایگان با مجوز روشن و پوشش قابل سنجش ارائه کنند.
3. صفحهٔ HTML عمومی یا scraping بدون مجوز روشن، feed کامل تلقی نمی‌شود.
4. نبود رویداد در خروجی یک منبع، اثبات نبود رویداد در بازار نیست.
5. هر رویداد باید دارای source, event_id, scheduled_at, actual_at, timezone, currency_scope, impact, retrieved_at و revision/provenance باشد.
6. وضعیت خالی فقط با coverage interval معتبر و سند منبع قابل تفسیر است؛ در غیر این صورت `INCOMPLETE` باقی می‌ماند.

## 3. DXY و شاخص دلار
- DXY یک شاخص مشخص با مالکیت/روش‌شناسی و دسترسی دادهٔ جداگانه است؛ هر شاخص trade-weighted یا broad dollar proxy معادل DXY نیست.
- سری‌های FRED مانند شاخص‌های trade-weighted دلار می‌توانند **متغیر زمینه‌ای جایگزین با نام و تعریف مستقل** باشند، نه جایگزین خاموش DXY.
- تا زمانی که DXY واقعی با مجوز و timestamp مناسب در دسترس نباشد، فیلد DXY باید `UNAVAILABLE` باشد؛ هیچ سری دیگری با نام DXY ثبت نشود.

## 4. معماری رایگانِ مرحله‌ای
### مرحلهٔ صفر — بدون اتصال خارجی
- تست‌ها، replay روی دادهٔ مجاز موجود، synthetic fixtures فقط برای تست نرم‌افزار و با برچسب صریح.
- جداسازی fixture از evidence و ممنوعیت ورود fixture به OOS/اقتصادی.
- گزارش readiness باید نبود provider را نمایش دهد.

### مرحلهٔ یک — منابع رسمی عمومی
- پیاده‌سازی ingestion محدود برای ECB SDMX، FRED/ALFRED و Eurostat.
- ذخیرهٔ metadata و vintage؛ حفظ زمان انتشار و زمان دریافت.
- ساخت macro context بدون تبدیل آن به رأی خرید/فروش.
- اجرای تست‌های قرارداد، تکرارپذیری، revision، duplicate، missing، timezone و outage.

### مرحلهٔ دو — FX free tier اختیاری
- ابتدا ارزیابی Twelve Data Basic به‌عنوان candidate؛ ثبت account owner، plan، API entitlement، quota، endpoint، symbol coverage و Terms.
- Alpha Vantage فقط برای daily/weekly کمکی؛ intraday آن در مستندات رسمی Premium است.
- هیچ credential در Git، log، issue یا فایل مستندات ذخیره نشود.
- نرخ درخواست‌ها به‌صورت مرکزی سهمیه‌بندی شود؛ چهار خانواده حق ندارند quota را مستقل و بی‌هماهنگ مصرف کنند.
- اگر provider پاسخ quota، stale یا خطای ساختاری داد، خروجی `WAIT/NO_DATA` است؛ fallback قیمت‌سازی ممنوع.

### مرحلهٔ سه — خبر رسمی
- ساخت فهرست منابع رسمی به تفکیک کشور/ارز و نوع انتشار.
- گزارش coverage برحسب منبع × کشور × نوع رویداد × بازهٔ زمانی.
- تنها پس از اثبات coverage interval، امکان برچسب `VALID_ASOF_COMPLETE` بررسی شود.
- feed خبر تجاری یا paywall بدون مجوز روشن وارد pipeline نشود.

## 5. سیاست quota و مصرف منصفانه
- یک scheduler و quota ledger مرکزی برای همهٔ خانواده‌ها.
- اولویت داده: تازگی لازم برای افق، نه polling بی‌وقفه.
- cache فقط در محدودهٔ Terms؛ TTL و حق ذخیره‌سازی مستند شود.
- سهمیهٔ روزانه پیش از شروع job رزرو شود؛ مصرف، پاسخ، زمان و endpoint ثبت شود.
- retry با backoff محدود؛ retry storm ممنوع.
- در صورت کمبود quota: کاهش coverage به‌صورت آشکار، نه حذف بی‌صدای نمادها.
- هر snapshot باید مشخص کند کدام نماد/تایم‌فریم به‌علت quota پوشش داده نشده است.

## 6. قرارداد کیفیت داده
برای هر dataset:
- provider و endpoint/version
- instrument identifier و نوع قیمت (bid/ask/mid/last/reference)
- timeframe و candle convention
- event time، publication time، retrieval time و timezone
- sequence/duplicate/revision handling
- coverage interval و missingness
- latency/freshness و stale threshold
- checksum و dataset ID
- license/Terms reference و مجوز دریافت، ذخیره، replay و نمایش
- status: `UNVERIFIED`, `CANDIDATE`, `CONNECTED_UNVALIDATED`, `VALIDATED_FOR_RESEARCH`, `REJECTED`

هیچ provider فقط با داشتن API key به `VALIDATED_FOR_RESEARCH` ارتقا نمی‌یابد.

## 7. مرزهای روش‌شناختی
- قیمت مرجع روزانه برای آزمون M5/M15 مناسب نیست.
- دادهٔ daily/weekly نمی‌تواند microstructure، spread لحظه‌ای، tick flow یا market-maker footprint را اثبات کند.
- دادهٔ OHLC به‌تنهایی order book یا حجم متمرکز FX نیست.
- تقویم رسمی بانک مرکزی، تقویم جامع همهٔ رویدادهای اقتصادی جهان نیست.
- هر تحلیل باید در سطح داده‌ای که واقعاً موجود است abstain کند.
- هیچ عدد win-rate یا هدف 70%/80% از وجود منبع رایگان استنتاج نمی‌شود.

## 8. پذیرش و آزمون
پیش از فعال‌سازی هر provider:
1. بررسی Terms و مجوز با ثبت URL و تاریخ.
2. contract test و schema validation.
3. تست timestamp/timezone، missing/duplicate/out-of-order و revision.
4. تست outage، rate limit، malformed response و stale response.
5. تطبیق نمونه‌ای با منبع مستقل مجاز؛ اختلاف‌ها گزارش شوند.
6. بررسی coverage واقعی به تفکیک نماد/بازه.
7. replay بازتولیدپذیر و بررسی point-in-time.
8. ثبت هزینهٔ کل صفر و عدم وجود trial یا تعهد پرداخت.
9. تأیید جداگانهٔ فعال‌سازی از سوی مالک در صورت نیاز به حساب یا کلید.

## 9. منابع رسمی بررسی‌شده
- Twelve Data FX: https://twelvedata.com/forex
- Alpha Vantage API documentation: https://www.alphavantage.co/documentation/
- FRED API: https://fred.stlouisfed.org/docs/api/fred/
- ECB data services / SDMX: https://www.ecb.europa.eu/stats/accessing-our-data/html/index.en.html
- Eurostat API documentation: https://ec.europa.eu/eurostat/web/user-guides/data-browser/api-data-access/api-introduction

## 10. وضعیت اجرایی در زمان ثبت
- هزینهٔ پرداخت‌شده: **صفر (طبق اعلام مالک)**.
- اشتراک پولی: **خریداری نشده**.
- provider بازار متصل: **هیچ‌کدام**.
- provider خبر متصل: **هیچ‌کدام**.
- منابع رسمی عمومی: **در مرحلهٔ طراحی/انتخاب؛ ingestion عملیاتی هنوز تأیید نشده**.
- live market read-only: **NOT READY**.
- demo/live trading: **DISABLED**.
- merge/deploy: **ممنوع تا مجوز جداگانه**.
- وابستگی به ELIA QUANT / ELIA98 / YK65: **صفر**.

**نتیجه:** می‌توان سازمان پژوهشی و pipeline کیفیت/تحلیل را بدون پرداخت فعال و قابل توسعه نگه داشت؛ اما کیفیت، پوشش و تازگی دادهٔ رایگان باید جداگانه اندازه‌گیری شود. نبود feed معتبر با ساخت داده یا اعلام آمادگی صوری جبران نمی‌شود.


## 11. قید مهم مجوز Twelve Data Basic
صفحهٔ رسمی قیمت‌گذاری که در 2026-12-20 بررسی شد، Basic را رایگان، با 8 API credit در دقیقه و سقف 800 credit در روز معرفی می‌کند؛ اما مجوز این صفحه برای استفادهٔ شخصی/داخلی است و صراحتاً برای نمایش به کاربران/مشتریان یا ارائه به‌عنوان محصول/خدمت کافی نیست. بنابراین:
- تا روشن شدن مالکیت، مخاطب و شیوهٔ نمایش داده در محصول، Twelve Data Basic فقط candidate آزمایش داخلی/شخصی است و نباید به dashboard عمومی یا کاربران نهایی نمایش داده شود.
- آزمایش محدود endpointها و trial symbolها به معنی entitlement برای تاریخچهٔ کامل یا همهٔ نمادهای FX نیست.
- هیچ اتصال Twelve Data در این commit انجام نشده و هیچ کلیدی درخواست یا ذخیره نشده است.
- پیش از هر مصرف، Terms و دسترسی endpoint دقیق دوباره بررسی شود.
مرجع: https://twelvedata.com/pricing (بررسی 2026-12-20).

## 12. ECB public reference adapter — مرز استفاده
یک adapter read-only برای سری روزانهٔ ECB با کلید صریح `EXR/D.USD.EUR.SP00.A` اضافه می‌شود. خروجی آن observationهای مرجع روزانه است، نه OHLC، bid/ask، tick یا قیمت قابل معامله. این adapter:
- فقط host رسمی ECB را می‌پذیرد؛ redirect خاموش است.
- series allowlist و سقف درخواست 500 مشاهده دارد.
- timestamp دریافت، URL منبع، واحد، وضعیت مشاهده و dataset ID را نگه می‌دارد.
- دادهٔ نامرتب، تکراری، خالی یا نامعتبر را رد می‌کند.
- شکست شبکه را بدون ساخت داده یا fallback به‌عنوان live گزارش می‌کند.
- هیچ ورودی مستقیمی به signal/trading path ندارد.
وضعیت پس از CI: فقط در صورت موفقیت آزمون‌ها `CODE_IMPLEMENTED_TESTED_WITH_MOCKS`؛ هنوز `NOT_CONNECTED_TO_LIVE_ECB` و نیازمند smoke test شبکه و ممیزی حقوقی/کیفی است.


## 13. شرط سه‌گانهٔ اجباری مالک برای هر اتصال جدید (مصوب 2026-12-20)
هیچ سایت، API، feed، scraper یا سرویس داده‌ای بدون عبور مستند از هر سه شرط زیر وارد اتصال جدید IMI نمی‌شود:

1. **رایگان واقعی:** هزینهٔ صفر برای دریافت، استفادهٔ موردنظر، نگهداری و replay؛ بدون کارت بانکی، trial پولی، تعهد پرداخت، محدودیت زمانی آزمایشی یا ارتقای خودکار.
2. **سریع و معتبر:** latency و freshness متناسب با نوع داده به‌صورت اندازه‌گیری‌شده؛ منبع رسمی/قابل اعتماد، provenance و timestamp روشن، کیفیت پایدار، و امکان تشخیص outage و دادهٔ stale.
3. **بدون محدودیت مصرف:** مستند رسمی باید نبود سقف درخواست/اعتبار/نماد/اتصال/تاریخچه/کاربر و نبود محدودیت قراردادی مرتبط را صریحاً تأیید کند. «سقف اعلام نشده» یا «فعلاً rate-limit ندیدیم» به معنی نامحدود بودن نیست.

### قاعدهٔ تصمیم
- هر سه شرط باید هم‌زمان PASS شوند؛ یک شرط FAIL یا UNKNOWN باشد، نتیجه REJECTED_FOR_CONNECTION است.
- اگر هیچ منبعی هر سه شرط را ثابت نکند، هیچ اتصال تازه‌ای انجام نمی‌شود. به‌جای آن از منابع محلی/داده‌های مجاز موجود و پژوهش بدون اتصال استفاده می‌کنیم؛ کیفیت یا پوشش را با دادهٔ ساختگی جبران نمی‌کنیم.
- محدودیت‌های provider باید در سطح قرارداد و endpoint بررسی شوند؛ سقف درخواست، سرعت، تعداد نماد، بازهٔ تاریخی، تعداد اتصال، مجوز ذخیره/replay، مجوز بازتوزیع و دسترسی تجاری جداگانه‌اند.
- هر تغییر در Terms، plan یا quota وضعیت provider را فوراً به REVALIDATION_REQUIRED برمی‌گرداند.
- درخواست‌های ناموفق، quota exhaustion، HTTP 429، stale data یا افت کیفیت باید fail-closed شوند؛ چرخش بین کلیدها/حساب‌ها، دور زدن quota، scraping پنهانی یا استفاده از چند حساب برای دور زدن محدودیت ممنوع است.

### ارزیابی فعلی با معیار سه‌گانه
| منبع | رایگان | سریع و معتبر | بدون محدودیت مستند | تصمیم |
|---|---|---|---|---|
| ECB SDMX | بله، دسترسی عمومی به آمار رسمی | اعتبار منبع بالاست؛ سرعت باید با smoke test اندازه‌گیری شود | تضمین رسمیِ «نامحدود» پیدا/ثبت نشده | فقط منبع آماری مرجع؛ شرط سوم UNKNOWN؛ اتصال/استفادهٔ تازه تأیید نمی‌شود |
| Eurostat API | بله، API رسمی رایگان | منبع رسمی؛ latency باید اندازه‌گیری شود | سند رسمی بررسی‌شده دسترسی رایگان را تأیید می‌کند، اما نبود هرگونه quota را تضمین نمی‌کند | candidate فقط برای ارزیابی؛ اتصال تازه تا اثبات شرط سوم متوقف |
| FRED / ALFRED | دسترسی رایگان با API key | منبع رسمی؛ latency باید اندازه‌گیری شود | Terms اجازه می‌دهد محدودیت bandwidth/تعداد درخواست هر زمان تعیین یا تغییر کند | شرط سوم FAIL؛ برای اتصال جدید رد |
| Twelve Data Basic | رایگان در plan پایه | کیفیت/latency وابسته به endpoint و entitlement | 8 credit/min و 800 credit/day اعلام شده | شرط سوم FAIL؛ برای نیاز نامحدود رد |
| Alpha Vantage رایگان | API key رایگان | پوشش/latency باید endpoint-specific سنجیده شود | محدودیت‌های plan و Premium بودن intraday؛ نامحدود بودن ثابت نشده | شرط سوم UNKNOWN/FAIL؛ اتصال جدید رد |
| هر منبع FX لحظه‌ای رایگان دیگر | هنوز ارزیابی نشده | اثبات نشده | اثبات نشده | NOT_EVALUATED؛ هیچ اتصال خودکاری مجاز نیست |

**تفسیر ECB:** adapter موجود صرفاً کد read-only برای نرخ مرجع روزانه است؛ وجود کد و تست mock به معنی اتصال زنده، سرعت اثبات‌شده یا مجوز مصرف نامحدود نیست. آن را به‌عنوان FX live، OHLC، M5/M15، bid/ask یا قیمت قابل معامله استفاده نکنید. تا زمان اثبات شرط سوم، آن را فقط در طبقهٔ «کد آمادهٔ آزمایش محدود/مرجع آماری، بدون تأیید اتصال تازه» نگه دارید.

**تفسیر FRED:** مستند رسمی Terms صراحتاً حق بانک را برای تعیین یا تغییر سقف bandwidth و تعداد تراکنش‌ها محفوظ می‌داند؛ بنابراین حتی با رایگان بودن، معیار «بدون محدودیت» را نمی‌گذراند. هیچ adapter جدید FRED/ALFRED در این مرحله ساخته یا فعال نمی‌شود.

### شواهد رسمی بازبینی‌شده در 2026-12-20
- ECB SDMX overview: https://data.ecb.europa.eu/help/api/overview
- ECB SDMX useful tips: https://data.ecb.europa.eu/help/api/useful-tips
- Eurostat API: https://ec.europa.eu/eurostat/en/web/user-guides/data-browser/api-data-access/api-introduction
- FRED API Terms (limits may be imposed or adjusted): https://fred.stlouisfed.org/docs/api/terms_of_use.html
- FRED legal/usage terms: https://fred.stlouisfed.org/legal/
- Twelve Data pricing: https://twelvedata.com/pricing

### قفل اجرایی
NEW_PROVIDER_CONNECTIONS = BLOCKED_UNTIL_ALL_THREE_GATES_PASS
PAID_PLANS_AND_TRIALS = FORBIDDEN
QUOTA_BYPASS = FORBIDDEN
SYNTHETIC_OR_FABRICATED_MARKET_DATA = FORBIDDEN
LIVE_TRADING_AND_SIGNAL_EMISSION = DISABLED

این سیاست از نظر تصمیم‌گیری سخت‌گیرانه‌تر از «رایگان بودن» صرف است. اگر شرط «بدون محدودیت» با سند رسمی قابل اثبات نباشد، پاسخ درست «منبع مناسب پیدا نشد» است، نه پذیرش یک سرویس محدود با برچسب نامحدود.
