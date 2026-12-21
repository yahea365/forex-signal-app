# ممیزی نهایی پیش از VPS و چک‌لیست راه‌اندازی پس از خرید

**پروژه:** Independent Market Intelligence — Autonomous Quantitative Research Lab  
**تاریخ ممیزی:** 2026-12-21  
**مخزن/شاخه فعلی:** `yahea365/forex-signal-app` / `independent-market-intelligence/bootstrap`  
**PR:** #15 — Open / Draft / Not merged  
**HEAD ممیزی‌شده:** `4bdea53e7893b0b80c565b41681d038c53cfc934`  
**وضعیت:** `ENGINEERING_CI_GREEN / EXTERNAL_AND_SCIENTIFIC_INPUTS_PENDING`

## 1) نتیجه قطعی CI روی HEAD

GitHub Actions run `50753664038` برای دقیقاً همین HEAD با هر دو job موفق تمام شد:

| بررسی | نتیجه |
|---|---|
| نصب وابستگی‌ها | موفق |
| Python compileall | موفق |
| اعتبارسنجی syntax جاوااسکریپت داشبورد | موفق |
| pytest | **799 passed, 1 warning در 44.51 ثانیه** |
| بسته‌بندی منبع | موفق |
| بارگذاری artifact تشخیصی | موفق |
| بارگذاری artifact بسته منبع | موفق |

این نتیجه فقط سلامت آزمون‌های نرم‌افزار و بسته‌بندی را ثابت می‌کند؛ نه صحت پیش‌بینی بازار، مجوز داده، اتصال واقعی AI، سودآوری یا آمادگی معامله.

## 2) مواردی که از نظر مهندسی در شاخه آماده‌اند

- چهار مسیر پژوهشی `SCALP`، `SWING`، `MULTI_DAY` و `FUTURE_TURNING_POINT`، مدیران خانواده و مسیر گزارش‌دهی به Chief در کد وجود دارند.
- snapshot registry، provenance/checksum، opportunity discovery، outcome ledger، preregistration، walk-forward، هزینه‌های معامله، کنترل multiple-testing و گزارش‌های کیفیت پیاده‌سازی شده‌اند.
- adapter داده بازار و context/news با قرارداد HTTPS، شناسه provider/dataset/license و اعتبارسنجی payload آماده پیکربندی‌اند؛ هیچ feed مجاز زنده‌ای هنوز متصل نیست.
- قرارداد ورودی/خروجی متخصص AI، allowlist میزبان، هویت provider/model/role، تطبیق snapshot و evidence hash، کنترل timestamp، عدم پذیرش confidence کالیبره‌نشده و ثبت append-only شواهد پیاده‌سازی شده‌اند.
- آزمون امنیتی احراز هویت endpoint ارزیابی زنجیره نهایی به شاخه افزوده و در CI سبز شده است.
- مسیرهای سیگنال‌دهی و اجرای بروکر همچنان عمداً غیرفعال‌اند؛ discovery فعلی candidate پژوهشی می‌سازد و احتمال موفقیت را از یک snapshot ادعا نمی‌کند.

## 3) ممیزی وضعیت PR و شاخه‌ها

- PR #15 باز و Draft است؛ ادغام نشده است.
- آخرین commit شاخه پژوهشی همان HEAD بالا است.
- در بررسی compare مربوط به main، اختلاف فایل نهایی صفر بود؛ با این حال دو commit اصلاحی در تاریخچه main باقی مانده‌اند که یک فایل آزمایشی را موقتاً اضافه و سپس حذف کرده‌اند. درخت فایل‌ها به حالت قبل برگشته است. تاریخچه main را rewrite یا force-push نکردیم.
- هیچ merge، deployment، تغییر Railway/Render، اتصال broker یا معامله‌ای انجام نشده است.

## 4) چه چیزی واقعاً هنوز مانده است — فراتر از خرید VPS

این موارد با نوشتن کد یا خرید VPS به‌تنهایی قابل تکمیل نیستند و نباید به‌صورت صوری بسته شوند:

1. **اعتبارنامه AI:** انتخاب provider/model، API key معتبر، endpoint/gateway قابل دسترس، سقف هزینه و شرایط حریم خصوصی/نگهداری داده.
2. **داده بازار مجاز:** vendor و قرارداد/license برای تاریخچه و داده زنده، نمادها و تایم‌فریم‌ها، مجوز replay/retention، شناسه dataset و دسترسی امن.
3. **خبر و macro:** feed معتبر با timestamp و revision و مجوز استفاده.
4. **هزینه واقعی:** spread، commission، slippage، swap و در صورت لزوم quote/fill/liquidity قابل ممیزی.
5. **جداسازی فیزیکی مخزن:** ساخت repository مستقل IMI، تعیین private/public، مالک و دسترسی‌ها و انتقال کنترل‌شده. نام و سطح دسترسی مخزن مقصد هنوز تعیین نشده؛ انتقال خودکار انجام نمی‌شود.
6. **بازبینی علمی مستقل:** reviewer واقعی و مستقل، preregistration و holdout قفل‌شده، ارزیابی پنج gate روی داده مجاز و شواهد OOS.
7. **امنیت زیرساخت:** egress firewall و کنترل DNS/IP، secret manager، backup/restore، monitoring، incident response و kill switch.
8. **ظرفیت سخت‌افزار:** benchmark پس از استقرار؛ پلن 1 vCPU / 1GB RAM فقط برای شروع سبک فرض می‌شود و ظرفیت اجرای هم‌زمان هشت موتور یا backtest بزرگ تضمین نیست.

**نکته مهم:** بنابراین VPS آخرین خرید زیرساختیِ برنامه‌ریزی‌شده است، اما آخرین ورودی موردنیاز کل پروژه نیست. VPS به‌تنهایی API key، مجوز داده، feed، reviewer یا repository مستقل ایجاد نمی‌کند.

## 5) توالی اجرایی بلافاصله پس از خرید VPS

### مرحله A — ایمن‌سازی و استقرار پایه
- تأیید image و نسخه سیستم‌عامل، ساخت کاربر غیر root، SSH key، firewall و به‌روزرسانی‌ها.
- تنظیم UTC، همگام‌سازی ساعت، مدیریت secrets خارج از Git، backup و log rotation.
- نصب runtime از requirements/lock، راه‌اندازی API در حالت shadow و health check.
- benchmark واقعی RAM/CPU/disk و تست restart/recovery؛ در کمبود منابع jobها صف‌بندی یا متوقف شوند.

### مرحله B — فعال‌سازی درگاه داده
- دریافت و ثبت vendor، قرارداد/license، dataset ID، host allowlist و secret.
- اتصال read-only و اجرای آزمون freshness، coverage، duplicates، gaps، timestamp/revision و checksum.
- feed نامعتبر یا stale باید به `NO_DATA/WAIT` منتهی شود؛ هیچ کندل یا قیمت مصنوعی مجاز نیست.

### مرحله C — اتصال هوش خارجی
- دریافت کلید provider از مالک و ثبت آن فقط در secret manager.
- اجرای model identity check و snapshot-bound specialist review.
- fault-injection برای timeout، 429، 5xx، JSON نامعتبر، مدل/نقش اشتباه و abstain.
- ثبت رسید هزینه، latency و evidence؛ خروجی AI فقط شاهد مشورتی است، نه رأی، veto، سیگنال یا مجوز ارتقای روش.

### مرحله D — آغاز پژوهش و candidate tracking
- اجرای discovery فقط روی snapshotهای مجاز و checksum-verified.
- ثبت candidateهای هر خانواده، outcome، هزینه و دلایل رد/انتظار.
- آغاز shadow signal research فقط پس از اتصال feed معتبر؛ candidate پژوهشی با سیگنال معاملاتی تأییدشده یکسان نیست.
- تا عبور از gateها و بازبینی مستقل، هیچ candidate به سیگنال اجرایی یا سفارش تبدیل نمی‌شود.

### مرحله E — جداسازی و بازبینی مستقل
- ایجاد/تأیید repository خصوصی مستقل با نام و دسترسی‌های مورد تأیید مالک.
- انتقال فقط فایل‌های IMI، اجرای CI در مخزن جدید و بررسی secrets/history.
- تکمیل holdout و پنج gate و امضای بازبین مستقل.

## 6) وضعیت نهایی قابل اتکا

| حوزه | وضعیت |
|---|---|
| کد پژوهشی و APIها | موجود؛ research-only |
| CI و بسته‌بندی HEAD فعلی | سبز |
| اتصال AI خارجی | آماده پیکربندی؛ هنوز متصل نیست |
| feed بازار و خبر مجاز | هنوز ارائه/تأیید نشده |
| VPS | خریداری نشده |
| repository مستقل | هنوز ایجاد نشده |
| shadow market research با داده واقعی | منتظر feed مجاز و زیرساخت |
| سیگنال اجرایی/معامله | غیرفعال |
| معامله واقعی | غیرفعال و خارج از این مرحله |

## 7) شروطی که پس از خرید باید از مالک دریافت شوند

برای جلوگیری از توقف در روز استقرار، این موارد باید در اختیار پروژه قرار گیرند: (الف) VPS و دسترسی اولیه SSH از مسیر امن؛ (ب) provider هوش خارجی و API key؛ (ج) vendor و مجوز داده بازار/خبر؛ (د) سقف هزینه ماهانه AI و داده؛ (هـ) نام و visibility مخزن مستقل و اعضای مجاز.

کلیدها، رمزها و اطلاعات حساب نباید در چت یا Git نوشته شوند؛ فقط از secret manager استفاده شود.

**نتیجه:** کار مهندسی قابل انجام بدون VPS تا این نقطه به CI سبز رسیده است. از این پس کارهای باقی‌مانده عمدتاً commissioning زیرساخت، اتصال‌های دارای credential/license و اعتبارسنجی مستقل‌اند؛ هیچ‌کدام را نمی‌توان با داده یا هویت ساختگی تکمیل کرد.


## 8) تکمیل ممیزی ثبت routeهای API — ۲۱ دسامبر ۲۰۲۶

در بازبینی کامل `app/main.py` مشخص شد ۱۲۹ decorator ثبت route وجود داشت، اما فقط ۸۳ زوج یکتای method/path؛ در نتیجه ۴۶ ثبت تکراری وجود داشت. این تکرارها می‌توانستند در OpenAPI و انتخاب handler ابهام ایجاد کنند.

اقدام اصلاحی محدود و قابل بازگشت:
- فقط decoratorهای تکراری حذف شدند؛ اولین ثبت هر زوج method/path حفظ شد تا رفتار route فعال قبلی تغییر نکند.
- تعداد decoratorها از ۱۲۹ به ۸۳ رسید و اسکن منبع هیچ زوج تکراری باقی‌مانده‌ای نشان نداد.
- آزمون regression جدید `tests/test_route_registration.py` اضافه شد تا هر ثبت تکراری در FastAPI فوراً CI را fail کند و چهار مسیر کلیدی دقیقاً یک‌بار ثبت شوند.
- تغییرات در `app/main.py` و آزمون جدید فقط در شاخه پژوهشی ثبت شدند.

**CI پس از اصلاح routeها و آزمون regression:**
- run: `50754907251`
- commit آزمون‌شده: `f9f09ca9c584421f3d94c3f98a235cfa5deecdaf`
- pytest: **801 passed, 1 warning in 32.25s**
- Python compileall: موفق
- Dashboard JavaScript syntax: موفق
- source-package: موفق
- artifact تشخیصی و بسته منبع: بارگذاری شدند.

این ممیزی، یکتایی ثبت routeها را تأیید می‌کند؛ جایگزین ممیزی کامل دسترسی، منطق تجاری، امنیت زیرساخت یا اعتبار علمی نیست.


## 9) آماده‌سازی Docker برای VPS — ۲۱ دسامبر ۲۰۲۶

فایل‌های `Dockerfile`، `compose.yaml`، `requirements-runtime.txt`، `.dockerignore` و راهنمای فارسی `IMI_VPS_DOCKER_DEPLOYMENT_001_FA.md` اضافه شدند. تنظیم پیش‌فرض:
- یک replica و scheduler واحد؛
- اجرای non-root؛
- فایل‌سیستم read-only و `/tmp` موقت؛
- حذف Linux capabilities و فعال‌سازی no-new-privileges؛
- volume پایدار برای تمام SQLiteها و auditها؛
- bind فقط روی `127.0.0.1:8000` برای reverse proxy میزبان؛
- healthcheck و چرخش log.

CI run `50755490593` روی commit `eac75f6d72689886579906bbb9ad708b38aa0dc7`:
- **801 passed, 1 warning in 33.94s**؛
- compileall و dashboard JavaScript syntax موفق؛
- اعتبارسنجی `docker compose config` موفق؛
- ساخت واقعی Docker runtime image موفق؛
- source-package و artifactها موفق.

هیچ VPS خریداری یا provision نشده و هیچ image/container روی سرور بیرونی اجرا نشده است. پیکربندی TLS/reverse proxy پس از تعیین دامنه و firewall واقعی روی VPS انجام می‌شود.


## 10) سخت‌سازی آخرین نقطه احراز هویت — ۲۱ دسامبر ۲۰۲۶

تابع `authorize` اکنون در production، حتی اگر مقدار token درست ارائه شود، tokenهای کوتاه‌تر از ۳۲ کاراکتر را رد می‌کند. آزمون regression برای token ضعیف افزوده شد و آزمون مسیر مجاز از token آزمایشی قوی استفاده می‌کند.

آخرین CI کامل روی commit کد `45f3045fec84559b90da95d69eac260e225a1f44`:
- run `50755895262`
- **802 passed, 1 warning in 46.15s**
- compileall و JavaScript syntax validation موفق
- Docker Compose validation و build واقعی image موفق
- source-package موفق

این CI آخرین نسخه کد، فایل‌های Docker و workflow ساخت image را پوشش داد. PR #15 همچنان Draft و ادغام‌نشده است.


## 11) تکمیل route registry چندمدلی برای متخصصان — ۲۱ دسامبر ۲۰۲۶

- پیکربندی `IMI_SPECIALIST_ROLE_ROUTES_JSON` برای نگاشت role به provider/model/version پیاده‌سازی شد.
- مسیر family-specific مانند `SCALP:NEWS` بر مسیر عمومی `NEWS` اولویت دارد؛ routeها به family scope محدود می‌شوند.
- provider غیرمجاز، role/family ناشناخته، route override خارج از registry و timeout خارج از بازه ۱ تا ۱۲۰ ثانیه fail-closed هستند.
- panel مسیر هر role و تعداد مدل‌های متمایز را گزارش می‌کند؛ اما استقلال واقعی vendor/model هنوز `NOT_VENDOR_VERIFIED` است.
- readiness نیز routeهای پیکربندی‌شده را گزارش می‌کند، بدون ادعای اتصال موفق.

CI run `50757469036` روی commit `dacd489f139b3930f232a1219acf933f2baa337c`:
- **817 passed, 1 warning in 49.87s**
- Python compileall و dashboard JavaScript syntax: موفق
- Docker Compose validation و build runtime image: موفق
- source-package و artifactها: موفق

**موانع پس از VPS همچنان واقعی‌اند:** gateway server مستقل و vendor adapters، API keys و privacy terms، feedهای دارای مجوز، calibration receipt registry، capability verification، cost budget/circuit breaker، egress firewall/DNS، جداسازی مخزن و بازبینی مستقل. خرید VPS هیچ‌یک از این ورودی‌ها را خودکار فراهم نمی‌کند.


## 12) تقویت اعتبارنامه gateway و readiness — ۲۱ دسامبر ۲۰۲۶

- توکن اختصاصی IMI-to-gateway اکنون حداقل ۳۲ کاراکتر لازم دارد؛ مقدار کوتاه در زمان parse تنظیمات رد می‌شود.
- timeout gateway به بازه ۱ تا ۱۲۰ ثانیه محدود است.
- readiness، routing mode، role routes، تعداد مدل‌ها و تعداد providerهای متمایز را جداگانه گزارش می‌کند؛ پیکربندی route را اتصال موفق یا استقلال علمی تلقی نمی‌کند.
- تست‌های mock از token قوی استفاده می‌کنند و رد token ضعیف را پوشش می‌دهند.

آخرین CI کامل:
- run `50758535096`
- commit `e56d26293e98a3e49f17d0551365818bb70f9eb0`
- **818 passed, 1 warning in 59.08s**
- compileall و dashboard JS موفق
- Compose config و Docker runtime image build موفق
- source-package و diagnostics artifact موفق

PR #15 همچنان Open/Draft و ادغام‌نشده است. هیچ VPS یا سرویس ابری ایجاد نشده و هیچ vendor/model/feed واقعی متصل نشده است.


## 13) آخرین تأیید کامل سازمان و بسته‌بندی — ۲۱ دسامبر ۲۰۲۶

پس از افزودن ممیزی شبانه کل گزارش‌های خانواده، دفتر کیفیت هفتگی، آزمون ذخیره گزارش ممیزی، و تست‌های fail-closed، آخرین CI سبز روی commit `c8e6c6320043ce4a35487360fba3142076543ec9`:
- run `50760085902`
- **827 passed, 1 warning in 36.14s**
- Python compileall و dashboard JS syntax موفق
- Compose config و Docker runtime image build موفق
- source-package و diagnostics artifacts با موفقیت بارگذاری شدند.

سند ممیزی جامع سازمان `IMI_ORGANIZATION_FULL_AUDIT_2026-12-21_FA.md` نیز وضعیت نقش‌ها، مسیرهای تشخیص، اختراع/غربال، ممیزی شبانه، دفتر کیفیت هفتگی و موانع خارجی را ثبت می‌کند. این نتیجه مهندسی/آزمون است، نه تأیید علمی یا عملیاتی.
