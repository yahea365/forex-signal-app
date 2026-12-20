# گزارش پیشرفت مرحلهٔ Outcome Ledger
## Independent Market Intelligence — Autonomous Quantitative Research Lab

**شناسه:** IMI-OUTCOME-PROGRESS-003  
**نسخه:** 1.0  
**تاریخ:** 2026-12-20  
**شاخه:** `independent-market-intelligence/bootstrap`  
**PR:** #15 — باز و Draft  
**وضعیت:** `IMPLEMENTED_UNVALIDATED` — پیاده‌سازی افزوده شده، CI جدید در انتظار نتیجه

---

## 1. تثبیت مرحلهٔ قبل

CI شمارهٔ **1824** با Run ID `50624582284` برای commit `5dbaf74fc1a995c99f79f0b2f90944052c89040f` با موفقیت کامل شد.

دو Job موفق:
- `test`: نصب وابستگی‌ها، compileall، اعتبارسنجی JavaScript و pytest؛
- `source-package`: اعتبارسنجی ساختار و ساخت بستهٔ منبع.

این نتیجه فقط commit یادشده را پوشش می‌دهد و به تغییرات بعدی تعمیم داده نمی‌شود.

## 2. تغییرات افزوده‌شده در این مرحله

### 2.1 ماژول Outcome Ledger
فایل:
`app/research/outcome_ledger.py`

قابلیت‌ها:
- دفتر رویداد append-only مبتنی بر SQLite؛
- ثبت جداگانهٔ `CANDIDATE_REGISTERED` و `OUTCOME_RESOLVED`؛
- شناسهٔ رویداد و زمان ثبت؛
- canonical JSON؛
- زنجیرهٔ SHA-256 با previous hash؛
- triggerهای SQLite برای منع UPDATE و DELETE؛
- تشخیص تغییر payload، شکست زنجیره و دستکاری هش؛
- idempotency برای ثبت مجدد payload کاملاً یکسان؛
- رد ثبت مجدد شناسه با محتوای متفاوت؛
- جلوگیری از append روی ledger مخدوش، با بررسی زنجیره در transaction نوشتن.

### 2.2 قرارداد ثبت candidate
هر candidate پیش از ارزیابی آینده، با اطلاعات زیر منجمد می‌شود:
- خانواده، نماد و timeframe؛
- شناسه و هش snapshot تصمیم؛
- زمان دسترس‌پذیری داده و زمان تصمیم؛
- افق ثابت بر حسب تعداد کندل؛
- جهت پیش‌بینی `BUY`، `SELL` یا `ABSTAIN`؛
- مدل کامل هزینه شامل spread، commission، slippage و swap؛
- نسخهٔ engine، scanner و policy؛
- وضعیت gateها با برچسب صریح «اظهار ثبت‌کننده، نه تأیید مستقل».

زمان تصمیم نمی‌تواند پیش از زمان دسترس‌پذیری snapshot باشد. هیچ نتیجهٔ آینده در زمان ثبت candidate وارد نمی‌شود.

### 2.3 حل outcome از دادهٔ آینده
تابع `resolve_fixed_horizon_outcome` نتیجه را فقط از snapshot جداگانه و بعدی بازار محاسبه می‌کند:
- ورود در open اولین کندل پس از decision_time؛
- خروج در close کندل انتهایی افق از پیش ثبت‌شده؛
- محاسبهٔ بازده جهت‌دار ناخالص؛
- کسر هزینه‌های ثبت‌شده؛
- ثبت بازده بازار برای ABSTAIN بدون ساختن بازده معاملاتی؛
- رد نماد/timeframe نامنطبق؛
- رد دادهٔ ناکافی، افق تکمیل‌نشده یا timestamp نامعتبر.

این پروتکل یک outcome سادهٔ fixed-horizon است؛ هنوز برخورد stop/target، مسیر درون‌کندلی، gap، اجرای واقعی و کیفیت قیمت fill را مدل نمی‌کند. بنابراین معیار عملکرد معاملاتی کامل نیست و نباید چنین معرفی شود.

### 2.4 API جدید
Router:
`app/research/outcome_api.py`

مسیرها:
- `POST /api/research/outcomes/candidates`
- `GET /api/research/outcomes/candidates`
- `POST /api/research/outcomes/candidates/{candidate_id}/resolve`
- `GET /api/research/outcomes/ledger/verify`

Router در `app/main.py` نصب شده است. مسیر resolve قیمت، بازده یا برچسب outcome را از کاربر نمی‌پذیرد؛ فقط شناسهٔ snapshot ذخیره‌شده را می‌گیرد و نتیجه را سمت سرور محاسبه می‌کند.

تمام مسیرها احراز هویت می‌شوند. در محیط development بدون token فقط همان رفتار توسعهٔ موجود مجاز است.

### 2.5 آزمون‌های افزوده‌شده
- `tests/test_outcome_ledger.py`
- `tests/test_outcome_api.py`

موارد پوشش‌داده‌شده:
- append و صحت زنجیره؛
- ثبت تکراری یکسان و رد محتوای متناقض؛
- جلوگیری از UPDATE/DELETE؛
- کشف tampering؛
- محاسبهٔ outcome فقط با کندل‌های پس از تصمیم؛
- عدم تکمیل افق؛
- ثبت abstention بدون بازده ساختگی؛
- رد نماد نامنطبق و زمان بدون timezone؛
- ثبت و resolve از طریق API؛
- رد زمان تصمیم قبل از دسترس‌پذیری داده؛
- الزام مدل کامل هزینه.

## 3. وضعیت CI تغییرات جدید

CI شمارهٔ **1832**، Run ID `50628765264`، برای commit `67b879b19dc4209738628bd4bd278c2bb2ddb38c` در زمان تهیهٔ این گزارش در وضعیت **QUEUED** بود.

تا دریافت نتیجهٔ نهایی:
- تست‌های جدید را موفق اعلام نکن؛
- ساخت بسته را موفق اعلام نکن؛
- هیچ آمادگی عملیاتی ادعا نکن.

## 4. محدودیت‌های علمی و فنی باز

1. Outcome Ledger فعلاً زیرساخت ثبت candidate و outcome است؛ هنوز تمام موتورهای کشف/گزارش سازمانی به‌صورت خودکار candidate ثبت نمی‌کنند.
2. ارزیابی outcome فعلاً fixed-horizon است؛ خروج با stop/target، ترتیب برخورد درون‌کندلی، spread متغیر، commission واقعی، slippage، swap، gap و fill واقعی باید در پروتکل‌های بعدی اضافه شوند.
3. Outcomeها هنوز به evaluator آماری تفکیک‌شده و گزارش OOS خانواده/ابزار/نماد/رژیم متصل نشده‌اند.
4. کنترل کامل point-in-time برای خبرها، داده‌های بازنگری‌شده و همهٔ featureها هنوز تکمیل نشده است.
5. Drift monitoring و پیشنهاد اصلاح هنوز به این ledger متصل نشده‌اند.
6. دفتر SQLite در برابر تغییرات از طریق trigger و هش زنجیره‌ای قابل‌تشخیص است؛ این طراحی به‌تنهایی تضمین ذخیره‌سازی WORM خارج از میزبان یا مقاومت در برابر مهاجم دارای اختیار کامل فایل/دیتابیس نیست.
7. این پیاده‌سازی هیچ روش یا خانواده‌ای را علمی تأیید نمی‌کند و هیچ سیگنال یا معامله‌ای منتشر نمی‌کند.

## 5. گام بعدی

1. دریافت نتیجهٔ CI 1832 و بررسی هر دو Job و جزئیات تست.
2. رفع تمام خطاها و اجرای مجدد CI.
3. افزودن تست tamper از مسیر API و تست race/idempotency در ثبت همزمان.
4. اتصال candidate registration به خروجی فرصت/گزارش خانواده، بدون اعتماد به gateهای caller.
5. طراحی evaluator outcome تفکیک‌شده، با حداقل نمونه و بازهٔ عدم‌قطعیت.
6. طراحی temporal contract و تست look-ahead برای تمام منابع داده.
7. حفظ همهٔ شکست‌ها و candidateهای abstain/rejected/late.

## 6. مرزهای ثابت

پروژه همچنان مستقل از ELIA QUANT، ELIA98 و YK65 است. هیچ Merge، Release، Deployment، اتصال بروکر یا معاملهٔ واقعی انجام نشده است. PR #15 باز و Draft باقی می‌ماند. وضعیت علمی اجزای جدید `IMPLEMENTED_UNVALIDATED` و وضعیت کل سامانه `SHADOW_RESEARCH_ONLY` است.

---

**پایان گزارش — IMI-OUTCOME-PROGRESS-003**


---

## 7. الحاقیهٔ نهایی اعتبارسنجی — 2026-12-20

### CI مرحلهٔ قبلی
CI شمارهٔ **1824** با Run ID `50624582284` موفق شد؛ هر دو Job تست و بسته‌بندی منبع موفق بودند.

### چرخهٔ اصلاح تست‌های Outcome Ledger
دو اجرای اولیهٔ CI برای تغییرات Outcome Ledger، دو عدم‌تطابق در assertion تست‌ها را نشان دادند:
- تست افق تکمیل‌نشده پیش از رسیدن به اولین کندل آینده متوقف می‌شد؛
- متن خطای timestamp بدون timezone با عبارت مورد انتظار تست یکسان نبود.

این موارد اصلاح شدند. تست‌ها به‌جای پنهان‌کردن خطا، اکنون دقیقاً حالت pending horizon و timezone نامعتبر را بررسی می‌کنند.

### نتیجهٔ نهایی کد فعلی
CI شمارهٔ **1843**، Run ID `50629058556`، برای commit `5d11a5cd085f8ca188faecbe6156024611acac07` با موفقیت کامل شد.

- Job `test`: موفق؛ **516 passed، صفر failed، یک warning**؛
- نصب وابستگی‌ها: موفق؛
- `compileall`: موفق؛
- اعتبارسنجی JavaScript داشبورد: موفق؛
- Job `source-package`: موفق؛
- ساخت و بارگذاری بستهٔ منبع: موفق.

این نتیجه، کد و تست‌های جدید Outcome Ledger، API، idempotency، بررسی هش، و جلوگیری از استفاده از snapshot آیندهٔ ازپیش‌بارگذاری‌شده را در بر می‌گیرد.

### وضعیت دقیق قابلیت
Outcome Ledger و API آن اکنون در سطح تست نرم‌افزاری داخلی موفق‌اند؛ وضعیت علمی همچنان `IMPLEMENTED_UNVALIDATED` است. این موفقیت هیچ ادعایی دربارهٔ سودآوری، دقت پیش‌بینی یا تأیید پنج دروازهٔ علمی ایجاد نمی‌کند.

### گام بعدی توسعه
1. افزودن ثبت خودکار candidate از خروجی Opportunity Discovery و گزارش مدیران چهار خانواده؛
2. نگهداری provenance کامل منبع/مجوز/dataset برای snapshot تصمیم و outcome؛
3. طراحی ارزیابی تفکیک‌شدهٔ outcome بر اساس خانواده، ابزار، نماد، افق و رژیم؛
4. تعریف معیارها و baseline قبل از آزمون و محاسبهٔ عدم‌قطعیت؛
5. توسعهٔ temporal contract برای داده‌های point-in-time و آزمون نشت آینده؛
6. حفظ ABSTAIN، rejected، late و شکست‌ها در گزارش‌ها.

**محدودیت‌های ثابت:** هیچ Merge، Release، Deployment، اتصال بروکر یا معاملهٔ واقعی انجام نشده است. PR #15 باز و Draft باقی می‌ماند. استقلال از ELIA QUANT، ELIA98 و YK65 حفظ می‌شود.


## 8. گام بعدی اجراشده: ثبت خودکار فرصت‌های کشف‌شده

در ادامهٔ همین مرحله، اتصال افزایشی بین Opportunity Discovery و Outcome Ledger اضافه شد.

- مسیر `POST /api/research/intelligence/discover/{snapshot_id}` پس از کشف، candidateهای چهار خانواده را برای ارزیابی آینده ثبت می‌کند.
- برای هر خانواده شناسهٔ idempotent بر اساس snapshot و نسخهٔ discovery ساخته می‌شود؛ فراخوانی تکراری candidate تازه و تکراری نمی‌سازد.
- جهت `WAIT` به `ABSTAIN` تبدیل می‌شود تا abstention نیز در دفتر شواهد باقی بماند.
- ثبت خودکار فقط با مدل کامل هزینهٔ spread، commission، slippage و swap انجام می‌شود؛ در نبود هزینه‌ها، discovery انجام می‌شود اما ثبت outcome با وضعیت `SKIPPED_COST_MODEL_NOT_CONFIGURED` متوقف می‌ماند.
- منبع، مرجع مجوز و شناسهٔ dataset ثبت می‌شوند؛ provenance تأییدنشده به‌عنوان تأییدشده نمایش داده نمی‌شود.
- هر پنج gate صریحاً `NOT_EVALUATED` ثبت می‌شوند؛ کشف فرصت به معنی عبور از gate نیست.
- هیچ سیگنال، سفارش یا ارتقای عملیاتی ایجاد نمی‌شود.

### CI شمارهٔ 1848
CI شمارهٔ **1848**، Run ID `50629320486`، برای commit `875790b905cbd382f4903f34c32af6e3c0b65294` با موفقیت کامل شد:
- تست‌ها: **518 passed، صفر failed، یک warning**؛
- compileall و اعتبارسنجی JavaScript: موفق؛
- ساخت و بارگذاری بستهٔ منبع: موفق.

بنابراین ثبت خودکار discovery candidate نیز در سطح تست نرم‌افزاری داخلی اعتبارسنجی شده است. این امر همچنان اثبات عملکرد پیش‌بینی یا سودآوری نیست.

### گام بعدی
اتصال خودکار گزارش‌های مدیران چهار خانواده و اسکنرهای اختصاصی به همین قرارداد candidate، سپس ساخت evaluator تفکیک‌شده و temporal point-in-time contract. پیش از هر مقایسهٔ عملکردی باید معیار، افق و هزینه‌ها از قبل ثبت شده باشند.


## 9. اتصال گزارش مدیران چهار خانواده — پیاده‌سازی و آزمون موفق

Outcome Ledger اکنون از دو مسیر مستقل candidate دریافت می‌کند:
1. Opportunity Discovery؛
2. گزارش ثبت‌شدهٔ Family Manager در چرخهٔ `ResearchDirector`.

تغییرات:
- `ResearchDirector` در صورت پیکربندی، snapshot هر lane را در `SnapshotRegistry` ذخیره و هش آن را دوباره می‌خواند.
- پس از ثبت گزارش مدیر خانواده، candidate مرتبط با report ID و report SHA-256 در Outcome Ledger ثبت می‌شود.
- چهار خانواده با شناسهٔ idempotent مستقل ثبت می‌شوند.
- اگر snapshot قابل ذخیره/اعتبارسنجی نباشد یا مدل هزینه کامل نباشد، ثبت candidate با وضعیت skip گزارش می‌شود؛ اجرای گزارش سازمانی به‌صورت مصنوعی موفق جلوه داده نمی‌شود.
- وضعیت gateها `NOT_EVALUATED` می‌ماند و اطلاعات گزارش مدیر صرفاً provenance/شواهد پژوهشی است.
- نتیجهٔ capture در خروجی `ResearchDirector` قابل مشاهده است؛ دفتر گزارش مدیران و دفتر outcome از نظر نقش و مسئولیت تفکیک شده‌اند.

### CI شمارهٔ 1853
CI شمارهٔ **1853**، Run ID `50629633810`، برای commit `1804b17c62d44fcaa4453f9a5dabd6391e215d57` با موفقیت کامل شد:
- **519 passed، صفر failed، یک warning**؛
- compileall موفق؛
- اعتبارسنجی JavaScript موفق؛
- ساخت و بارگذاری بستهٔ منبع موفق.

### وضعیت کنونی و گام بعدی
ثبت candidate از discovery و گزارش مدیران چهار خانواده در سطح نرم‌افزاری تست شده است. گام بعدی، ساخت evaluator مستقل outcome است که:
- فقط candidateهای دارای outcome کامل و provenance مناسب را وارد محاسبه کند؛
- نتایج را بر اساس خانواده، scanner، نماد، افق و رژیم تفکیک کند؛
- abstention، دیررس، دادهٔ ناقص و outcome pending را جدا گزارش کند؛
- MAE/کالیبراسیون/بازده خالص و baseline را فقط در taskهای متناسب محاسبه کند؛
- اندازهٔ نمونه، بازهٔ عدم‌قطعیت و محدودیت داده را همراه هر معیار نشان دهد؛
- هیچ ارتقای خودکار یا ادعای سودآوری تولید نکند.

پس از آن، temporal point-in-time contract برای خبر، دادهٔ اقتصادی بازنگری‌شده و زمان واقعی دسترسی به featureها تکمیل خواهد شد.


## 10. Outcome Evaluator — نسخهٔ نخست

ماژول `app/research/outcome_evaluator.py` و مسیر `GET /api/research/outcomes/performance` افزوده شدند.

قابلیت‌های نسخهٔ نخست:
- خواندن کامل تاریخچهٔ ledger پس از بررسی زنجیرهٔ تمامیت؛
- اتصال candidate و outcome با شناسهٔ تغییرناپذیر؛
- تفکیک گروه‌ها بر اساس خانواده، engine، scanner، نماد، timeframe، افق، regime و session؛
- حذف از محاسبات عملکردی هر نتیجه‌ای که provenance دادهٔ تصمیم یا نتیجه تأییدشده نیست؛
- تفکیک candidateهای pending، resolved، abstain، invalid و provenance نامعتبر؛
- محاسبهٔ نرخ بازده خالص مثبت پس از هزینه‌ها؛
- محاسبهٔ directional accuracy جدا از بازده خالص؛
- Wilson 95% interval برای نرخ‌ها؛
- میانگین، میانه، profit factor و بازهٔ توصیفی میانگین با sample standard deviation؛
- حداقل تعداد outcome و تعداد روزهای مستقل پیش از نمایش وضعیت گروه.

وضعیت گروه حتی با نمونهٔ کافی فقط `DESCRIPTIVE_ONLY_REQUIRES_INDEPENDENT_REVIEW` است. این گزارش به‌تنهایی OOS approval، calibration، اثبات سودآوری یا عبور از پنج gate نیست.

### CI شمارهٔ 1865
CI شمارهٔ **1865**، Run ID `50630145658`، برای commit `5da700e90cc1e717b9e65fef3a20980b808e2166` موفق شد:
- **524 passed، صفر failed، یک warning**؛
- compileall و اعتبارسنجی JavaScript موفق؛
- ساخت و بارگذاری بستهٔ منبع موفق.

### محدودیت‌های باقی‌ماندهٔ evaluator
1. برچسب‌های regime و session برای همهٔ مسیرهای ثبت خودکار هنوز از یک point-in-time classifier معتبر تأمین نمی‌شوند؛ مقدار UNKNOWN نباید به‌عنوان تفکیک واقعی بازار تفسیر شود.
2. split رسمی train/validation/untouched temporal holdout و purged walk-forward هنوز به evaluator متصل نشده‌اند.
3. multiple-testing correction و کنترل انتخاب پس از مشاهدهٔ نتایج هنوز تکمیل نشده‌اند.
4. calibration احتمالات فقط پس از تعریف و ثبت خروجی probability در قرارداد candidate و داشتن نمونهٔ کافی قابل انجام است.
5. مدل fixed-horizon هنوز stop/target path، intrabar ordering و fill واقعی را پوشش نمی‌دهد.
6. drift monitoring و هشدار افت عملکرد هنوز ساخته نشده‌اند.

گام بعدی: تکمیل point-in-time data contract، سپس regime/session tagging بدون look-ahead و در ادامه طراحی splitهای زمانی و baselineهای از پیش ثبت‌شده.


## 11. قرارداد زمانی point-in-time و جلوگیری از نشت آینده

ماژول `app/research/temporal_contract.py` افزوده و به ثبت candidate متصل شد.

کنترل‌های پیاده‌سازی‌شده:
- هر feature باید نام، شناسهٔ منبع، SHA-256 معتبر، زمان رخداد و زمان دسترسی اولیه داشته باشد.
- زمان تصمیم و زمان‌های feature باید timezone-aware باشند.
- feature مشاهده‌شده فقط وقتی پذیرفته می‌شود که هم زمان رخداد و هم زمان دسترسی/بازنگری آن از زمان تصمیم عبور نکرده باشد.
- featureهای رویداد آینده فقط با نوع صریح `KNOWN_FUTURE_EVENT` و در صورت دسترسی پیش از تصمیم مجازند؛ این قاعده برای دادهٔ مشاهده‌شده برقرار نیست.
- بازنگری دیرهنگام یک مقدار، حتی اگر نسخهٔ اولیه به‌موقع بوده باشد، برای تصمیم گذشته قابل استفاده نیست.
- نام feature تکراری، hash نامعتبر، زمان ناقص یا دادهٔ دیررس باعث رد بستهٔ feature می‌شود.
- snapshot OHLC موجود به‌عنوان حداقل manifest ثبت می‌شود؛ زمان epoch به UTC تبدیل می‌شود.
- مسیر ثبت دستی candidate و مسیرهای خودکار Opportunity Discovery و گزارش مدیران خانواده از قرارداد زمانی استفاده می‌کنند؛ در خطا ثبت candidate متوقف می‌شود و skip علت‌دار گزارش می‌شود.

**مرز اعتبار:** این پیاده‌سازی یک قرارداد و کنترل point-in-time در سطح برنامه است. هنوز اثبات نمی‌کند که تمام vendorها تاریخچهٔ revision کامل و قابل اعتماد دارند یا هر feature بیرونی به‌طور مستقل از منبع اصلی ممیزی شده است. اتصال vendor، دریافت نسخه‌های تاریخی، کنترل clock skew و آزمون نشت در کل pipeline همچنان لازم است.

### CI شمارهٔ 1874
- Run ID: `50630484651`
- نتیجه: **موفق**
- تست‌ها: **532 passed، صفر failed، یک warning**
- Jobهای `test` و `source-package`: هر دو موفق
- اعتبارسنجی compileall، JavaScript و بستهٔ منبع در workflow تکمیل شد.

### خطای موقت CI شمارهٔ 1871
Run قبلی `50630431475` دو تست مرتبط با ثبت خودکار Opportunity Discovery و ResearchDirector را به‌دلیل fixture فاقد timestamp کندل رد کرد. fixture اصلاح شد و اجرای بعدی شمارهٔ 1874 سبز شد. بنابراین نتیجهٔ شکست قبلی پنهان یا حذف نشده؛ علت و اصلاح آن در این سند ثبت است.

