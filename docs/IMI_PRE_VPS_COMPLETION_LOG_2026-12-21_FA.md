# گزارش تکمیل کارهای قابل انجام پیش از VPS — ۲۱ دسامبر ۲۰۲۶

**پروژه:** Independent Market Intelligence — Autonomous Quantitative Research Lab  
**مخزن:** `yahea365/forex-signal-app`  
**شاخه:** `independent-market-intelligence/bootstrap`  
**PR:** #15 — Open / Draft / Unmerged  
**HEAD کد تأییدشده در CI:** `1c62213d60a5adb3bf53d9f30e387705f45271a2`  
**پس از CI:** فقط commitهای مستنداتی برای تکمیل همین گزارش ثبت شده‌اند؛ هیچ کد اجرایی پس از HEAD تأییدشده تغییر نکرده است.  
**وضعیت CI:** `GREEN_ON_LAST_CODE_HEAD` — run 2647؛ commit گزارش بعد از آن فقط مستندات را تغییر داده است.  
**دامنه:** تکمیل و ممیزی مهندسی قابل انجام بدون خرید یا راه‌اندازی VPS

## 1. نتیجه نهایی CI روی آخرین HEAD

GitHub Actions run **2647 / 50776895644** دقیقاً روی HEAD بالا با وضعیت `completed / success` پایان یافت.

- pytest: **917 passed, 0 failed, 1 warning**.
- Python `compileall`: موفق.
- بررسی syntax جاوااسکریپت داشبورد: موفق.
- اعتبارسنجی Docker Compose: موفق.
- ساخت runtime image: موفق.
- ساخت source archive پاک و امن: موفق.
- بارگذاری هر دو artifact تست و بسته منبع: موفق.

[مشاهده اجرای نهایی CI شماره 2647](https://github.com/yahea365/forex-signal-app/actions/runs/50776895644)

Artifactهای آخرین HEAD:
- `imi-research-source-1c62213d60a5adb3bf53d9f30e387705f45271a2` — شناسه `17427652422`، انقضا ۴ ژانویه ۲۰۲۷.
- `imi-test-diagnostics-1c62213d60a5adb3bf53d9f30e387705f45271a2` — شناسه `17427126755`، انقضا ۲۸ دسامبر ۲۰۲۶.

شکست‌های میانی 2617، 2619، 2622، 2623 و 2640 روی نسخه‌های واسط بودند و از لاگ‌ها به ترتیب به آزمون‌های scheduler، تنظیم provider allowlist، timestampهای fixture و assertion قدیمی هزینه‌های EA نسبت داده شدند. هر مورد اصلاح شد؛ اجرای نهایی 2647 روی HEAD دقیق بالا سبز است. این شکست‌های واسط به‌عنوان نتیجه نهایی پنهان نشده‌اند.

## 2. ساختار پنج‌خانواده‌ای سازمان

Manifest سازمان اکنون پنج عضو را صریحاً ثبت می‌کند:

1. **SCALP** — تیم اصلی افق کوتاه.
2. **SWING** — تیم اصلی افق میان‌مدت.
3. **MULTI_DAY** — تیم اصلی افق چندروزه.
4. **FUTURE_TURNING_POINT** — تیم مستقل تشخیص کف/سقف و تغییر مسیر.
5. **INDEPENDENT_AI** — خانواده پژوهشی مستقل برای candidateهای هوش مصنوعی، با دفتر candidate و دفتر بازبینی Chief جداگانه.

چهار خانواده نخست، چهار مسیر اصلی تولید candidateهای معاملاتی پژوهشی هستند. خانواده پنجم افق معاملاتی پنجم نیست و به‌جای خانواده‌های اصلی یا مدیران و دفاتر ریسک آنها نمی‌نشیند. خانواده AI فعلاً **candidate-only** است؛ هیچ ارائه‌دهنده خارجی به آن متصل نشده و خروجی آن رأی، veto، گواهی علمی، سیگنال یا سفارش محسوب نمی‌شود.

## 3. حاکمیت، ارزیابی و یادگیری سازمانی

موارد زیر در کد، API، دفترهای append-only و آزمون‌ها وجود دارند:

- مدیر مستقل و roster متخصصان برای هر یک از چهار خانواده اصلی.
- نقش تشخیص نیاز پژوهشی و مخترع در هر خانواده.
- `INVENTION-EVALUATOR-001` برای غربال اولیه شواهد اختراع؛ مخترع حق ارزیابی نهایی اختراع خود را ندارد.
- `INDEPENDENT-SCIENTIFIC-REVIEWER-001` و زنجیره نهایی علمی جداگانه برای گواهی مستقل.
- `NIGHTLY-EVALUATOR-001` و ممیزی شبانه کل گزارش‌های خانواده‌ها، شواهد، نتایج و سلامت مدل.
- `WEEKLY-QUALITY-OFFICE-001` با دفتر append-only و گزارش کیفیت هفتگی.
- Chief Inbox برای دریافت گزارش‌های خانواده، ارزیابی‌ها، ممیزی‌ها و یافته‌های دفتر کیفیت.
- ثبت گزارش‌های خانواده و طرح‌های خروج در دفترهای مجزا؛ سیاست‌های خروج هنوز `UNVALIDATED_RESEARCH_POLICY` هستند.
- دفتر مستقل candidateهای AI و بازبینی جداگانه Chief.

زمان‌بندی پیش‌فرض scheduler:
- ممیزی شبانه: هر روز ساعت ۲۲:۳۰.
- دفتر کیفیت هفتگی: یکشنبه ساعت ۲۰:۰۰.
- منطقه زمانی پیش‌فرض: `Europe/Berlin`؛ قابل تنظیم با `IMI_TIMEZONE`.

**محدودیت اجرا:** scheduler درون فرایند برنامه اجرا می‌شود. بدون میزبان همیشه‌روشن، زمان‌بندی شبانه/هفتگی به‌صورت ۲۴/۷ تضمین نمی‌شود. کد و آزمون زمان‌بندی آماده‌اند، اما اجرای پایدار و مشاهده‌شده در محیط دائمی به میزبان نیاز دارد.

امتیاز دفتر کیفیت، کیفیت فرایند و قابلیت ردیابی شواهد را می‌سنجد؛ نباید به‌عنوان Win Rate، دقت پیش‌بینی یا سودآوری تفسیر شود.

## 4. ابزارها، علوم و شناسه‌گذاری زمینه‌ای

مسیرهای تشخیص ثبت‌شده در manifest:
- مجموعه اسکنرهای فنی/آماری: تشخیص ساختار کندل، آناتومی موج، تحلیل طیفی، تغییر نقطه، GARCH و state-space/Kalman.
- کشف فرصت پژوهشی میان‌خانواده‌ای.
- تشخیص تخصصی کف/سقف و turning point.

این مسیرها شواهد موازی تولید می‌کنند، نه رأی اکثریت؛ چون بخشی از ورودی آنها snapshot مشترک است، استقلال آماری آنها ادعا نشده است.

رجیستری تخصص ابزارها شناسه پایدار `tool_id` و شناسه پروفایل `profile_id` را به ابعاد زیر مقید می‌کند:
- نماد و خانواده جفت‌ارز؛
- خانواده پژوهشی و افق؛
- سشن بازار؛
- رژیم بازار؛
- وضعیت رویداد و نوع رویداد.

انتخاب ابزار بر اساس تطبیق دقیق زمینه انجام می‌شود. شواهد OOS، تاریخچه مستقل، هزینه‌ها، provenance و بازبینی لازم‌اند؛ صرف ثبت شناسه یا اجرای موفق ابزار، ارزش پیش‌بینی آن را اثبات نمی‌کند.

**مرز پوشش بازار:** کد فعلی ابزارهای تحلیل را روی snapshotهای معتبر و ثبت‌شده اجرا می‌کند. تا وقتی feed مجاز و universe واقعی نمادها فراهم نشده، «اسکن پیوسته تمام بازار جهانی» یا پوشش زنده همه نمادها قابل ادعا نیست.

## 5. خبر، اقتصاد کلان و هوش مصنوعی خارجی

- adapter عمومی HTTPS برای داده بازار و adapter عمومی context/news/macro آماده پیکربندی هستند.
- قراردادهای provenance، timestamp، dataset/provider/license، کنترل تازگی و fail-closed وجود دارند.
- درگاه متخصصان خارجی و نگاشت role به provider/model/version در کد پشتیبانی می‌شوند.
- خانواده AI پنجم قرارداد candidate، dependency DAG، پیوند به snapshot و lineage، دفتر append-only و Chief inbox دارد.

اما در readiness فعلی، هیچ vendor داده بازار/خبر/کلان و هیچ ارائه‌دهنده خارجی AI به‌صورت تأییدشده متصل نیست. allowlist یا واردکردن نام provider به‌تنهایی اتصال یا توانایی مدل را اثبات نمی‌کند. بنابراین تحلیل واقعی و لحظه‌ای اخبار، داده کلان و پاسخ مدل خارجی تا دریافت credential، مجوز و آزمون اتصال هنوز فعال نیست.

## 6. وضعیت Alpari MT4 Demo

قرارداد `alpari_mt4_demo_contract.py` و تست‌های منفی آن آماده‌اند. این قرارداد موارد زیر را بررسی می‌کند:
- هویت Alpari و MT4 و اعلام صریح حالت DEMO از خود ترمینال؛
- سرور حساب و fingerprint؛
- تازگی شواهد حساب و quote؛
- allowlist نماد، حداقل/حداکثر حجم و lot step؛
- ترتیب صحیح entry/stop-loss/take-profit؛
- سقف spread و ریسک؛
- کلید idempotency.

خروجی قرارداد فقط `PREPARED_NOT_SENT` است. انتقال شبکه‌ای، EA، اتصال به MT4، `OrderSend`، ثبت سفارش بروکر، fill، cancel و reconciliation هنوز پیاده‌سازی و آزمون end-to-end نشده‌اند. تست‌های فعلی قرارداد نرم‌افزاری‌اند، نه آزمایش واقعی حساب Demo.

برای تکمیل مرحله بدون VPS، هنوز باید EA محدود به Demo، شبیه‌ساز قطعی چرخه سفارش، تست‌های قطع اتصال/تکرار/رد/partial fill/cancel و بازبینی استاتیک MQL4 آماده شوند. کامپایل و Strategy Tester به MT4/MetaEditor واقعی نیاز دارد؛ در محیط فعلی دسترسی Windows/MetaEditor تأیید نشده است. هیچ مسیر Live نباید ساخته یا فعال شود.

## 7. کارهای مهندسی انجام‌شده بدون VPS

- تثبیت manifest پنج‌خانواده‌ای و تفکیک روشن چهار مسیر اصلی از خانواده AI.
- رفع regression تست‌های تفکیک خانواده پنجم؛ اجرای نهایی کامل 857 تست سبز.
- تکمیل قرارداد fail-closed آماده‌سازی intent برای Alpari MT4 Demo.
- تکمیل و آزمون دفترهای گزارش، ممیزی و کیفیت و زمان‌بندی داخلی.
- تکمیل شناسه‌گذاری ابزارها بر اساس نماد/افق/سشن/رژیم/رویداد.
- آماده‌سازی Dockerfile و Compose با اجرای non-root، یک scheduler، volume پایدار، healthcheck و تنظیمات محدودکننده.
- ساخت و اعتبارسنجی image و source archive در CI.
- حفظ PR #15 در حالت Open/Draft؛ هیچ merge یا deployment انجام نشده است.

## 8. موانع خارجی و مواردی که نباید صوری بسته شوند

1. **داده بازار:** انتخاب vendor، license، dataset، نمادها و credential امن؛ سپس اتصال read-only و آزمون coverage/freshness/provenance.
2. **خبر و macro:** feed معتبر، مجوز، timestamp/revision و آزمون completeness.
3. **هوش خارجی:** انتخاب provider/model، API key امن، سقف هزینه، حریم خصوصی، اتصال واقعی و fault-injection.
4. **Alpari Demo:** حساب Demo متعلق به مالک، نام دقیق سرور، ارز و نوع حساب، مشخصات قرارداد نمادها و ریسک مصوب.
5. **MT4/Windows:** محیط MT4/MetaEditor برای compile، Strategy Tester و اتصال واقعی Demo.
6. **بازبینی علمی:** reviewer مستقل واقعی، holdout قفل‌شده و عبور مستند از پنج gate ریاضی، آماری، OOS/اطلاعاتی، زمانی و اقتصادی پس از همه هزینه‌ها.
7. **امنیت میزبان:** egress firewall و DNS/IP controls، secret manager، backup/restore، monitoring، kill switch و آزمون بازیابی.
8. **جداسازی مخزن:** مخزن مستقل IMI با سطح دسترسی مصوب هنوز ایجاد نشده است؛ مخزن فعلی با پروژه‌های دیگر مشترک است.

این موارد با تغییر وضعیت سند، تست mock یا خرید VPS حل‌شده تلقی نمی‌شوند.

## 9. وضعیت نهایی و ممنوعیت‌های حفظ‌شده

| مورد | وضعیت |
|---|---|
| سازمان پنج‌خانواده‌ای و manifest | پیاده‌سازی‌شده؛ خانواده پنجم candidate-only |
| چهار مسیر اصلی پژوهش | پیاده‌سازی‌شده در حالت shadow/candidate |
| ارزیابی شبانه و دفتر کیفیت هفتگی | کد و scheduler آماده؛ پایداری ۲۴/۷ منتظر میزبان |
| شناسه‌گذاری زمینه‌ای ابزارها | پیاده‌سازی‌شده؛ ارزش علمی هر ابزار نیازمند OOS |
| داده زنده، خبر و macro | adapter آماده؛ provider/license متصل نیست |
| AI خارجی | درگاه آماده؛ provider متصل و تأیید نشده |
| Alpari MT4 Demo | قرارداد intent آماده؛ EA/bridge و اجرای واقعی موجود نیست |
| CI و source package روی HEAD نهایی | سبز |
| VPS و استقرار | انجام نشده |
| ارسال سیگنال اجرایی و سفارش Demo | غیرفعال |
| سفارش Live و معامله واقعی | ممنوع/غیرفعال |

**قواعد ایمنی:** هیچ merge، deployment، VPS provisioning، اتصال بروکر، ارسال سفارش، فعال‌سازی Live یا تغییر در ELIA QUANT / ELIA98 / YK65 انجام نشده است. PR #15 باید Draft بماند. تا عبور از دروازه‌های مستقل، خروجی‌ها فقط پژوهشی و shadow هستند.

## 10. تکمیل واقعی جدید: شبیه‌ساز چرخه عمر سفارش Demo

در این ادامه، فاصله میان قرارداد ساخت intent و آزمون چرخه سفارش به‌صورت آفلاین پوشش داده شد:

- ماژول جدید `independent_market_intelligence/app/research/demo_order_lifecycle.py` با شناسه `IMI-DEMO-LIFECYCLE-SIM-001` ایجاد شد.
- فقط intent معتبر `ALPARI / MT4 / DEMO / PREPARED_NOT_SENT` را می‌پذیرد؛ Live، وضعیت ارسال‌شده، transport متصل، broker_order_id از پیش‌موجود و intent با digest ناسازگار رد می‌شود.
- رخدادهای ACCEPT، REJECT، PARTIAL_FILL، FILL، CANCEL و EXPIRE قابل شبیه‌سازی‌اند.
- قطع ارتباط، UNKNOWN، reconnect و reconciliation صریح پیاده‌سازی شده‌اند؛ تا پیش از reconciliation، retry/fill حدسی مجاز نیست.
- idempotency برای intent و event پیاده‌سازی شده؛ replay متعارض رد می‌شود.
- overfill، fill ناقصِ برچسب‌خورده به‌عنوان fill کامل، انتقال غیرمجاز از وضعیت نهایی و شناسه بروکر غیرشبیه‌سازی‌شده رد می‌شوند.
- رخدادها با SHA-256 به هم زنجیر می‌شوند و منبع هر رخداد `SIMULATED_BROKER_FIXTURE` است.
- خروجی همواره `simulation_only=true`، `broker_connection=NONE` و `live_routing=FORBIDDEN` را ثبت می‌کند.
- تست‌های جدید در `tests/test_demo_order_lifecycle.py` مسیرهای اصلی، اختلال، reconciliation، idempotency و integrity را پوشش می‌دهند.
- مستند مستقل: `independent_market_intelligence/docs/IMI_DEMO_LIFECYCLE_SIMULATOR_002_FA.md`.

### اعتبارسنجی اصلاحات

- اجرای میانی 2585 روی نسخه پیش از اصلاح assertion یک شکست تستی داشت: شمارش مورد انتظار event chain اشتباه بود (۴ به‌جای ۵). علت از لاگ استخراج شد، assertion اصلاح شد و روی HEAD نهایی دوباره تست شد.
- اجرای نهایی **2586 / 50772661529** روی HEAD نهایی `09bfb46beb35cdd17afea257d82f4551c04c3f23` موفق شد:
  - pytest: **878 passed, 1 warning**.
  - compileall و بررسی syntax داشبورد موفق.
  - اعتبارسنجی Compose، build تصویر runtime و ساخت بسته منبع موفق.
  - هر دو job تست و source-package موفق.

**مرز تکمیل:** این شبیه‌ساز به بروکر یا MT4 وصل نیست و هیچ سفارشی ارسال نمی‌کند. EA واقعی MQL4، کامپایل MetaEditor، آزمون Strategy Tester، اتصال read-only به حساب Demo و آزمون fill واقعی همچنان به ترمینال MT4/Windows، مشخصات سرور و حساب Demo نیاز دارند. هیچ‌یک به‌صورت صوری تکمیل‌شده اعلام نمی‌شود.
## 11. تکمیل واقعی جدید: رجیستری رسیدهای کالیبراسیون OOS

برای بستن بخشی از gap نقشه راه کالیبراسیون، ماژول `app/research/calibration_receipt_registry.py` و آزمون‌های `tests/test_calibration_receipt_registry.py` اضافه شدند.

- رسید فقط برای ارزیابی توصیفی OOS با حداقل نمونه evaluator صادر می‌شود؛ نمونه ناکافی رسید نمی‌گیرد.
- هر رسید به خانواده، نماد، سشن، model_id/version، preregistration_id، holdout_id، dataset SHA-256 و observations SHA-256 مقید است.
- تمام مشاهدات لازم برای replay در receipt نگهداری می‌شوند و گزارش Brier/log-loss/reliability در read path دوباره محاسبه و با رکورد ذخیره‌شده تطبیق داده می‌شود.
- دفتر SQLite append-only است؛ UPDATE/DELETE عادی رد می‌شود و tampering در payload/digest شناسایی می‌شود.
- استفاده مجدد از holdout با محتوای متفاوت رد می‌شود؛ ثبت مجدد همان محتوا idempotent است.
- وضعیت رسید صریحاً `DESCRIPTIVE_OOS_RECEIPT_NOT_CERTIFIED` است؛ `calibration_status=NOT_CERTIFIED`، `independent_replication=REQUIRED`، `model_promotion=FORBIDDEN` و `signal_authorization=DISABLED` باقی می‌مانند.
- این دفتر اصالت vendor، مجوز dataset، استقلال نمونه، trusted timestamp یا صحت برچسب‌های اقتصادی را اثبات نمی‌کند و جایگزین بازبینی مستقل نیست.
- مستند: `independent_market_intelligence/docs/IMI_CALIBRATION_RECEIPT_REGISTRY_001_FA.md`.

### اعتبارسنجی نهایی کالیبراسیون

- اجرای نهایی **2590 / 50773276307** روی HEAD کد `a63ffca0664a9811c3bb8c7e3cbac0c676bfd817` موفق شد:
  - pytest: **886 passed, 1 warning**.
  - compileall و بررسی syntax داشبورد موفق.
  - اعتبارسنجی Compose، ساخت runtime image، ساخت source archive و بارگذاری هر دو artifact موفق.
- Artifact بسته منبع: `imi-research-source-a63ffca0664a9811c3bb8c7e3cbac0c676bfd817`، شناسه `17426007421`، انقضا ۴ ژانویه ۲۰۲۷.
- Artifact تست: `imi-test-diagnostics-a63ffca0664a9811c3bb8c7e3cbac0c676bfd817`، شناسه `17425219976`، انقضا ۲۸ دسامبر ۲۰۲۶.

**مرز تکمیل:** این تغییر فقط ثبت و بازپخش شواهد توصیفی OOS را بهبود می‌دهد. صدور گواهی کالیبراسیون، independent replication واقعی، اتصال به داده vendor مجاز، calibration drift monitoring عملیاتی و ارتقای مدل همچنان انجام نشده و ممنوع باقی است.

## 12. اسکن زمان‌بندی‌شده بازار برای چهار افق اصلی

ماژول `app/research/scheduled_market_scan.py` و اتصال آن به scheduler اضافه شد:

- SCALP ← M5
- SWING ← H1
- MULTI_DAY ← D1
- FUTURE_TURNING_POINT ← M15
- برای هر نماد/افق snapshot جدا از adapter HTTPS دریافت می‌شود، در SnapshotRegistry ذخیره می‌شود و checksum آن دوباره بررسی می‌شود.
- حداقل ۱۲۰ کندل لازم است؛ timestamp باید timezone-aware باشد و داده stale/future رد می‌شود. سقف تازگی: M5 یک ساعت، M15 دو ساعت، H1 دوازده ساعت، D1 چهار روز.
- شش scanner تشخیصی و Opportunity Discovery روی هر snapshot اجرا می‌شوند؛ فقط candidate مربوط به همان خانواده انتخاب می‌شود.
- خرابی یک نماد/افق بقیه اسکن‌ها را متوقف نمی‌کند. هیچ fallback مصنوعی یا stale-as-live وجود ندارد.
- job فقط با فعال‌سازی صریح، ۱ تا ۲۰ نماد یکتا، فاصله ۱۵ تا ۱۴۴۰ دقیقه، ProviderConfig کامل، exact HTTPS host allowlist و حضور provider_id در `IMI_APPROVED_DATA_SOURCES` ثبت می‌شود.
- اولین poll بلافاصله بعد از شروع scheduler اجرا و سپس در فاصله تنظیم‌شده تکرار می‌شود.
- وضعیت scan از وضعیت candidate capture جداست؛ نبود هزینه‌های کامل می‌تواند مانع ثبت candidate شود، حتی اگر دریافت snapshot و تحلیل موفق بوده باشد.
- گزارش‌های latest و archive در `data/audits/` ذخیره می‌شوند.
- readiness API اکنون وضعیت پیکربندی اسکن زمان‌بندی‌شده، نمادها، فاصله و تأیید provider را نشان می‌دهد.
- پیکربندی در `independent_market_intelligence/.env.example` مستند شده و پیش‌فرض خاموش است.

**محدودیت اجرا:** scheduler داخل فرایند است؛ وقتی میزبان خاموش یا sleep باشد polling انجام نمی‌شود. این قابلیت روی میزبان موقت بدون VPS قابل اجراست، اما ۲۴/۷ تضمین ندارد. هیچ news/macro feed یا external AI به‌صورت خودکار از کندل‌ها استنباط نمی‌شود.

مستند: `independent_market_intelligence/docs/IMI_SCHEDULED_MARKET_SCAN_001_FA.md`.

## 13. ممیزی تغییر توزیع و افت کالیبراسیون احتمال

ماژول `app/research/probability_drift.py` و endpoint احراز هویت‌شده زیر اضافه شدند:

`POST /api/research/outcomes/calibration/drift`

قرارداد ورودی:
- دو پنجره OOS مجزا و زمانی متوالی برای همان model_id/version؛
- حداقل ۲۰۰ مشاهده و ۲۰ خوشه تاریخ در هر پنجره؛
- عدم استفاده مجدد از candidate_id؛
- آخرین outcome پنجره baseline باید پیش از اولین prediction پنجره جاری مشاهده شده باشد؛
- preregistration_id اجباری است، اما API آن را به‌عنوان شناسه ارائه‌شده توسط caller گزارش می‌کند و اصالت بیرونی آن را ادعا نمی‌کند.

شاخص‌ها: PSI توزیع probability، تغییر Brier، تغییر نرخ برد خالص و تغییر ECE. عبور از thresholdها فقط `DRIFT_REVIEW_REQUIRED` می‌سازد؛ thresholdها heuristic غربالگری‌اند، نه آزمون آماری قطعی. هیچ recalibration، retraining، rollback، promotion، signal authorization یا معامله خودکار انجام نمی‌شود.

مستند: `independent_market_intelligence/docs/IMI_PROBABILITY_DRIFT_AUDIT_001_FA.md`.

## 14. تکمیل محافظت‌های منبع EA مخصوص Alpari MT4 Demo

منبع `mt4/Experts/IMI_Alpari_Demo_Only_EA.mq4` به‌صورت افزایشی ایمن‌تر شد:

- حالت پیش‌فرض disarmed است؛ ارسال فقط با فعال‌سازی صریح و احراز Demo/Alpari/سرور مجاز ممکن است.
- فقط نمادهای allowlist؛ بررسی حجم و lot-step، spread، margin، tick value/size، stop geometry و تازگی signal.
- زمان تولید و انقضا باید با ساعت سرور بروکر `TimeCurrent()` هماهنگ باشد؛ عمر signal حداکثر ۱۲۰ ثانیه.
- تمام شروط حساس بلافاصله پیش از تنها `OrderSend` دوباره بررسی می‌شوند.
- سقف ریسک تخمینی پیش‌فرض ۰٫۵٪ Equity؛ ذخیره commission، swap و gap به‌طور پیش‌فرض `-1` است و تا زمان پیکربندی صریح از حساب Demo ارسال را مسدود می‌کند.
- claim موقت Compare-and-Set بین chart instanceها و marker پایدار SignalId قبل از ارسال؛ پس از تثبیت marker، claim موقت آزاد می‌شود. هیچ retry خودکار بعد از نتیجه مبهم وجود ندارد.
- EA هیچ transport شبکه‌ای ندارد و هنوز به سازمان یا API متصل نشده است.

**محدودیت مهم:** تست‌های CI فقط static source checks هستند. MQL4 compile، MetaEditor، Strategy Tester، نصب روی MT4، احراز سرور واقعی Alpari و fill واقعی Demo انجام نشده‌اند. ذخیره gap تخمینی است و stop-loss در gap بازار تضمین سقف زیان نیست. تا زمان تأیید مشخصات قرارداد حساب، EA را عملیاتی یا آماده ارسال واقعی تلقی نکن.

مستند: `independent_market_intelligence/docs/IMI_MT4_DEMO_EA_SOURCE_001_FA.md`.

## 15. همسان‌سازی اسناد پنج‌خانواده‌ای

- docstring ماژول سازمانی اکنون صریحاً چهار خانواده افق‌محور به‌علاوه خانواده پنجم Independent AI را تعریف می‌کند.
- ممیزی کل سازمان و README نیز همین مرز را ثبت می‌کنند.
- INDEPENDENT_AI یک family مستقل candidate-only است، نه افق معاملاتی پنجم؛ دفتر و review آن از چهار مسیر اصلی جداست.

## 16. وضعیت واقعی پس از اتمام کارهای قابل انجام بدون VPS

**وضعیت: CI سبز روی آخرین HEAD کد**

کارهای مهندسی قابل انجام در این محیط تکمیل و آزمون شدند: شبیه‌ساز چرخه سفارش Demo، رجیستری رسید کالیبراسیون، ممیزی drift، اسکن زمان‌بندی‌شده قابل پیکربندی، readiness وضعیت اسکن، محافظت‌های منبع EA و اصلاح همسانی اسناد سازمان.

**اما سازمان هنوز LIVE یا ۲۴/۷ عملیاتی نیست.** وضعیت آن همچنان `SHADOW_RESEARCH_ONLY` و `trading=DISABLED` است.

## 17. موانع واقعی که بدون دسترسی‌ها/محیط بیرونی بسته نمی‌شوند

1. **داده بازار:** انتخاب vendor، قرارداد/مجوز واقعی، endpoint، token، dataset ID، host allowlist و تأیید provider ID؛ سپس بررسی پوشش نماد، کیفیت، freshness و نرخ درخواست.
2. **هزینه‌ها:** spread، commission، slippage و swap معتبر برای هر نماد/حساب/سشن؛ بدون آن ارزیابی اقتصادی و candidate capture مسدود می‌ماند.
3. **اخبار و اقتصاد کلان:** provider و مجوز جدا، API credentials، زمان انتشار/actual/consensus/previous و آزمون completeness. Adapter و validator آماده‌اند، اما feed واقعی متصل نیست.
4. **هوش مصنوعی خارجی:** provider/modelهای مستقل، API keys، role routes، allowlist و آزمون واقعی latency، هزینه، calibration، lineage و dissent. قرارداد و gateway موجودند؛ هیچ agent خارجی متصل و اثبات نشده است.
5. **اعتبار علمی:** dataset مجاز و untouched holdout، preregistration واقعی، independent reviewer، replication، power و پنج gate علمی/اقتصادی. رسید و drift monitor جایگزین این شواهد نیستند.
6. **Alpari MT4 Demo:** حساب Demo، نام دقیق server، account fingerprint، مشخصات symbol/tick/lot/stop level، commission/swap، نصب MT4 و MetaEditor/Strategy Tester برای compile و آزمون EA. هیچ credentialی در کد یا این گزارش ذخیره نشده است.
7. **زیرساخت:** میزبان همیشه‌روشن/VPS، network-level DNS/IP egress controls، secret management، backup/restore، monitoring و آزمون restart/recovery. هیچ VPS ایجاد یا خریداری نشده است.
8. **جداسازی مخزن:** کد هنوز در زیرپوشه و شاخه اختصاصی همین مخزن مشترک قرار دارد؛ repository مستقل ساخته نشده است. انتقال به مخزن جدا نیازمند نام مخزن و انتخاب visibility و مجوز صریح است.

## 18. مرزهای محافظت‌شده

- PR #15 همچنان Open / Draft / Unmerged است.
- هیچ merge، deployment، VPS provisioning، تغییر ELIA QUANT/ELIA98، اتصال broker، live routing یا معامله واقعی انجام نشده است.
- بعد از فراهم شدن موارد بخش 17، مرحله بعدی باید به‌ترتیب: vendor/feed smoke tests، compile و Strategy Tester، اتصال read-only به Demo، lifecycle tests روی Demo، سپس بررسی امنیت و آمادگی میزبان باشد؛ نه فعال‌سازی زودهنگام معامله.



## 19. چهار ارزیاب سازمان و دفتر اجرایی شبانه — تکمیل افزایشی

منشور رسمی چهار ارزیاب در `independent_market_intelligence/docs/IMI_FOUR_EVALUATORS_CHARTER_001_FA.md` ثبت شد:

1. `SIGNAL-HISTORY-EVALUATOR-001`: بررسی نتیجهٔ سیگنال‌ها در برابر لمس TP/SL، outcomeهای باز/منقضی و تحلیل توصیفی برحسب خانواده و زمینه بازار؛ متکی به daily audit و OutcomeLedger.
2. `INDEPENDENT-INVENTION-EVALUATOR-001`: ارزیابی مستقل ابزار/مدل/روش/فرضیه؛ رجیستری ارزیابی اختراع و زنجیرهٔ scientific/independent review موجود است. غربال مقدماتی invention readiness گواهی نهایی نیست.
3. `NIGHTLY-ORGANIZATION-EVALUATOR-001`: اجرای مراحل شبانه با جداسازی خطا، گزارش وضعیت، و ثبت append-only.
4. `WEEKLY-QUALITY-IMPROVEMENT-OFFICE-001`: بررسی کل سازمان در بازه هفت‌روزه؛ امتیاز فقط فرایند/ردیابی است، نه دقت پیش‌بینی یا سودآوری.

### تغییر کد در این نوبت
- فایل جدید `app/research/nightly_executive_registry.py`: دفتر SQLite append-only با digest، شناسهٔ مبتنی بر محتوا، replay idempotent و بررسی تمامیت.
- `app/core/scheduler.py`: هر گزارش شبانه اکنون علاوه بر فایل JSON در دفتر اجرایی شبانه ثبت می‌شود.
- `app/research/organizational_api.py`: مسیر `GET /api/research/organization/nightly-reports` اضافه شد و گزارش‌های شبانه در Chief Inbox نیز نمایش داده می‌شوند.
- فایل تست جدید `tests/test_nightly_executive_registry.py`: آزمون ثبت، replay، رد payload نامعتبر و جلوگیری از حذف.
- مسیر DB در scheduler با مسیر مشترک `data/nightly_executive_reports.sqlite3` همسان شد.

**وضعیت آزمون این تغییرات:** هنوز CI جدید روی commitهای این نوبت مشاهده نشده است؛ بنابراین این کد تا اجرای CI جدید «تأییدشده» تلقی نمی‌شود. CI سبز قبلی مربوط به HEAD قبلی است و به این تغییرات تعمیم داده نمی‌شود.


## 20. تکمیل پوشش تاریخچه و موتور لمس SL/TP

- `SignalStore.list_all()` افزوده شد؛ تاریخچه در batchهای محدود خوانده می‌شود و daily audit دیگر فقط به ۵۰۰ رکورد اخیر محدود نیست. رفتار API قدیمی `list(limit<=500)` حفظ شده است.
- `daily.py` از reader کامل استفاده می‌کند و آزمون ۵۱۰ سیگنال برای اثبات پوشش بیش از سقف قبلی اضافه شد.
- موتور خالص `app/research/signal_path_evaluator.py` افزوده شد تا محدوده ورود، لمس حد ضرر و هدف را از OHLC زمان‌دار تشخیص دهد؛ اگر ترتیب SL/TP در یک کندل مشخص نباشد، نتیجه AMBIGUOUS است و هیچ نتیجه‌ای حدس زده نمی‌شود. موتور fill price یا سود خالص تخمین نمی‌زند.
- آزمون‌های خرید/فروش، TP، SL، ورود انجام‌نشده، ابهام درون‌کندلی و ترتیب timestamp اضافه شدند.
- **محدودیت باقیمانده:** این موتور هنوز به snapshotهای واقعی بعد از سیگنال متصل نیست و status سیگنال را تغییر نمی‌دهد. اتصال خودکار فقط پس از feed مجاز، coverage/freshness validation و تأیید مسیر داده انجام می‌شود. در نتیجه ارزیابی موجود وضعیت‌های ثبت‌شده را کامل می‌خواند، اما outcome touch-based خودکار هنوز عملیاتی نیست.
- CI تازه برای تغییرات بخش‌های 19 و 20 هنوز در دسترس/مشاهده نشده است؛ نتیجهٔ CI قبلی به این کدها تعمیم داده نمی‌شود.


## 21. تکمیل گزارش نقاط قوت دفتر کیفیت هفتگی

- `weekly_quality_office.py` اکنون نقاط قوت فرایندی را جدا از corrective actions ثبت می‌کند؛ آستانهٔ ۹۰/۱۰۰ صرفاً برای کنترل‌های فرایندی است و به معنای edge معاملاتی نیست.
- برای هر نقطه قوت، reinforcement action جهت حفظ کنترل و ادامه جمع‌آوری شواهد تولید می‌شود. در نبود شواهد کافی، دفتر صریحاً هیچ نقطه قوتی اعلام نمی‌کند.
- `management_summary` شمار خانواده‌های دارای نقاط قوت فرایندی را نیز نشان می‌دهد.
- آزمون جدید برای جلوگیری از استنتاج نقطه قوت از نبود داده اضافه شد.
- هنوز اجرای CI جدید برای تمام تغییرات این نوبت مشاهده نشده است.


## 22. تکمیل پروتکل‌های سازمانی و کنترل کیفیت CI پیش از VPS

### اسناد حاکمیتی تکمیلی
سه مشخصات فنی جدید در پوشه `independent_market_intelligence/docs/` ثبت شده‌اند:
- `IMI_EVIDENCE_LEDGER_AND_AUDIT_CHAIN_001_FA.md`: معماری federated ledgers، event envelope، hash chain، replay و سیاست استقلال خانواده‌ها.
- `IMI_BLIND_OOS_AND_FIVE_GATE_EVALUATION_PROTOCOL_001_FA.md`: preregistration، blind holdout، walk-forward، paired baseline/treatment، هزینه خالص و پنج gate.
- `IMI_EXTERNAL_AI_PROVIDER_GOVERNANCE_001_FA.md`: adapterهای provider-neutral، secret handling، schema validation، هزینه، امنیت و سیاست خطا.

دفتر آمادگی سازمان نیز به این اسناد ارجاع می‌دهد. این اسناد مشخصات‌اند؛ پیاده‌سازی دفتر رویداد یکپارچه، اجرای OOS، اتصال provider و certification از آن‌ها نتیجه نمی‌شود.

### بهبود CI بدون استفاده از VPS
فایل `.github/workflows/imi-research-tests.yml` به‌روزرسانی شد:
- job مستقل `dependency-audit` برای `pip check` و `pip-audit` روی وابستگی‌های اعلام‌شده اضافه شد.
- ساخت و انتشار source package اکنون به موفقیت job تست و dependency audit هر دو وابسته است.
- پس از build تصویر Docker، smoke test داخل runner موقت GitHub Actions اضافه شد: اجرای production-mode با filesystem فقط‌خواندنی، tmpfs محدود، حذف تمام Linux capabilities، no-new-privileges، سقف PID و کاربر غیرریشه؛ سپس بررسی `/health` و endpoint احراز هویت‌شده readiness.
- این smoke test در runner موقت CI اجرا می‌شود و به VPS یا سرویس دائمی نیاز ندارد.

**وضعیت اعتبارسنجی workflow جدید:** GitHub commitهای ثبت‌شده با ابزار محتوا هنوز اجرای Actions قابل مشاهده‌ای برای این تغییر workflow ایجاد نکرده‌اند. بنابراین تا مشاهده run موفق، dependency audit و container smoke test را «تعریف‌شده، اما اجرا/تأییدنشده» می‌دانیم. اجرای سبز قبلی 917 تست روی کد commit `1c62213d60a5adb3bf53d9f30e387705f45271a2` است و به workflow جدید تعمیم داده نمی‌شود.

### آخرین نتیجه قابل اتکا قبل از تغییر workflow
- CI run `50776895644`، کد commit `1c62213d60a5adb3bf53d9f30e387705f45271a2`.
- job تست: `917 passed, 0 failed, 1 warning`.
- compileall و dashboard JavaScript syntax: موفق.
- Docker Compose validation و Docker runtime image build: موفق.
- source archive پاک: 295 فایل؛ هر دو artifact بارگذاری شدند.
- jobهای test و source-package هر دو `completed/success` بودند.

### مواردی که همچنان پیش از خرید VPS باید بسته شوند
1. اجرای واقعی workflow جدید شامل dependency audit و container smoke test و رفع تمام blockerهای احتمالی آن.
2. بازبینی مستقل امنیتی و dependency findings؛ pip-audit یک کنترل شناخته‌شده آسیب‌پذیری است، نه ممیزی جامع امنیت.
3. تصمیم مالک درباره مخزن مستقل: نام مخزن، private/public و سطح دسترسی؛ تا آن زمان جداسازی فیزیکی انجام نمی‌شود.
4. تأیید vendor/license و هزینه‌های واقعی داده بازار، خبر و macro؛ بدون آن اتصال واقعی و آزمون اقتصادی قابل انجام نیست.
5. تأیید provider/modelهای AI و سقف هزینه و credential امن؛ بدون آن اتصال خارجی انجام نمی‌شود.
6. اجرای کامپایل و Strategy Tester در MT4/MetaEditor Windows و مشخصات حساب Demo؛ این مرحله به محیط واقعی MT4 و حساب متعلق به کاربر نیاز دارد، نه صرفاً VPS.
7. reviewer علمی مستقل و dataset دست‌نخورده مجاز برای اجرای پنج gate و replication.
8. طراحی/تأیید DNS/IP egress firewall، secret manager، backup/restore و recovery test برای میزبان نهایی.

**قاعده مصرف منابع:** تست واحد، تست API، تحلیل تاریخی با داده مجاز، compileall، audit وابستگی، Docker build و smoke test در CI باید بیرون از VPS باقی بمانند. VPS فقط پس از تکمیل این موارد برای اجرای دائمی scheduler، polling زنده مجاز، نگهداری state پایدار و پایش ۲۴/۷ استفاده خواهد شد.

**محدودیت‌های حفظ‌شده:** هیچ VPS، خرید، merge، deployment، provider connection، broker connection، سفارش Demo/Live یا تغییر در ELIA QUANT / ELIA98 / YK65 انجام نشده است. PR #15 همچنان Draft و باز باقی می‌ماند.


## 23. نتیجه ممیزی وابستگی و وضعیت اصلاح امنیتی

GitHub Actions run **2689 / 50799570513** روی نسخه پیش از اصلاح وابستگی‌ها اجرا شد:
- job تست: `success` (917 تست، مطابق log کامل همان run).
- job dependency audit: `failure`.
- علت: `pip-audit` آسیب‌پذیری‌های شناخته‌شده در `pytest 8.4.2` و `cryptography 46.0.7` گزارش کرد؛ ۹ advisory record در دو package (شامل رکوردهای تکراری)، نه ۹ package مجزا.
- `pip check` در همان run موفق بود؛ سازگاری dependencyها به‌تنهایی به معنی امن بودن آن‌ها نیست.
- به‌روزرسانی قیدها انجام شد: pytest `>=9.0.3,<10` و cryptography `>=50.0.0,<51.0.0`؛ cryptography در manifest runtime نیز به همین بازه ارتقا یافت.
- ممیزی اکنون هر دو manifest توسعه و runtime را هدف می‌گیرد و ساخت source package به موفقیت audit وابسته است.

**وضعیت فعلی این اصلاح:** قیدهای امن‌تر در شاخه ثبت شده‌اند، اما اجرای مجدد `pip-audit` و کل تست‌ها روی نسخه جدید هنوز مشاهده نشده است. بنابراین این gap بسته اعلام نمی‌شود. هیچ advisory با ignore یا allow-failure نادیده گرفته نشده است. اجرای CI سبز 917 تست روی نسخه قدیمی، مدرک سازگاری pytest 9 یا رفع آسیب‌پذیری نیست.

**دروازه قبل از VPS:** تا زمانی که اجرای CI روی قیدهای جدید، job dependency-audit و hardened container smoke test همگی موفق نشوند، بسته‌بندی نهایی و آمادگی پیش از VPS تأیید نهایی نمی‌گیرند.


## 24. فعال‌سازی اجرای دستی CI برای دروازه نهایی پیش از VPS

به workflow پژوهشی trigger نوع `workflow_dispatch` افزوده شد تا پس از هر اصلاح امنیتی، آزمون کامل بدون نیاز به commit ساختگی یا VPS از GitHub Actions قابل اجرا باشد. این قابلیت فقط runner موقت GitHub را مصرف می‌کند. در این محیط ابزار مجاز برای dispatch مستقیم workflow در دسترس نبود؛ بنابراین اجرای مجدد روی نسخه اصلاح‌شده همچنان تأییدنشده است و نباید سبز فرض شود.
