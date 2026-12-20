# پرونده راه‌اندازی اتصال‌های خارجی IMI
نسخه 005 | 2026-12-20  
وضعیت: بررسی تأمین‌کننده و آماده‌سازی؛ هیچ حساب، اشتراک یا کلید API از طرف کاربر ایجاد/خریداری نشده است.

## 1. نتیجه بررسی موجودی اتصال‌ها
در کد فعلی، adapter عمومی HTTPS برای کندل بازار، adapter عمومی HTTPS برای NEWS/MACRO و قرارداد gateway برای متخصصان AI وجود دارد. همه fail-closed هستند. هیچ vendor واقعی به برنامه متصل نیست؛ هیچ کلید یا مجوز داده‌ای ثبت نشده است. منبع قیمت disabled است مگر اینکه operator credentials و مجوز معتبر را تنظیم کند.

هیچ افزونه متصل ChatGPT در دسترس پیدا نشد که بتواند به‌عنوان feed server-side و قابل استفاده مستقیم توسط این برنامه، داده FX و تقویم اقتصادی را ingest کند. اتصال یک plugin در ChatGPT به‌تنهایی secret یا feed را به Railway/GitHub برنامه منتقل نمی‌کند.

## 2. گزینه‌های بازار که بررسی شدند

### 2.1 قیمت FX و تاریخچه کندل: Twelve Data
- مستند رسمی: https://twelvedata.com/docs
- Forex API: https://twelvedata.com/forex
- پشتیبانی time_series: https://support.twelvedata.com/en/articles/5656039-how-to-get-historical-prices
- Basic: رایگان، حدود 8 API credits/min و 800/day، با محدودیت نمادهای آزمایشی/مصرف؛ برای اسکن کامل و پیوسته بازار کافی فرض نمی‌شود.
- Pro فردی: در صفحه قیمت بررسی‌شده $229/month، 1,597 API credits/min و 1,500 WebSocket credits؛ لایسنس فردی برای استفاده شخصی/داخلی است.
- اگر داده به مشتری، کاربر اپ یا عموم نمایش/توزیع شود، Business plan و تأیید مجوزهای مربوط لازم است؛ صفحه Business pricing: https://twelvedata.com/pricing-business
- Forex WebSocket و نرخ‌های لحظه‌ای در مستند رسمی وجود دارند؛ WebSocket کامل از سطح Pro فردی و Venture تجاری در دسترس است.
- محدودیت: وجود FX aggregate feed به معنی دفتر سفارش واحد OTC، عمق تمام بازار یا شناسایی قطعی رفتار market maker نیست. DXY و تمام cross-assetهای لازم باید با نمادهای واقعی، دسترس‌پذیری و مجوز جداگانه اثبات شوند.

### 2.2 خبر، تقویم اقتصادی و اقتصاد کلان: Trading Economics
- مستند رسمی: https://docs.tradingeconomics.com/get_started/
- قیمت API: https://tradingeconomics.com/api/pricing.aspx
- Standard در صفحه بررسی‌شده: $199/month پس از trial، 500 REST requests/month، داده شاخص‌های اقتصادی، بازارهای مالی، news/alerts، تقویم اقتصادی و live streaming.
- Professional: $399/month پس از trial، 5,000 REST requests/month، bulk downloads و ابزارهای بیشتر.
- trial هزینه دارد و طبق صفحه قیمت ممکن است در صورت لغو نکردن به اشتراک تبدیل شود؛ هیچ trial یا خریدی از طرف ما شروع نشده است.
- پیش از استفاده باید مشخص شود پلن، مجوز استفاده داخلی، تعداد درخواست‌ها، تاریخچه revisions و streaming برای نیاز اسکن واقعی کفایت دارد یا خیر.

### 2.3 جایگزین/منبع مکمل: Finnhub
- مستند: https://finnhub.io/docs/api
- قیمت Forex: https://api.finnhub.io/pricing-forex-api
- صفحه قیمت بررسی‌شده پلن‌های Forex را با لایسنس Personal Use نشان می‌دهد؛ بنابراین برای توزیع به کاربران یا نمایش عمومی، مجوز commercial جداگانه باید از vendor تأیید شود.
- می‌تواند منبع مکمل برای news/forex و cross-check باشد، نه مرجع واحد کیفیت بازار.

## 3. معماری پیشنهادی برای اتصال‌ها
1. Twelve Data (یا vendor FX معادل با مجوز کافی) برای OHLC/quote/stream FX.
2. Trading Economics یا vendor جایگزین با قرارداد روشن برای تقویم، خبر، actual/consensus/previous، شاخص‌های اقتصاد کلان و بازده‌ها.
3. منبع جداگانه برای DXY و cross-assetهای ضروری، اگر پوشش/مجوز vendor اصلی کافی نباشد.
4. feed مستقل quote/depth/trade-flow فقط در صورت دسترس‌پذیری قانونی؛ رفتار market maker صرفاً به‌عنوان استنباط از داده قابل مشاهده مدل می‌شود.
5. gateway مدل‌های AI با provider ID، model ID/version، نرخ/هزینه، privacy و retention policy روشن؛ مدل فقط advisory است.
6. reviewer انسانی/موسسه مستقل با هویت، صلاحیت، تعارض منافع، قرارداد و دسترسی read-only به بسته‌های blind.

## 4. اطلاعات و مجوزهای لازم برای فعال‌سازی
هیچ secret را در GitHub commit، متن عمومی، source code یا .env.example قرار ندهید. کلیدها باید فقط در secret manager محیط اجرایی و با حداقل دسترسی نگهداری شوند.

### Market data
- IMI_MARKET_DATA_URL
- IMI_MARKET_DATA_TOKEN
- IMI_PROVIDER_ID
- IMI_PROVIDER_LICENSE_REF
- IMI_PROVIDER_DATASET_ID
- IMI_ALLOWED_PROVIDER_HOSTS
- IMI_APPROVED_DATA_SOURCES

### News/Macro
- IMI_CONTEXT_PROVIDER_URL
- IMI_CONTEXT_PROVIDER_TOKEN
- IMI_CONTEXT_PROVIDER_ID
- IMI_CONTEXT_PROVIDER_LICENSE_REF
- IMI_CONTEXT_PROVIDER_DATASET_ID
- IMI_ALLOWED_CONTEXT_PROVIDER_HOSTS

### Costs
- IMI_SPREAD_BPS
- IMI_COMMISSION_BPS
- IMI_SLIPPAGE_BPS
- IMI_SWAP_BPS

هزینه‌ها باید به تفکیک نماد/نوع حساب/سشن و جهت معامله قابل مدل‌سازی باشند؛ چهار مقدار ثابت فقط حداقل readiness فعلی‌اند و برای ارزیابی اقتصادی کامل کافی نیستند.

### External AI
- IMI_SPECIALIST_GATEWAY_URL
- IMI_SPECIALIST_GATEWAY_TOKEN
- IMI_SPECIALIST_GATEWAY_PROVIDER_ID
- IMI_SPECIALIST_GATEWAY_MODEL_ID
- IMI_SPECIALIST_GATEWAY_MODEL_VERSION
- IMI_ALLOWED_SPECIALIST_GATEWAY_HOSTS
- IMI_APPROVED_SPECIALIST_PROVIDERS

## 5. شرایطی که مانع اتصال امن‌اند
- ایجاد حساب vendor و پذیرش Terms of Service/مجوز داده باید توسط صاحب حساب انجام شود.
- انتخاب پلن، هزینه ماهانه، trial پولی و مجوز commercial/internal تصمیم مالی/حقوقی است و خودکار انجام نمی‌شود.
- کلید API باید توسط صاحب حساب در secret manager محیط اجرایی وارد شود؛ این کلید در GitHub یا مکالمه قرار نمی‌گیرد.
- hostname allowlist به‌تنهایی کافی نیست؛ DNS/IP egress filtering باید در لایه شبکه اعمال شود.
- provider contract فعلی عمومی است و همه vendorها پاسخ آن را native تولید نمی‌کنند؛ adapter اختصاصی هر vendor باید با fixture رسمی، آزمون contract، timestamp/UTC، revisions، rate limit و data gap آزمایش شود.
- feed قیمت به تنهایی order book یا market-maker identity را ثابت نمی‌کند.
- reviewer بیرونی و AI model gateway دو اتصال جداگانه‌اند و جای یکدیگر را نمی‌گیرند.

## 6. معیار پذیرش اتصال
هر اتصال فقط بعد از این مراحل READY اعلام می‌شود:
1. تأیید vendor identity و مجوز، نه صرفاً رشته licence reference واردشده.
2. secret در محیط اجرایی ذخیره و هرگز در log/response ظاهر نشود.
3. health check واقعی با timestamp و dataset identity.
4. آزمون symbol coverage، interval coverage، timezone، freshness، gaps، duplicates، outliers و revisions.
5. تطبیق نمونه‌ها با منبع مستقل و کنترل نرخ خطا.
6. تست reconnect، rate limit، timeout، 4xx/5xx، stale-feed؛ failover فقط به منبع مجاز دیگر، نه داده ساختگی.
7. تأیید هزینه‌ها و مجوز ذخیره/replay/استفاده.
8. ثبت نتیجه در evidence ledger و بازبینی مستقل.
9. فعال‌سازی shadow ingestion فقط پس از مجوز جداگانه و بدون live signals/trading.

## 7. وضعیت فعلی
- Vendor account/API keys: NOT PROVIDED
- Paid plan/legal licence: NOT APPROVED
- Live FX feed: NOT CONNECTED
- News/calendar feed: NOT CONNECTED
- Macro/cross-asset feed: NOT CONNECTED
- DXY source verification: NOT CONNECTED
- Market depth/order-flow: NOT CONNECTED
- External AI gateway: NOT CONNECTED
- Independent external evaluator: NOT CONTRACTED
- Broker/order routing/trading: DISABLED
- Deployment: NOT AUTHORIZED
- PR #15: DRAFT / NOT MERGED

**نتیجه:** نرم‌افزار می‌تواند به feedهای قراردادی وصل شود، اما اتصال واقعی را نمی‌توان با ساختن URL، کلید، licence reference یا داده آزمایشی جعل کرد. این پرونده مانع‌ها را مشخص می‌کند تا پس از انتخاب vendor و ورود امن credentials، اتصال‌ها قابل آزمون و فعال‌سازی باشند.
