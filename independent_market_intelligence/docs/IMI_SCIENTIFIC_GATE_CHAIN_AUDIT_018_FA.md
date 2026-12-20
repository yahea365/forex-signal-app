# ممیزی اتصال دروازه‌های علمی به دفتر ارزیابی اختراع — IMI-018

**تاریخ ممیزی:** ۲۰۲۶-۱۲-۲۰  
**شاخه:** `independent-market-intelligence/bootstrap`  
**دامنه:** فقط ممیزی خواندنی کد موجود؛ بدون تغییر در موتورهای پژوهشی، API، داده یا سرویس عملیاتی.

## خلاصه اجرایی

دفترهای ثبت اختراع و ارزیابی اختراع در ممیزی IMI-017 سخت‌سازی شدند؛ اما این به معنی اتصال معتبر ارزیابی اختراع به پنج دروازه علمی نیست. بررسی کد نشان داد چند رجیستری شواهد مستقل وجود دارند، ولی در حال حاضر زنجیره‌ای که شناسه‌ها و digestهای آن‌ها را به‌صورت اجباری به هم متصل کند، کامل نیست. بنابراین **ساختن یک orchestrator که صرفاً به وضعیت‌ها یا booleanهای ارسالی فراخواننده اعتماد کند، ناایمن و از نظر علمی نامعتبر خواهد بود**.

این ممیزی یک گام پیش‌نیاز است: قرارداد اتصال و شکاف‌های دقیق ثبت می‌شوند تا پیاده‌سازی بعدی بر اساس شواهد واقعی و نه برچسب‌های قابل جعل انجام شود.

## یافته‌های کد

### ۱. ScientificAssessmentRegistry — ارزیابی نهایی هنوز self-attested است

فایل: `app/research/scientific_assessment_registry.py`

- متد `append()` یک دیکشنری با `artifact_sha256` می‌پذیرد و فیلدهای `preregistration_sha256` و `status` را مستقیماً از ورودی می‌خواند.
- هیچ بازیابی یا تطبیق اجباری با `ScientificPreregistrationRegistry`، `MathematicalVerificationRegistry`، `MultiplicityFamilyRegistry` یا `MultiplicityAssessmentRegistry` انجام نمی‌شود.
- وجود پنج نتیجهٔ `True` در assessment به‌تنهایی مدرک محسوب نمی‌شود؛ این رجیستری در حال حاضر مرجع اثبات مستقل gateها نیست.
- read path تمامیت digest رکورد را کنترل می‌کند، اما صحت معنایی و رابطهٔ بین رجیستری‌ها را اثبات نمی‌کند.

**نتیجه:** append این رجیستری نباید به‌تنهایی وضعیت PASS یا اجازه ارتقا ایجاد کند.

### ۲. ScientificPreregistrationRegistry — digest بررسی می‌شود، اما زنجیره قفل نشده است

فایل: `app/research/scientific_preregistration_registry.py`

- مشخصات preregistration شامل تعریف منجمد روش، فرضیه، هزینه‌ها، طرح داده، تقسیم زمانی و ارجاع خانواده آزمون‌های متعدد است.
- `get()` digest محتوای ذخیره‌شده را بررسی می‌کند.
- در schema فعلی، triggerهای SQLite برای منع UPDATE/DELETE دیده نشدند؛ بنابراین ادعای append-only باید با triggerهای واقعی تکمیل شود.
- preregistration به‌صورت خودکار ثابت نمی‌کند که خانواده آزمون‌های متعدد واقعاً ثبت شده یا snapshot پیش از مشاهده نتایج منجمد شده است.

**نتیجه:** پیش از اتصال نهایی، قفل append-only و تطبیق ارجاعات خانواده آزمون باید اضافه شود.

### ۳. MathematicalVerificationRegistry — receipt معتبر از نظر قالب، نه الزاماً اثبات ریاضی

فایل: `app/research/mathematical_verification_registry.py`

- receipt به artifact SHA-256 متصل و با digest محتوا نگهداری می‌شود.
- `verifier_id` و `verifier_version` الزامی‌اند، اما قرارداد فعلی حداقل schema برای نتیجه، روش بررسی، ورودی‌ها، خروجی‌ها، محدودیت‌ها و نتیجه PASS/FAIL را تحمیل نمی‌کند.
- ثبت یک receipt با شناسه verifier به‌تنهایی ثابت نمی‌کند verifier مستقل، معتبر یا واقعاً اجرا شده است.

**نتیجه:** قبل از استفاده به‌عنوان gate ریاضی، schema نسخه‌دار receipt و قرارداد verifier لازم است؛ digest فقط تمامیت محتوا را می‌سنجد.

### ۴. Multiplicity registries — دو دفتر وجود دارند، ولی ارجاع متقابل اجباری نیست

فایل‌ها:
- `app/research/multiplicity_registry.py`
- `app/research/multiplicity_assessment_registry.py`

مشاهدات:
- خانواده آزمون می‌تواند با correction method، alpha، فهرست فرضیه‌ها و selection protocol ثبت شود.
- assessment، شناسه خانواده و digest خانواده را به‌صورت رشته ذخیره می‌کند.
- `MultiplicityAssessmentRegistry.append()` در زمان ثبت، خانواده را از `MultiplicityFamilyRegistry` بازیابی و digest آن را با رکورد واقعی تطبیق نمی‌دهد.
- `get()` تمامیت digest ورودی‌ها و نتیجه را بررسی می‌کند، اما وجود خانواده و تطبیق digest آن با رجیستری خانواده را اثبات نمی‌کند.
- فهرست assessmentها نیز در خروجی فعلی جزئیات candidates را در همه مسیرها به یک شکل برنمی‌گرداند.

**نتیجه:** assessment می‌تواند به family_id غیرموجود یا digest غیرمرتبط اشاره کند؛ این باید fail-closed شود.

### ۵. Temporal/OOS evidence — اجزای اعتبارسنجی موجودند، اما یک chain-of-custody کامل نیست

فایل‌های مرتبط:
- `app/research/temporal_contract.py`
- `app/research/sandbox.py`
- `app/data/snapshot_registry.py` (مرجع snapshot)

- قرارداد زمانی می‌تواند زمان دسترسی ویژگی را با زمان تصمیم مقایسه کند.
- sandbox فقط DSL محدود و allow-list شده را اجرا می‌کند و خروجی را research-only نگه می‌دارد.
- checksum snapshot، تطبیق بایت‌به‌بایت با منبع بیرونی یا license را اثبات نمی‌کند.
- در حال حاضر، رابط نهایی اجباری که preregistration، snapshot، sandbox run، OOS report و multiplicity assessment را با شناسه‌ها و digestهای متقابل به یک پرونده ارزیابی واحد متصل کند، احراز نشد.

**نتیجه:** بدون join اجباری شناسه‌ها، امکان اتصال شواهد متعلق به روش‌ها یا اجراهای متفاوت وجود دارد.

## قرارداد الزامی پیش از ساخت ارزیاب نهایی

ارزیابی نهایی باید یک ورودی مبتنی بر reference داشته باشد، نه دیکشنری آزاد حاوی booleanها. حداقل زنجیره:

1. **Invention:** `invention_id` باید در InventionRegistry بازیابی شود و digest مشخصات دوباره بررسی شود.
2. **Method artifact:** `method_id`، نسخه DSL، متن تعریف منجمد و `method_sha256` باید با invention و preregistration تطبیق داده شوند.
3. **Preregistration:** شناسه و digest preregistration باید از رجیستری بازیابی شوند؛ زمان ثبت باید قبل از زمان snapshot و هرگونه اجرای ارزیابی باشد.
4. **Snapshot:** `snapshot_id` باید از SnapshotRegistry بازیابی شود؛ checksum، symbol، timeframe، provider، dataset version، source timestamp و license reference باید بررسی شوند.
5. **Sandbox:** اجرای sandbox باید به همان invention، snapshot، checksum و program digest متصل باشد؛ اجرای صرفاً موفق، gate آماری یا اقتصادی را پاس نمی‌کند.
6. **Mathematical receipt:** receipt باید به همان method artifact متصل باشد و قرارداد verifier نسخه‌دار، نتیجه و حدود بررسی را داشته باشد.
7. **OOS report:** گزارش باید از همان snapshot و همان preregistration تولید شده باشد؛ fold boundaries، purge gap، holdout و عدم leakage باید قابل بازبینی باشند.
8. **Multiplicity family:** family_id و family digest باید در رجیستری خانواده موجود و با hypothesis IDs و correction method preregistered منطبق باشند.
9. **Multiplicity assessment:** assessment باید به همان family_id و digest، همان candidate set و همان OOS result متصل باشد؛ assessment بدون family موجود رد شود.
10. **Independent review:** reviewer identity، صلاحیت/نقش، استقلال از تولیدکننده روش، timestamp و امضای نظر باید جداگانه ثبت شوند. یک فیلد `reviewed=true` کافی نیست.

## تعریف پنج gate بر اساس شواهد

| Gate | مدرک لازم برای ارزیابی | شرط fail-closed |
|---|---|---|
| ریاضی | receipt ساختاریافته verifier + method digest یکسان | نبود receipt معتبر یا عدم تطبیق artifact |
| آماری | OOS observations، dependence-aware inference، uncertainty و multiplicity-adjusted result | استفاده از نتایج in-sample، نمونه ناکافی یا correction نامعتبر |
| داده/اطلاعات | snapshot منجمد، provenance، dataset identity، مجوز قابل بررسی و sufficiency | منبع/مجوز نامشخص، synthetic/test data یا snapshot نامعتبر |
| زمانی | preregistration پیشینی، as-of feature manifest، purge/embargo و holdout بدون leakage | هرگونه look-ahead، overlap یا preregistration پس از نتیجه |
| اقتصادی | spread، commission، slippage و swap واقعی/مستند، net OOS performance و baseline مقایسه‌پذیر | هزینه ناقص، تخمین بی‌منبع یا عملکرد خالص منفی/غیرقابل‌تأیید |

هیچ gate نباید از boolean خام caller ساخته شود. وضعیت نهایی باید از بازیابی و اعتبارسنجی رکوردهای مرجع مشتق شود. هر reference مفقود، digest ناسازگار، وضعیت legacy یا provenance تأییدنشده باید نتیجه را به `BLOCKED/INSUFFICIENT_EVIDENCE` ببرد، نه PASS.

## برنامه اصلاح مرحله‌ای

### مرحله A — تکمیل integrity رجیستری‌ها
- افزودن triggerهای append-only به preregistration registry.
- افزودن read-path integrity verification به هر رجیستری که فقط در append hash می‌سازد.
- اعتبارسنجی شناسه‌ها و digestها با regex سخت‌گیرانه lowercase SHA-256.
- افزودن `BEGIN IMMEDIATE` یا transaction مناسب برای ثبت همزمان و جلوگیری از replay/race.
- حفظ رکوردهای قدیمی بدون جعل evidence؛ legacy باید صریحاً unverifiable باقی بماند.

### مرحله B — قراردادهای داده و verifier
- تعریف schema نسخه‌دار برای mathematical receipt.
- تعریف snapshot reference شامل snapshot_id + checksum + provider/dataset/license.
- تعریف OOS report reference شامل run_id، program digest، snapshot checksum و preregistration digest.
- جداسازی «تمامیت digest» از «اصالت منبع»، «اعتبار verifier» و «مجوز استفاده».

### مرحله C — ارزیاب زنجیره‌ای
- ایجاد یک orchestrator صرفاً پژوهشی که referenceها را بازیابی کند.
- ممنوعیت ورودی آزاد برای پنج gate.
- تطبیق تمام کلیدهای مشترک بین اختراع، روش، preregistration، snapshot، sandbox، OOS و multiplicity.
- تولید گزارش قابل بازپخش با فهرست شواهد و دلایل رد هر gate.
- هیچ endpoint یا مسیر صدور سیگنال/سفارش به این orchestrator متصل نشود.

### مرحله D — تست‌های منفی و CI
- reference مفقود، ID جعلی، digest ناسازگار، family غیرموجود، artifact اشتباه، snapshot دستکاری‌شده، OOS متعلق به اجرای دیگر، preregistration دیرهنگام، هزینه ناقص و reviewer غیرمستقل باید رد شوند.
- تست replay، tampering، legacy، concurrency و schema migration.
- پس از هر تغییر کد، CI کامل اجرا و نتیجه ثبت شود.

## وضعیت تصمیم

- **اتصال پنج gate به رجیستری‌ها:** هنوز انجام نشده؛ تا تکمیل مراحل A و B نباید ادعای اتصال معتبر شود.
- **تأیید علمی یا عملکردی روش‌ها:** انجام نشده.
- **ارتقا به معماری عملیاتی ۸ موتور:** ممنوع و خارج از دامنه این ممیزی.
- **سیگنال، سفارش، بروکر، معامله و deployment:** غیرفعال.
- **ELIA QUANT، ELIA98 و YK65:** بدون تغییر.
- **PR #15:** باز و Draft؛ هیچ merge یا deploy مجاز/انجام‌شده نیست.

**جمع‌بندی:** گام بعدی درست، ساخت مستقیم orchestrator نیست. ابتدا باید قراردادهای receipt، provenance و immutable registryها سخت‌سازی شوند؛ سپس اتصال مبتنی بر reference و تست‌های منفی پیاده‌سازی شود. این ترتیب مانع آن می‌شود که برچسب PASS یا boolean ارسالی، جای شواهد علمی واقعی را بگیرد.


## تکمله پس از ردیابی مسیرهای API و evaluator

در بررسی تکمیلی، مسیرهای API موجود نیز دنبال شدند تا یافته‌های این سند بیش از حد کلی بیان نشوند:

- `POST /api/research/scientific-assessments/registered` واقعاً preregistration را از رجیستری بازیابی می‌کند، خانوادهٔ multiplicity را با شناسه و digest تطبیق می‌دهد، هویت روش/هزینه‌ها/provider/license/dataset/temporal protocol را با preregistration مقایسه می‌کند و سپس evaluator شواهد را اجرا می‌کند.
- در صورت ارسال `multiplicity_assessment_id`، assessment از دفتر immutable بازیابی و با family id، digest، کامل بودن خانواده، correction method، alpha و hypothesis IDs تطبیق داده می‌شود. در evaluator نیز نبود multiplicity assessment باعث شکست gate آماری می‌شود؛ بنابراین ارزیابی registered بدون آن نمی‌تواند statistical PASS بگیرد.
- مسیر `POST /api/research/multiplicity-families/assess` خانوادهٔ ثبت‌شده را بازیابی می‌کند، هر candidate را به scientific assessment ذخیره‌شده وصل می‌کند، p-value را از assessment سرور استخراج می‌کند و p-value ارسالی caller را رد می‌کند.
- مسیر complete-family برای parameter grid نیز در کد وجود دارد و candidate evidenceهای ثبت‌شده را به assessmentهای علمی وصل می‌کند.
- verifier ریاضی سمت سرور در حال حاضر یک قرارداد محدود و allow-list شده برای هویت تلسکوپی log-return دارد؛ این verifier عمومی برای اثبات هر روش جدید نیست. روش‌های دیگر همچنان باید BLOCKED بمانند تا قرارداد مستقل آن‌ها اضافه و ممیزی شود.

**اصلاح دامنهٔ یافته‌های بخش‌های ۱، ۴ و ۵:** شکاف اصلی، نبود مطلق orchestrator یا multiplicity flow نیست؛ این اجزا در مسیرهای API تخصصی تا حدی پیاده‌سازی شده‌اند. شکاف باقی‌مانده، تفاوت بین مسیر امن API و رجیستری‌های عمومی سطح پایین است، به‌علاوه کامل نبودن chain-of-custody مبتنی بر reference. `ScientificAssessmentRegistry.append()` همچنان به‌تنهایی یک persistence API عمومی است و اعتبار معنایی رکورد را اثبات نمی‌کند؛ اعتبار آن باید از مسیرهای کنترل‌شدهٔ API/evaluator حاصل شود. `MultiplicityAssessmentRegistry.append()` نیز به‌تنهایی وجود family را اثبات نمی‌کند، هرچند مسیر API مربوطه family را پیش از ثبت assessment بازیابی و اعتبارسنجی می‌کند.

**مهم‌ترین شکاف باقیمانده در زنجیره:** مسیر registered هنوز artifact پژوهشی را به شکل payload ورودی دریافت می‌کند و خروجی صریح آن `artifact_authenticity=NOT_INDEPENDENTLY_VERIFIED` است. digest snapshot payload، اصالت vendor، مجوز قانونی، یا بازیابی مستقیم snapshot منجمد از SnapshotRegistry را به‌تنهایی اثبات نمی‌کند. بنابراین مرحلهٔ بعد باید ورودی artifact را با referenceهای server-resolved به snapshot و اجرای sandbox/OOS متصل کند؛ تا آن زمان assessment فقط research screen است و هیچ روش به مرحلهٔ تأیید علمی مستقل یا عملیاتی ارتقا نمی‌یابد.



## گزارش اجرای مرحلهٔ اتصال OOS به شواهد ثبت‌شده — ۲۰۲۶-۱۲-۲۰

### تغییرات پیاده‌سازی‌شده

1. **Artifact builder مرجع‌محور** در `app/research/candidate_evidence_artifact.py` اضافه شد. این سازنده artifact ارزیابی علمی را از payload آزاد API نمی‌گیرد؛ آن را از رکوردهای بازیابی‌شدهٔ Candidate Evidence، Parameter Grid، Scientific Preregistration و Snapshot می‌سازد.
2. پیش از ساخت artifact، موارد زیر fail-closed بررسی می‌شوند:
   - digest واقعی Candidate Evidence با رکورد immutable؛
   - تطبیق grid ID/digest و حضور دقیق hypothesis و پارامترها در candidate grid منجمد؛
   - تطبیق preregistration ID/digest و هویت method؛
   - تطبیق snapshot ID/checksum بین candidate evidence، grid و Snapshot Registry؛
   - محاسبهٔ مجدد checksum محتوای snapshot ذخیره‌شده؛
   - تطبیق provider، license reference و dataset version با preregistration؛
   - تطبیق چهار جزء هزینه، holding period و purge gap منجمد؛
   - تطبیق تک‌تک OOS timestampها و bar indexها با کندل همان snapshot و قرارگیری observationها در fold مربوط.
3. مسیر موجود ارزیابی candidate در `main.py` اکنون از همین artifact builder استفاده می‌کند. مسیر جدید `POST /api/research/scientific-assessments/registered-candidate-evidence` امکان resolve کردن یک evidence ID را فراهم می‌کند و سپس به مسیر canonical ارزیابی candidate واگذار می‌شود؛ مسیر جدید موتور ارزیابی موازی یا مسیر ارتقای مستقل ایجاد نمی‌کند.
4. شناسه و digest مربوط به Candidate Evidence، Parameter Grid و Snapshot در خود رکورد Scientific Assessment ذخیره می‌شوند؛ بنابراین زنجیره فقط در پاسخ HTTP باقی نمی‌ماند.
5. `ParameterCandidateEvidenceRegistry.get(evidence_id)` اضافه شد تا بازیابی مستقیم با شناسه و بررسی مجدد digest ممکن باشد.
6. `ScientificPreregistrationRegistry` اکنون triggerهای SQLite برای منع UPDATE/DELETE و `BEGIN IMMEDIATE` هنگام append دارد.
7. `SnapshotRegistry` نیز triggerهای append-only و transaction قفل‌شده هنگام ثبت دارد؛ بررسی checksum در read path همچنان tampering خارج از trigger را شناسایی می‌کند.

### تست و CI

- تست‌های منفی برای digest نادرست، candidate خارج از grid، mismatch در snapshot/provider/license/dataset/cost/purge و timestamp ناسازگار اضافه شدند.
- تست‌های append-only و tampering برای preregistration و market snapshot اضافه شدند.
- تست API، ارزیابی از evidence ID را روی زنجیرهٔ ثبت‌شده اجرا می‌کند و شناسه‌ها و digestهای resolved را بررسی می‌کند.
- CI نهایی روی commit `1c3ad6012ce56bd92fa5d589657bec0cababa706`:
  - **681 passed**
  - **0 failed**
  - 1 warning ابزار/runner
  - `compileall` موفق
  - بررسی syntax جاوااسکریپت داشبورد موفق
  - `source-package` موفق
  - Workflow run: `50653306253`، نتیجهٔ نهایی SUCCESS.

### مرز اعتبار نتیجه

این مرحله فقط زنجیرهٔ **Parameter Grid → Candidate OOS Evidence → Snapshot → Scientific Assessment** را محکم و قابل resolve کرده است. آن را نباید با تکمیل کل chain-of-custody اشتباه گرفت:

- اتصال اجباری InventionRegistry به Scientific Preregistration هنوز کامل نیست.
- اجرای sandbox و OOS report هنوز به‌عنوان یک run مستقل با run ID و artifact digest جداگانه در یک ledger واحد ثبت نشده‌اند؛ این مرحله از OOS evidence موجودِ تولیدشده توسط evaluator استفاده می‌کند.
- checksum منبع اصالت vendor یا مجوز حقوقی را ثابت نمی‌کند؛ license reference هنوز نیازمند attestation مستقل و قابل بررسی است.
- verifier ریاضی همچنان فقط theoremهای allow-list شده را بررسی می‌کند؛ methodهای پشتیبانی‌نشده باید BLOCKED بمانند.
- independent reviewer، صلاحیت و استقلال او و امضای نظر هنوز به chain متصل نشده‌اند.
- این نتیجه تأیید علمی/اقتصادی روش یا اجازهٔ ورود به معماری عملیاتی نیست؛ `promotion=FORBIDDEN` و `signal_emission=DISABLED` حفظ شده‌اند.

### گام بعدی دقیق

1. افزودن binding نسخه‌دار `invention_id` به preregistration و resolve کردن آن از InventionRegistry؛ رکوردهای قدیمی بدون این پیوند باید legacy/unlinked بمانند.
2. ثبت immutable sandbox run/OOS report با program digest، snapshot checksum، preregistration digest، run ID، fold boundaries و گزارش کامل قابل replay.
3. تعریف artifact provenance و license attestation جدا از checksum؛ تا وقتی منبع مستقل تأیید نشده، وضعیت اصالت باید `UNVERIFIED` باقی بماند.
4. تکمیل schema نسخه‌دار mathematical receipt و verifier contract.
5. افزودن independent review ledger و تطبیق همهٔ referenceها در final chain evaluator.

**تصمیم:** مرحلهٔ اتصال OOS به snapshot و preregistration به‌صورت مرجع‌محور پیاده‌سازی و با CI سبز تأیید شد؛ مراحل باقی‌مانده همچنان BLOCKED/NOT IMPLEMENTED هستند. هیچ merge، deployment یا تغییر در ELIA QUANT، ELIA98 یا YK65 انجام نشده است.


## گزارش تکمیل پیوند اختراع و اجرای sandbox — ۲۰۲۶-۱۲-۲۰

### پیوند اختراع به preregistration

- `InventionRegistry.get(invention_id)` اضافه شد؛ بازیابی با SHA-256 و اعتبارسنجی مجدد محتوای اختراع انجام می‌شود.
- Scientific Preregistration اکنون می‌تواند `invention_id` را در payload منجمد خود نگه دارد. API ثبت، اختراع را از رجیستری واقعی resolve می‌کند و تطابق family را بررسی می‌کند.
- preregistrationهای قدیمی بدون `invention_id` حفظ می‌شوند و در ارزیابی با وضعیت صریح `UNLINKED_LEGACY` مشخص می‌شوند؛ هیچ invention ID برای سوابق قدیمی جعل نشده است.

### پیوند sandbox run

- `InventionEvaluationRegistry.get(assessment_id)` اضافه شد تا sandbox assessment و evidence payload کامل آن با کنترل digest بازیابی شود.
- Scientific Preregistration می‌تواند دو فیلد `invention_assessment_id` و `invention_evidence_sha256` را با هم ثبت کند؛ ثبت یکی بدون دیگری رد می‌شود و این پیوند بدون `invention_id` مجاز نیست.
- API preregistration، assessment را از دفتر واقعی بازیابی می‌کند و تطبیق invention ID، evidence digest و `evidence_integrity_status=VERIFIED` را الزام می‌کند.
- هنگام ارزیابی Candidate OOS، زنجیرهٔ sandbox دوباره resolve می‌شود و تطبیق invention ID، evidence SHA-256، snapshot ID، snapshot checksum و program digest اجباری است.
- artifact ارزیابی علمی اکنون invention ID و sandbox assessment/evidence reference را در digest خود وارد می‌کند. Assessment نیز شناسه و digestهای مرتبط را در ledger ذخیره می‌کند.
- اگر preregistration فقط به یک invention اشاره کند ولی sandbox run نداشته باشد، وضعیت `REGISTERED_REFERENCE_PENDING_CHAIN_REVIEW` است؛ فقط با sandbox assessment معتبر، وضعیت `SANDBOX_RUN_LINKED_PENDING_REVIEW` ثبت می‌شود.

### اصلاح یک خطای واقعی در sandbox ledger

مسیر اجرای sandbox قبلاً assessment ID را با UUID سی‌ودودرقمی می‌ساخت، درحالی‌که `InventionEvaluationRegistry` شناسهٔ SHA-256 شصت‌وچهاررقمی و content-addressed الزام می‌کرد. این ناسازگاری اصلاح شد: assessment ID اکنون از canonical JSON محتوای ارزیابی مشتق می‌شود؛ اجرای تکراری یکسان قابل replay است و محتوای متفاوت با همان شناسه پذیرفته نمی‌شود. تست API از ledger واقعی SQLite استفاده می‌کند، نه fake ledger.

### تست و CI این مرحله

- **686 passed**
- **0 failed**
- 1 warning مربوط به runner/toolchain
- `compileall` موفق
- dashboard JavaScript syntax check موفق
- `source-package` موفق
- Workflow run: `50653943952` — SUCCESS
- Commit کد مورد آزمون: `5e96622140298c43154974e1116e35a77b5d2e92`

### محدودیت‌های باقی‌مانده

- پیوند invention و sandbox run اکنون در مسیر Candidate OOS قابل resolve است، اما خود رابطهٔ معنایی بین free-form invention expression و method definition هنوز باید با یک binding contract نسخه‌دار و قابل بررسی تعریف شود؛ صرف اشتراک family یا داشتن دو digest، هم‌ارزی الگوریتمی را اثبات نمی‌کند.
- provenance بیرونی، license attestation مستقل، اصالت vendor و منبع داده هنوز اثبات نشده‌اند.
- mathematical receipt schema و verifierهای مستقل برای theoremهای خارج از allow-list هنوز تکمیل نشده‌اند.
- independent reviewer، صلاحیت، استقلال و امضای نظر هنوز به final chain وصل نشده‌اند.

**تصمیم:** پیوندهای مرجع‌محور اختراع و sandbox run به preregistration و OOS اضافه و با CI سبز تأیید شدند. این هنوز یک زنجیرهٔ پژوهشی در حال تکمیل است؛ هیچ روش به‌عنوان اثبات‌شده یا آمادهٔ عملیات اعلام نمی‌شود.


## تکمیل بازیابی ارزیابی sandbox و قرارداد پیوند روش — ۲۰۲۶-۱۲-۲۰

### مسیر بازیابی تک‌ارزیابی

- endpoint جدید `GET /api/research/inventions/{invention_id}/evaluations/{assessment_id}` اضافه شد.
- این endpoint فقط رکوردی را برمی‌گرداند که شناسه اختراع آن دقیقاً با مسیر برابر باشد؛ شناسه ارزیابی متعلق به اختراع دیگر به‌صورت 404 پاسخ داده می‌شود.
- بازیابی از `InventionEvaluationRegistry.get` انجام می‌شود؛ assessment content-addressed و evidence digest دوباره بررسی می‌شوند. رکورد موجود ولی خراب، به‌عنوان خطای integrity گزارش می‌شود و به‌صورت ارزیابی معتبر نمایش داده نمی‌شود.
- پاسخ شامل assessment، evidence payload، evidence SHA-256 و وضعیت `VERIFIED` یا `LEGACY_NOT_RETAINED` است. این endpoint هیچ معامله یا raw trade record را از ledger بازیابی نمی‌کند.

### قرارداد نسخه‌دار invention-to-method

- قرارداد `imi-invention-method-binding-v1` در Scientific Preregistration تعریف و اعتبارسنجی شد.
- پیوند باید دقیقاً به invention ID، method ID و method SHA-256 منجمد اشاره کند.
- رابطه فقط یکی از `DIRECT_IMPLEMENTATION`، `FORMALIZATION` یا `RESEARCH_VARIANT` است.
- mapping statement محدود و digest-bound است و limitations غیرخالی باید صریح باشند.
- هر preregistration متصل به sandbox assessment بدون این declaration رد می‌شود.
- این binding فقط یک declaration نسخه‌دار و قابل ممیزی است؛ به‌خودی‌خود هم‌ارزی الگوریتمی یا تأیید مستقل را اثبات نمی‌کند. وضعیت آن تا بررسی مستقل، `DECLARED_PENDING_INDEPENDENT_REVIEW` باقی می‌ماند.

### آزمون‌های تکمیلی این بخش

- تست sandbox API با SQLite واقعی و ledger واقعی ارزیابی اجرا می‌شود.
- مسیر GET، بازیابی assessment و evidence، digest verification، مالکیت invention و 404 برای شناسه ناموجود/مالکیت نادرست را بررسی می‌کند.
- تست مستقیم `InventionEvaluationRegistry.get`، بازیابی موفق، نبود رکورد، شناسه نامعتبر و کشف tampering در evidence را بررسی می‌کند.
- تست preregistration، binding نسخه‌دار، تطبیق هویت method/invention و mapping digest را پوشش می‌دهد.

### وضعیت CI

- CI برای commitهای پیاده‌سازی مسیر GET و تست tampering در زمان ثبت این یادداشت در حال اجراست؛ نتیجهٔ نهایی تا سبز شدن run مربوط به HEAD اعلام نمی‌شود.
- نتیجهٔ سبز قبلی برای مراحل پایهٔ اتصال invention/sandbox به preregistration در runهای 2119 تا 2123 ثبت شده است؛ این نتایج جایگزین اجرای CI روی HEAD جدید نیستند.

**مرز تصمیم:** endpoint فقط برای مشاهده و ممیزی رکورد پژوهشی است. هیچ promotion، signal emission، اتصال broker، merge یا deployment مجاز نشده است.


## مرحلهٔ ثبت مستقل اجرای Sandbox و گزارش OOS قابل بازپخش — ۲۰۲۶-۱۲-۲۰

### پیاده‌سازی

1. ماژول `app/research/sandbox_run_registry.py` و جدول مستقل `sandbox_oos_runs` اضافه شد.
2. قرارداد نسخه‌دار `imi-sandbox-oos-run-v1`، شناسهٔ content-addressed بر پایهٔ SHA-256 محتوای canonical، ثبت idempotent و حفاظت SQLite در برابر UPDATE/DELETE پیاده‌سازی شد.
3. payload کامل هر اجرا در دفترکل ذخیره می‌شود: گزارش OOS شامل مشاهده‌های شبیه‌سازی‌شدهٔ هر نتیجه، خلاصه و مرز زمانی هر fold، شناسه و checksum snapshot، digest برنامهٔ کامپایل‌شده، پارامترها و referenceهای منبع.
4. digest برنامه از روی محتوای واقعی `evidence.program` دوباره محاسبه می‌شود؛ تعداد نتایج و شمار هر fold باید با یکدیگر تطبیق داشته باشند. مرزهای زمانی و foldها نیز باید در report و evidence یکسان باشند.
5. provenance اجباری در run record شامل provider، source timestamp، license reference و provider dataset ID است. این مقادیر claimهای منبع ثبت‌شده‌اند؛ به‌تنهایی اصالت vendor یا اعتبار حقوقی license را اثبات نمی‌کنند.
6. اجرای Sandbox می‌تواند `preregistration_id` دریافت کند. در صورت ارائه، preregistration از دفترکل اصلی resolve و invention ID، family و نسخه/هویت binding روش تطبیق داده می‌شود. وضعیت پیوند تا بررسی مستقل `DECLARED_PENDING_INDEPENDENT_REVIEW` است.
7. اجرای بدون preregistration همچنان فقط برای اکتشاف ثبت می‌شود و وضعیت صریح آن `UNLINKED_EXPLORATORY_NOT_ELIGIBLE` است؛ چنین اجرایی مبنای ادعای آزمون تأییدی یا promotion نیست.
8. گزارش کامل OOS در دفترکل run نگهداری می‌شود؛ دفترکل خلاصهٔ invention assessment همچنان trade-level observations را در خودش نگه نمی‌دارد و اکنون با `sandbox_run_id` به گزارش کامل متصل است. منظور از observationهای ذخیره‌شده فقط خروجی شبیه‌سازی تاریخی DSL است، نه سفارش یا معاملهٔ واقعی بروکر.
9. APIهای زیر افزوده شدند:
   - `GET /api/research/sandbox-runs/{run_id}`
   - `GET /api/research/inventions/{invention_id}/sandbox-runs`
10. هنگام خواندن run، سیستم invention، snapshot و checksum واقعی آن را دوباره از registry resolve می‌کند؛ اگر run به preregistration متصل باشد، شناسه و digest preregistration نیز دوباره resolve و بررسی می‌شوند. reference گم‌شده یا ناسازگار fail-closed است.

### تست و CI نهایی این مرحله

- تست‌های content-addressing، replay idempotent، مالکیت referenceها، append-only triggers، تشخیص tampering، تطبیق digest برنامه، reconcile تعداد نتایج و foldها، provenance اجباری و linkage اختراع/preregistration اضافه شدند.
- تست API، ثبت run کامل، بازیابی report، تطبیق snapshot و رد reference خراب یا preregistration مفقود را بررسی می‌کند.
- CI روی commit کد `6fbffc693587e2ae11c2df7303de0ff510e43940`، workflow run `50655749015` / run number `2145`:
  - **698 passed**
  - **0 failed**
  - 1 warning
  - compileall موفق
  - بررسی syntax جاوااسکریپت موفق
  - source-package موفق

### محدودیت‌ها و وضعیت تصمیم

- پیوند preregistration، فقط هویت و digest را متصل می‌کند؛ اظهارنامهٔ mapping هنوز مستقل بررسی نشده است.
- snapshot checksum و ثبت provider/license reference، authenticity یا مجوز حقوقی را تأیید نمی‌کند. verification مستقل provider، dataset و license همچنان مرحلهٔ بعد است.
- Sandbox همچنان فقط DSL محدود و allow-list شده را اجرا می‌کند؛ expression آزاد invention اجرا نمی‌شود.
- OOS foldها به‌تنهایی پنج gate علمی/اقتصادی را پاس نمی‌کنند؛ تعدد آزمون، استقلال آماری، آزمون خارج از نمونهٔ مستقل، هزینه‌های واقعی و review مستقل همچنان باید در زنجیرهٔ کامل ارزیابی شوند.
- runهای بدون preregistration صریحاً exploratory می‌مانند.
- `promotion=FORBIDDEN` و `signal_emission=DISABLED` حفظ شده‌اند.

**تصمیم:** زنجیرهٔ immutable و قابل بازیابی برای اجرای Sandbox و گزارش کامل OOS پیاده‌سازی و با CI سبز تأیید شد. مرحلهٔ بعد طبق ترتیب ممیزی، provenance/license attestation مستقل است؛ پس از آن mathematical receipt و independent-review ledger تکمیل می‌شوند. هیچ merge، deployment یا تغییر در ELIA QUANT، ELIA98 یا YK65 انجام نشده است.


## مرحلهٔ provenance و attestation منبع/مجوز — ۲۰۲۶-۱۲-۲۰

### قرارداد و پیاده‌سازی

1. ماژول `app/data/provenance_attestation_registry.py` و دفترکل مستقل `source_license_attestations` اضافه شد.
2. قرارداد `imi-source-license-attestation-v1` ادعای provenance و license را به `snapshot_id` و checksum دقیق snapshot متصل می‌کند.
3. receipt باید provider، dataset، license reference، source timestamp، شناسهٔ صادرکننده، نقش، زمان صدور، HTTPS evidence URI، SHA-256 مدرک، key ID و امضای Ed25519 را داشته باشد.
4. امضا روی canonical JSON تمام فیلدهای receipt به‌جز خود signature محاسبه و با کلید عمومی Ed25519 بررسی می‌شود.
5. trust anchor به‌صورت out-of-band از متغیر محیطی `IMI_PROVENANCE_TRUSTED_ED25519_KEYS` بارگذاری می‌شود. ساختار مورد انتظار:
   ```json
   {
     "auditor-key-id": {
       "public_key": "BASE64_RAW_32_BYTE_ED25519_PUBLIC_KEY",
       "issuer_id": "exact-configured-auditor-id",
       "issuer_role": "INDEPENDENT_AUDITOR"
     }
   }
   ```
   هویت و نقش امضاکننده باید با trust anchor پیکربندی‌شده تطبیق داشته باشد؛ صرف دانستن یک public key یا نوشتن نام یک auditor کافی نیست.
6. دفترکل content-addressed، append-only و idempotent است؛ UPDATE/DELETE در SQLite مسدود و tampering خارج از trigger با بررسی digest و signature در read path شناسایی می‌شود.
7. کلید ناموجود وضعیت `PENDING_TRUST_ANCHOR` می‌دهد. امضای provider/licensor با کلید معتبر، وضعیت مستقل نمی‌گیرد و با `SIGNED_BY_PROVIDER_OR_LICENSOR_NOT_INDEPENDENT` مشخص می‌شود. فقط نقش `INDEPENDENT_AUDITOR` با کلید identity-bound معتبر می‌تواند وضعیت `INDEPENDENT_ATTESTOR_SIGNATURE_VERIFIED_CLAIM_ONLY` بگیرد.
8. حذف یا تغییر trust anchor پس از ثبت attestation مستقل، در زمان resolve باعث شکست اعتبارسنجی می‌شود؛ سیستم به‌جای حفظ وضعیت سبز قدیمی fail-closed می‌کند.
9. APIها اضافه شدند:
   - `POST /api/research/provenance/attestations`
   - `GET /api/research/provenance/attestations/{attestation_id}`
   - `GET /api/research/snapshots/{snapshot_id}/provenance-attestations`
10. اجرای Sandbox متصل به preregistration اکنون بدون attestation مستقل معتبر مجاز نیست. شناسه و digest attestation در گزارش OOS و evidence ثبت می‌شوند و هنگام بازیابی run، دوباره از دفترکل attestation resolve و با snapshot تطبیق داده می‌شوند.

### مرز ادعای اعتبار

- وضعیت `INDEPENDENT_ATTESTOR_SIGNATURE_VERIFIED_CLAIM_ONLY` فقط ثابت می‌کند یک کلید عمومی از پیش مورد اعتماد، ادعای مشخص را امضا کرده است.
- محتوای فایل `evidence_uri` در این مرحله دانلود یا hash آن با بایت‌های واقعی فایل تطبیق داده نشده؛ به همین دلیل `evidence_content_status=NOT_FETCHED_OR_VERIFIED` باقی می‌ماند.
- وضعیت حقوقی مجوز تأیید نمی‌شود و همواره `license_legal_status=NOT_A_LEGAL_OPINION` است.
- صلاحیت حرفه‌ای، استقلال واقعی، تعارض منافع و سابقهٔ auditor هنوز در دفترکل reviewer جداگانه بررسی نشده‌اند. trust anchor هویت کلید را تثبیت می‌کند، نه صلاحیت یا نبود تعارض منافع را.
- اگر هیچ trust anchor معتبر در محیط پیکربندی نشود، تمام receiptها pending می‌مانند و هیچ preregistered OOS run نمی‌تواند با آن‌ها اجرا شود.
- اجرای exploratory بدون preregistration می‌تواند بدون attestation ثبت شود، اما وضعیت آن `UNVERIFIED_NO_INDEPENDENT_ATTESTATION` است و واجد شرایط تأیید علمی نیست.

### تست و CI

- تست‌های Ed25519 معتبر/نامعتبر، هویت و نقش trust anchor، pending سپس resolve، امضای provider در برابر auditor مستقل، snapshot mismatch، HTTPS evidence URI، tampering، append-only و APIهای provenance اضافه شدند.
- تست یکپارچه Sandbox نشان می‌دهد preregistered run بدون attestation رد می‌شود و با receipt امضاشدهٔ auditor دارای trust anchor به snapshot متصل می‌شود.
- CI روی commit کد `dd22ab5539a5398ff289ac7d891ad9ec5cd061f8`، workflow run `50656463656` / run number `2162`:
  - **706 passed**
  - **0 failed**
  - 1 warning
  - compileall موفق
  - بررسی syntax جاوااسکریپت موفق
  - source-package موفق

**تصمیم:** دفترکل امضاشدهٔ provenance/license claim و اتصال اجباری آن به preregistered OOS run پیاده‌سازی شد. این مرحله تأیید حقوقی license یا صحت بایت‌های سند را ادعا نمی‌کند. گام بعد طبق ممیزی، تکمیل mathematical receipt نسخه‌دار و سپس independent-review/COI ledger است. هیچ merge، deployment یا تغییر در ELIA QUANT، ELIA98 یا YK65 انجام نشده است.


## مرحلهٔ Mathematical Receipt نسخه‌دار و دفترکل Independent Review/COI — ۲۰۲۶-۱۲-۲۰

### Mathematical Verification Receipt

1. قرارداد `imi-math-verification-receipt-v1` به رجیستری ریاضی افزوده شد. receipt اکنون envelope صریحی دارد که `artifact_sha256`، نسخهٔ قرارداد و خروجی کامل verifier را به هم متصل می‌کند.
2. شناسهٔ receipt از canonical content شامل artifact digest و envelope محاسبه می‌شود؛ ثبت تکراری همان محتوا idempotent است و receipt ID جدید تصادفی ساخته نمی‌شود.
3. ثبت با `BEGIN IMMEDIATE`، append-only triggers و digest validation در read path محافظت می‌شود.
4. رجیستری فقط هویت/version و proof contract allow-list شدهٔ `imi-restricted-math-verifier@1.0.0` را می‌پذیرد؛ receipt باید schema کامل، finite numeric values، method/proof digest، تعداد observations، residual و tolerance را داشته باشد.
5. receiptهای قدیمی بدون contract جدید حذف یا جعل نمی‌شوند؛ با وضعیت `LEGACY_UNVERSIONED` قابل مشاهده می‌مانند و به قرارداد جدید ارتقا داده نمی‌شوند.
6. API بازیابی تکی اضافه شد: `GET /api/research/math-verification-receipts/{receipt_id}`.
7. دامنهٔ verifier همچنان محدود به theorem هویت log-return تلسکوپی است؛ این registry یا verifier یک theorem prover عمومی نیست.

### Independent Reviewer و COI Ledger

1. ماژول `app/research/independent_review_registry.py` و جدول append-only `independent_reviews` اضافه شد.
2. قرارداد `imi-independent-review-v1` reviewer ID و role، subject type/ID/digest، scope بررسی، credential reference و digest، COI declaration، outcome، review statement، limitations، evidence reference/digest، timestamp و امضای Ed25519 را ثبت می‌کند.
3. trust anchorها از متغیر محیطی `IMI_REVIEW_TRUSTED_ED25519_KEYS` و با همان ساختار identity-bound key object بارگذاری می‌شوند؛ نقش مجاز برای این دفترکل `INDEPENDENT_REVIEWER` است.
4. subjectهای پشتیبانی‌شده در API عبارت‌اند از `SANDBOX_OOS_RUN`، `MATHEMATICAL_RECEIPT` و `PROVENANCE_ATTESTATION`. پیش از ثبت و هنگام بازیابی، subject از دفترکل اصلی resolve می‌شود.
5. وضعیت امضای معتبر با COI اظهارشدهٔ بدون تعارض `INDEPENDENT_ATTESTOR_SIGNATURE_VERIFIED_CLAIM_ONLY` است. اگر تعارض اعلام شود یا COI ارزیابی نشده باشد، وضعیت `CONFLICT_DISCLOSED_OR_NOT_ASSESSED` خواهد بود. کلید ناموجود به `PENDING_TRUST_ANCHOR` منجر می‌شود.
6. outcomeهای `PASS/FAIL/INCONCLUSIVE/CONDITIONAL` فقط نتیجهٔ امضاشدهٔ reviewer هستند؛ حتی `PASS` به معنی عبور خودکار از gate علمی یا اجازهٔ promotion نیست.
7. reviewer credential و evidence URI در این مرحله دانلود و با بایت‌های واقعی تطبیق داده نمی‌شوند؛ وضعیت آن‌ها صریحاً `NOT_FETCHED_OR_VERIFIED` است. COI نیز اظهارنامهٔ امضاشدهٔ خود reviewer است، نه کشف مستقل تعارض.
8. APIها اضافه شدند:
   - `POST /api/research/independent-reviews`
   - `GET /api/research/independent-reviews/{review_id}`
   - `GET /api/research/subjects/{subject_type}/{subject_id}/independent-reviews`

### تست و CI

- تست‌های receipt نسخه‌دار، artifact binding، content-addressed identity، idempotent replay، allow-list verifier، tampering و API lookup اضافه شدند.
- تست‌های review signature، identity-bound reviewer key، COI conflict، pending trust anchor، subject resolution، append-only، tampering و APIها اضافه شدند.
- CI روی commit کد `38034200b36209c5bb1d499b67dbea0f1ea07c46`، workflow run `50657480993` / run number `2181`:
  - **717 passed**
  - **0 failed**
  - 1 warning
  - compileall موفق
  - بررسی syntax جاوااسکریپت موفق
  - source-package موفق

### وضعیت زنجیره و محدودیت‌های باقی‌مانده

- چهار لایهٔ ثبت‌شده اکنون referenceهای immutable دارند: invention/preregistration، snapshot و sandbox OOS run، source/license attestation claim، mathematical receipt و reviewer/COI declaration.
- استقلال reviewer در این نسخه بر پایهٔ trust anchor کلید و امضای ادعا است؛ صلاحیت واقعی، اعتبار credential، وابستگی سازمانی و نبود تعارض منافع هنوز از منبع مستقل راستی‌آزمایی نشده‌اند.
- evidence URIهای provenance و reviewer هنوز دانلود نشده‌اند؛ هش ثبت‌شده صرفاً claim امضاشده است، نه هش محاسبه‌شده از فایل دریافت‌شده.
- mathematical verifier فقط theorem allow-list شده را بررسی می‌کند. هیچ روش دیگر با این receiptها به‌صورت خودکار اثبات نمی‌شود.
- نتیجهٔ reviewer یا verifier به‌تنهایی پنج gate کامل ریاضی/آماری/OOS-اطلاعاتی/زمانی/اقتصادی را پاس نمی‌کند.
- `promotion=FORBIDDEN` و `signal_emission=DISABLED` همچنان برقرارند.

**گام بعد:** ساخت final chain evaluator که referenceهای preregistration، invention، snapshot، sandbox run، multiplicity assessment، mathematical receipt، provenance attestation و independent review را با یکدیگر resolve کند و برای هر یک از پنج gate وضعیت مستقل PASS/FAIL/BLOCKED/LEGACY ارائه دهد؛ بدون هیچ promotion خودکار. هیچ merge، deployment یا تغییر در ELIA QUANT، ELIA98 یا YK65 انجام نشده است.


## مرحلهٔ Final Scientific Chain Evaluator و ثبت نتیجهٔ پنج Gate — ۲۰۲۶-۱۲-۲۰

### زنجیرهٔ مرجع‌محور

1. ماژول `app/research/final_chain_evaluator.py` برای ارزیابی fail-closed زنجیرهٔ نهایی اضافه شد.
2. ارزیابی، اختراع و preregistration را به parameter grid و candidate evidence منجمد، snapshot، sandbox OOS run، multiplicity family و assessment، scientific assessment، mathematical receipt، provenance attestation و در صورت وجود independent review متصل می‌کند.
3. شناسه‌ها و digestهای parameter grid و candidate evidence از scientific assessment resolve می‌شوند؛ سیستم آن‌ها را با registry اصلی، preregistration، snapshot، method/family، candidate parameters، چهار جزء هزینه، holding period و تعداد foldها تطبیق می‌دهد.
4. اگر preregistration به invention assessment قبلی اشاره کند، آن رکورد نیز resolve و با invention و sandbox run جاری تطبیق داده می‌شود؛ reference مفقود یا ناسازگار در global blockers ثبت می‌شود.
5. ارزیابی پنج gate مستقل را با وضعیت‌های صریح `PASS/FAIL/BLOCKED/LEGACY` برمی‌گرداند:
   - **Mathematical:** receipt نسخه‌دار، artifact digest، method digest و theorem allow-list شده.
   - **Statistical:** multiplicity family کامل، correction/alpha، hypothesis list، digest assessment و scientific statistical gate.
   - **OOS/Information:** candidate evidence منجمد، observation count، independent date clusters، effective sample size، data-sufficiency gate و provenance attestation متصل به snapshot.
   - **Temporal:** temporal gate علمی، fold boundaries، ترتیب زمانی و قرارگیری signal/entry/exit در fold بدون overlap.
   - **Economic:** net-economic gate علمی و تطبیق دقیق spread/commission/slippage/swap بین برنامه، candidate evidence، grid و preregistration.
6. وضعیت independent review جداگانه بررسی می‌شود. حتی review با امضای معتبر و outcome برابر PASS تا زمانی که بایت‌های credential/evidence و COI مستقل بررسی نشده باشند، `BLOCKED` می‌ماند.
7. هزینه‌های مدل‌شده می‌توانند gate اقتصادی را در محدودهٔ همان cost model پاس کنند؛ این PASS به معنی تطبیق با broker fills یا market impact واقعی نیست.
8. نبود هر یک از referenceهای اجباری یا mismatch در cross-linkها global blocker ایجاد می‌کند. overall فقط در صورت PASS همهٔ gateها، review و نبود global blocker می‌تواند PASS شود.
9. هیچ نتیجه‌ای promotion یا signal emission را فعال نمی‌کند؛ خروجی همواره `promotion=FORBIDDEN` و `signal_emission=DISABLED` را حفظ می‌کند.

### API و دفترکل

- `POST /api/research/final-chain/evaluate`
- `GET /api/research/final-chain/evaluations/{evaluation_id}`
- `FinalChainEvaluationRegistry` با قرارداد `imi-final-scientific-chain-v1`، evaluation ID محتوایی، digest جداگانهٔ references/evaluation، ثبت idempotent و append-only SQLite اضافه شد.
- در GET، referenceهای ذخیره‌شده دوباره resolve و ارزیابی جاری نیز برگردانده می‌شود؛ بنابراین وضعیت قدیمی بدون بررسی مجدد trust anchors به‌عنوان وضعیت فعلی جا زده نمی‌شود.

### وضعیت gateها و محدودیت فعلی

- در تست end-to-end ساختاری، gateهای mathematical/statistical/OOS/temporal/economic می‌توانند با شواهد کامل و تطبیق cross-reference به PASS برسند.
- در زنجیرهٔ فعلی، independent-review gate به علت verify نشدن مستقل credential و محتوای COI/evidence همچنان BLOCKED است؛ بنابراین overall فعلاً BLOCKED می‌ماند.
- OOS gate فقط وقتی قابل PASS است که candidate evidence و آمار cluster/effective-sample از scientific assessment با حداقل‌های preregistration تطبیق داشته باشند.
- Economic PASS فقط در محدودهٔ محاسبات روی cost model منجمد است؛ broker fill، financing واقعی و market-impact مستقل هنوز verify نشده‌اند.
- این evaluator از روی داده‌های ناقص، عدد کیفیت یا درصد موفقیت نمی‌سازد و نبود داده را به PASS تبدیل نمی‌کند.

### تست و CI

- تست‌های gate-by-gate، mismatch در multiplicity و math receipt، temporal overlap، provenance نامعتبر، عدم ارتقای reviewer claim به credential verification، ثبت idempotent و API persistence/lookup اضافه شدند.
- CI روی commit کد `335adcfb130bdbb9721831ff4a3941149307c8ab`، workflow run `50658744072` / run number `2202`:
  - **724 passed**
  - **0 failed**
  - 1 warning
  - compileall موفق
  - بررسی syntax جاوااسکریپت موفق
  - source-package موفق

**تصمیم:** final chain evaluator و دفترکل نتیجهٔ پنج gate پیاده‌سازی و با CI سبز تأیید شد. وضعیت overall همچنان BLOCKED است تا credential/COI و بایت‌های evidence مستقل بررسی شوند و هزینه‌های واقعی اجرا نیز مستند شوند. هیچ merge، deployment یا تغییر در ELIA QUANT، ELIA98 یا YK65 انجام نشده است.


---

## ممیزی تکمیلی ۰۱۹

سخت‌سازی نهایی زنجیره، بازتولید sample statistics، اعتبارسنجی کامل multiplicity family، chronology و read-path رجیستری‌ها در سند زیر ثبت شده است:

`independent_market_intelligence/docs/IMI_FINAL_CHAIN_INTEGRITY_AUDIT_019_FA.md`

نتیجهٔ CI در این مرحله: ۷۴۹ تست موفق، صفر شکست؛ source-package موفق. موانع independent reviewer/COI، اصالت و مجوز منبع، هم‌ارزی method، trusted timestamping و هزینه‌های اجرای واقعی همچنان صریحاً باز هستند. هیچ merge یا deployment انجام نشده است.
