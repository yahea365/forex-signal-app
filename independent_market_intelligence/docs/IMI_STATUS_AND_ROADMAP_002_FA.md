# سند جامع وضعیت، دستاوردها و نقشهٔ راه توسعه
## Independent Market Intelligence — Autonomous Quantitative Research Lab

**شناسه:** IMI-STATUS-ROADMAP-002  
**نسخه:** 1.1  
**تاریخ ثبت:** 2026-12-20  
**زبان:** فارسی  
**مخزن:** `yahea365/forex-signal-app`  
**شاخهٔ مرجع:** `independent-market-intelligence/bootstrap`  
**PR مرتبط:** #15 — باز و Draft  
**وضعیت کلان:** `SHADOW_RESEARCH_ONLY` / پژوهشی، غیرعملیاتی، نیازمند ادامهٔ اعتبارسنجی

> این سند گزارش وضعیت بر پایهٔ اطلاعات ثبت‌شده تا زمان تهیه است. وجود کد یا موفقیت تست نرم‌افزاری به‌تنهایی اثبات اعتبار علمی، سودآوری یا آمادگی معامله نیست.

## 1. هدف و مرزهای غیرقابل‌مذاکره

هدف پروژه ایجاد یک آزمایشگاه مستقل هوش و پژوهش بازار است که فرصت‌ها و فرضیه‌ها را کشف کند، شواهد را به‌صورت قابل‌بازتولید ثبت کند، عملکرد خود را در طول زمان بسنجد و ضعف‌های خود را بدون دستکاری معیارها آشکار سازد.

این پروژه مستقل از **ELIA QUANT، ELIA98 و YK65** است. هیچ اتصال، ادغام، تغییر کد، داده، سرویس، تنظیمات یا انتشار در آن پروژه‌ها مجاز نیست.

قواعد ثابت:
1. هیچ Merge، Release، Deployment، اتصال بروکر یا معاملهٔ واقعی بدون مجوز جداگانه انجام نمی‌شود.
2. تغییرات افزایشی و مستند هستند؛ هسته‌ها و اسناد موجود حذف یا بازنویسی نمی‌شوند.
3. چهار خانوادهٔ مستقل `SCALP`، `SWING`، `MULTI_DAY` و `FUTURE_TURNING_POINT` حفظ می‌شوند.
4. خروجی متخصصان مشورتی است؛ اختلاف‌نظر و abstention حفظ می‌شود.
5. هیچ روش/ابزار پیش از ارزیابی معتبر OOS و تأیید علمی عملیاتی نمی‌شود.
6. هیچ قیمت یا دادهٔ مصنوعی برای پرکردن خلأ feed ساخته نمی‌شود؛ کمبود داده یعنی `WAIT/NO_DATA`.

## 2. وضعیت فعلی GitHub و CI

- شاخه: `independent-market-intelligence/bootstrap`.
- PR #15 باز و Draft است؛ ادغام نشده.
- HEAD بررسی‌شده پیش از اصلاح: `784684b374f19ded0800050f20aa1e8350475227`.
- CI run `50641554419` (#1976) برای همین HEAD شکست خورد: **620 passed، 1 failed، 1 warning**.
- compileall و بررسی syntax داشبورد موفق بودند؛ job بسته‌بندی به‌دلیل وابستگی به job تست اجرا نشد.
- تنها شکست گزارش‌شده: `tests/test_risk_exit_engine.py::test_risk_exit_plan_is_structural_and_research_only`.
- علت: تابع `build_risk_exit_plan` مقدار پیش‌فرض `structure_lookback=12` داشت، اما validator مقادیر کمتر از 15 را رد می‌کرد؛ بنابراین فراخوانی پیش‌فرض به‌اشتباه `UNAVAILABLE` برمی‌گرداند.

## 3. اصلاح انجام‌شده در این ادامه

در commit زیر فقط فایل پژوهشی مربوط به هندسهٔ حد ضرر/هدف اصلاح شد:

- Commit: `11c547424066c4915d705799030a974ff6260b55`.
- مسیر: `independent_market_intelligence/app/research/risk_exit_engine.py`.
- مقدار پیش‌فرض `structure_lookback` از 12 به 15 هماهنگ شد تا با حداقل طول مورد انتظار validator سازگار باشد.
- توضیح مستند در docstring اضافه شد.
- هیچ پارامتر پژوهشی به‌عنوان بهینه/کالیبره‌شده معرفی نشد؛ وضعیت پارامترها همچنان `UNVALIDATED_RESEARCH_PARAMETERS_REQUIRE_PREREGISTERED_OOS_TESTS` است.
- این اصلاح صرفاً ناسازگاری پیش‌فرض و validator را برطرف می‌کند؛ تأیید علمی یا اقتصادی محسوب نمی‌شود.

**وضعیت CI پس از اصلاح:** در زمان ثبت این نسخه هنوز اجرای جدید برای commit اصلاحی از API در دسترس نبود؛ بنابراین نتیجهٔ اصلاح تأییدنشده است و باید run بعدی بررسی شود.

## 4. ممیزی Outcome و حد ضرر/هدف

### 4.1 قابلیت‌های موجود و تأییدشده در کد

- دفتر outcome به‌صورت append-only و زنجیرهٔ هش نگهداری می‌شود.
- ثبت candidate باید پیش از مشاهدهٔ outcome انجام شود و به snapshot اصلی، checksum، نماد، timeframe، زمان تصمیم، نسخهٔ engine/scanner/policy و هزینه‌ها متصل است.
- پروتکل ثابت‌افق موجود است: ورود از اولین open پس از decision time و خروج در close افق ازپیش‌ثبت‌شده.
- پروتکل جداگانهٔ `OHLC_BRACKET_CONSERVATIVE_V1` برای stop-loss و take-profit وجود دارد.
- مسیر resolve براکت از snapshot ذخیره‌شدهٔ بعدی استفاده می‌کند؛ قیمت‌های outcome از payload دلخواه caller پذیرفته نمی‌شوند.
- برای BUY و SELL ترتیب stop/target به‌صورت آینه‌ای بررسی می‌شود.
- عبور قیمت از stop با gap در open بدتر ثبت می‌شود؛ عبور از target با gap به قیمت بهتر از limit اعتبار داده نمی‌شود.
- اگر high و low یک کندل هر دو barrier را لمس کنند، ترتیب درون‌کندلی از OHLC قابل استنتاج نیست؛ outcome با `AMBIGUOUS_INTRABAR_UNRESOLVED` ثبت و از معیار عملکرد حذف می‌شود، نه اینکه ترتیب دلخواه حدس زده شود.
- هزینه‌های spread، commission، slippage و swap از بازده ناخالص کسر می‌شوند.
- خروجی‌ها همچنان پژوهشی‌اند؛ هیچ order، position sizing یا promotion ایجاد نمی‌کنند.

### 4.2 شکاف‌های باقی‌مانده در Outcome

1. مسیرهای خودکار ثبت candidate از Opportunity Discovery و Family Manager فعلاً به‌طور پیش‌فرض پروتکل fixed-horizon ثبت می‌کنند؛ استفاده از stop/target در این مسیرها باید جداگانه و با اتصال به risk plan معتبر و snapshot مبنا تکمیل شود.
2. قرارداد هزینهٔ bps باید از نظر مبنای محاسبه، زمان اخذ، نوع حساب و جلوگیری از دوباره‌شماری spread/commission/slippage/swap مستند و تست شود.
3. OHLC قادر به بازسازی ترتیب درون‌کندلی، bid/ask واقعی، صف اجرا، partial fill، latency و impact نیست؛ برای چنین ادعاهایی دادهٔ tick/quote و قرارداد اجرای مجاز لازم است.
4. stop/targetهای فعلی خروجی هندسهٔ پژوهشی‌اند؛ پارامترهای ATR و reward/risk هنوز OOS و مستقل اعتبارسنجی نشده‌اند.
5. تست‌های API باید ثبت/resolve براکت، snapshot identity، ingestion time، idempotency، عدم امکان resolve با پروتکل اشتباه، provenance و tamper را پوشش دهند.
6. ارزیابی walk-forward باید پروتکل‌های outcome متفاوت را جدا نگه دارد و هیچ candidate حل‌نشده یا مبهمی را به‌عنوان برد/باخت وارد نکند.

### 4.3 معیار پذیرش مرحلهٔ بعد

- ثبت براکت باید stop و target را پیش از مشاهدهٔ آینده freeze کند.
- resolve فقط با snapshot ذخیره‌شده‌ای انجام شود که پس از ثبت candidate دریافت شده باشد.
- geometry باید برای جهت، entry و stop/target سازگار باشد.
- هر outcome باید resolution method، exit reason، هزینه‌ها، snapshot hash و provenance داشته باشد.
- ambiguous intrabar، دادهٔ ناقص، source نامعتبر یا checksum mismatch باید fail-closed بماند.
- هیچ میانگین عملکردی بدون تفکیک protocol، خانواده، نماد، timeframe و افق ارائه نشود.
- گزارش‌ها باید تعداد candidateهای pending، abstain، ambiguous، invalid و eligible را جداگانه نشان دهند.

## 5. نقشهٔ راه اجرایی بعدی

### گام A — تثبیت CI
1. اجرای CI روی HEAD جدید `11c547424066c4915d705799030a974ff6260b55` را پیدا و تا پایان بررسی کن.
2. اگر همان تست شکست خورد، log کامل و مقادیر ورودی را بررسی کن؛ شکست را با تغییر assertion پنهان نکن.
3. اگر تست سبز شد، تمام jobهای test و source-package را بررسی و نتیجه را با commit دقیق ثبت کن.

### گام B — تکمیل stop/target outcome
4. اتصال Family Manager risk-exit plan به candidate registration را بررسی کن؛ فقط plan معتبر و دارای stop/target عددی و geometry سازگار می‌تواند protocol براکت را preregister کند.
5. candidateهایی که plan ندارند باید صریحاً fixed-horizon یا abstain باقی بمانند؛ stop/target پس از مشاهدهٔ آینده اضافه نشود.
6. تست‌های API برای BUY/SELL، stop gap، target gap، هر دو barrier در یک کندل، incomplete horizon، wrong snapshot، replay، mismatch protocol و provenance اضافه/تکمیل شوند.
7. هزینه‌ها و مبنای bps را مستند کن و از double-count جلوگیری کن.
8. evaluator باید پروتکل‌ها را جدا نگه دارد و فقط outcomeهای eligible را در معیارهای مربوط وارد کند.

### گام C — temporal و statistical OOS
9. زمان ایجاد snapshot outcome باید پس از ثبت candidate باشد و source timestamp با آخرین candle سازگار باشد.
10. purge/embargo و timestampهای train/test دوباره بررسی شوند.
11. گزارش عملکرد باید بر اساس family، engine، scanner، policy، symbol، timeframe، protocol و market context تفکیک شود.
12. عدم‌قطعیت، تعداد date clusters، اندازه نمونه و نتایج منفی نمایش داده شود؛ هیچ درصد دقت/سود تضمین نشود.

### گام D — اعتبارسنجی و زیرساخت
13. provider واقعی فقط پس از vendor، license، dataset identity و credentials مستقل فعال می‌شود.
14. repo مستقل، امنیت egress/DNS، متخصص AI بیرونی و محیط staging هنوز موانع حل‌نشده‌اند.
15. هرگونه Merge، Deploy، broker، live signal و real-money execution نیازمند مجوز جداگانه است.

## 6. محدودیت‌های ادعا

- موفقیت تست نرم‌افزاری اثبات سودآوری یا اعتبار علمی نیست.
- هیچ دادهٔ واقعی مجاز یا provider فعال صرفاً از روی کد فرض نمی‌شود.
- هیچ درصد win-rate یا دقت تضمین‌شده‌ای اعلام نمی‌شود.
- هیچ روش یا پارامتر پژوهشی پیش از پنج gate علمی و OOS مستقل تأییدشده، عملیاتی نیست.
- پروژه تا اطلاع بعدی `SHADOW_RESEARCH_ONLY`، `signal_emission=DISABLED` و `trading=DISABLED` باقی می‌ماند.

## 7. مرجع‌ها

- PR #15: https://github.com/yahea365/forex-signal-app/pull/15
- شاخه: https://github.com/yahea365/forex-signal-app/tree/independent-market-intelligence/bootstrap
- شکست CI #1976: https://github.com/yahea365/forex-signal-app/actions/runs/50641554419
- مسیر outcome bracket: `independent_market_intelligence/app/research/outcome_bracket.py`
- مسیر API outcome: `independent_market_intelligence/app/research/outcome_api.py`

**پایان — IMI-STATUS-ROADMAP-002 نسخهٔ 1.1**


## 8. نتیجهٔ اعتبارسنجی اصلاح risk-exit

- CI run `50642495895` (#1977) روی commit کد `11c547424066c4915d705799030a974ff6260b55` با وضعیت **SUCCESS** پایان یافت.
- تست‌ها: **621 passed, 0 failed, 1 warning**.
- `compileall` و بررسی syntax جاوااسکریپت داشبورد موفق بودند.
- job ساخت بستهٔ source-package نیز موفق شد و artifact تست/بسته‌بندی آپلود شد.
- این نتیجه فقط رفتار نرم‌افزار و بسته‌بندی را برای همان commit تأیید می‌کند؛ اعتبار علمی stop/target، سودآوری، مجوز داده یا آمادگی عملیاتی را اثبات نمی‌کند.
- CI run بعدی `50642576925` (#1978) برای commit مستندات جاری در زمان ثبت این یادداشت هنوز در حال اجرا بود؛ کد runtime آن نسبت به commit کد تست‌شده تغییر نکرده است.

### وضعیت دقیق کار بعدی
- [x] رفع ناسازگاری default `structure_lookback` با validator.
- [x] اجرای کامل تست‌ها و source-package روی commit اصلاح کد.
- [ ] اتصال کنترل‌شدهٔ risk-exit plan معتبر Family Manager به ثبت خودکار candidate با پروتکل `OHLC_BRACKET_CONSERVATIVE_V1`.
- [ ] تست‌های منفی برای plan نامعتبر، جهت ناسازگار، snapshot/hash متفاوت و stop/target نامعتبر.
- [ ] بررسی مبنای هزینه‌های bps و جلوگیری از دوباره‌شماری.
- [ ] ارزیابی walk-forward تفکیک‌شده بر اساس outcome protocol.

