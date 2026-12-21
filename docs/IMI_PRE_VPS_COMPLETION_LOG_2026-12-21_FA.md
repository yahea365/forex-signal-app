# گزارش تکمیل کارهای قابل انجام پیش از VPS — ۲۱ دسامبر ۲۰۲۶

**پروژه:** Independent Market Intelligence — Autonomous Quantitative Research Lab  
**مخزن:** `yahea365/forex-signal-app`  
**شاخه:** `independent-market-intelligence/bootstrap`  
**PR:** #15 — Open / Draft / Unmerged  
**HEAD تأییدشده:** `a63ffca0664a9811c3bb8c7e3cbac0c676bfd817`  
**وضعیت CI:** `GREEN_ON_EXACT_HEAD`  
**دامنه:** تکمیل و ممیزی مهندسی قابل انجام بدون خرید یا راه‌اندازی VPS

## 1. نتیجه نهایی CI

GitHub Actions run **2590 / 50773276307** دقیقاً روی HEAD بالا با وضعیت `completed / success` پایان یافت.

- pytest: **886 passed, 0 failed, 1 warning**.
- Python `compileall`: موفق.
- بررسی syntax جاوااسکریپت داشبورد: موفق.
- اعتبارسنجی Docker Compose: موفق.
- ساخت واقعی runtime image: موفق.
- ساخت source archive پاک و امن: موفق.
- هر دو artifact تشخیصی و بسته منبع بارگذاری شدند.

[مشاهده اجرای CI شماره 2580](https://github.com/yahea365/forex-signal-app/actions/runs/50773276307)

Artifactها:
- `imi-test-diagnostics-93b43301637d2e5cd936b67b4cb1c51660ebf509` — تا ۲۸ دسامبر ۲۰۲۶.
- `imi-research-source-93b43301637d2e5cd936b67b4cb1c51660ebf509` — تا ۴ ژانویه ۲۰۲۷.

سه اجرای ناموفق میانی 2577 تا 2579 ناشی از ناسازگاری assertionهای تست با تفکیک خانواده پنجم از چهار تیم افق معاملاتی بود؛ علت از روی لاگ تأیید و در commit نهایی 93b433 اصلاح شد. اجرای کامل 2580 روی همان HEAD نهایی سبز است.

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