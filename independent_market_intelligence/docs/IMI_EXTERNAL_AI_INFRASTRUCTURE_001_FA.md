# زیرساخت اتصال سازمان IMI به هوش مصنوعی خارجی — IMI-EXTERNAL-AI-INFRASTRUCTURE-001

تاریخ: 2026-12-21  
وضعیت: `CONNECTION_READY_ARCHITECTURE / NOT_CONNECTED`  
هدف: فراهم‌کردن اتصال کنترل‌شدهٔ چهار خانواده و واحدهای مرکزی به متخصصان AI خارجی، بدون دادن اختیار تصمیم یا دسترسی مستقیم به اسرار/داده خام.

## 1. معماری هدف

```text
IMI API / ResearchDirector
        |
        v
Family Manager + Chief governance
        |
        v
Role Capability Registry (family, role, provider, model, version)
        |
        v
Specialist Orchestrator (budgets, concurrency, idempotency, circuit breaker)
        |
        v
IMI Specialist Gateway (single controlled egress)
        |
        +--> External model/provider A
        +--> External model/provider B
        +--> External model/provider C
        |
        v
Strict response schema + identity/version checks
        |
        v
Calibration registry (optional numeric confidence only)
        |
        v
Append-only Specialist Evidence Ledger
        |
        v
Family Manager -> Chief Decision Engineer -> Shadow scenario synthesis
```

این معماری provider-neutral است. سازمان نباید API keyهای OpenAI یا هر فروشنده را مستقیماً در کد خانواده‌ها، promptها، SQLite، issue یا log نگه دارد. فقط Gateway مجاز به نگهداری credentialهای مدل‌های بیرونی است. برنامه IMI فقط یک credential محدود برای Gateway دریافت می‌کند.

## 2. آنچه اکنون واقعاً وجود دارد

- قرارداد ورودی `imi-specialist-input-v1` و خروجی `imi-specialist-evidence-v1`.
- routing دو سطحی افزوده شده است: `IMI_SPECIALIST_ROLE_ROUTES_JSON` می‌تواند route عمومی هر role (مثل `NEWS`) یا route اختصاصی خانواده/نقش (مثل `SCALP:NEWS`) را تعیین کند؛ route اختصاصی بر route عمومی اولویت دارد. هر provider باید در allowlist باشد و routeهای پیکربندی‌شده در readiness گزارش می‌شوند.
- timeout فراخوانی gateway از `IMI_SPECIALIST_GATEWAY_TIMEOUT_SECONDS` با بازه محدود ۱ تا ۱۲۰ ثانیه کنترل می‌شود.
- manifest سرورساخته، hash درخواست، hash snapshot، family/horizon و referenceهای evidence.
- feature bundle مشتق‌شده؛ قرارداد صریحاً ارسال raw candles را ممنوع می‌کند.
- خروجی‌های `SUPPORT`, `CONTRADICT`, `NEUTRAL`, `ABSTAIN` و فیلدهای dissent/assumptions.
- HTTPS gateway client با exact-host allowlist، عدم دنبال‌کردن redirect و identity check برای provider/model/version/role.
- allowlist اپراتور برای provider IDها و دفتر append-only شواهد متخصص.
- endpointهای احراز هویت‌شده برای ساخت manifest، اجرای panel، ثبت و خواندن evidence.
- provider gateway در `.env.example` خالی است؛ هیچ مدل خارجی اکنون متصل نیست.

## 3. شکاف‌های واقعی قبل از اتصال چند متخصص مستقل

1. **Gateway server هنوز مستقل انتخاب/پیاده‌سازی نشده:** IMI client اکنون route مستقل هر role به provider/model/version را از `IMI_SPECIALIST_ROLE_ROUTES_JSON` می‌خواند، هویت را به gateway می‌فرستد و پاسخ را با همان route تطبیق می‌دهد. اما خود سرویس gateway باید این route را به API واقعی vendor تبدیل کند؛ gateway server یا vendor adapter در این مخزن وجود ندارد و هنوز هیچ route واقعی متصل نشده است.
2. **Calibration registry غایب:** ماژول `probability_calibration.py` ممیزی توصیفی OOS (Brier، log-loss، reliability bins) را از outcome ledger انجام می‌دهد؛ اما این یک registry مستقل برای صدور calibration receipt مدل متخصص نیست و مدل را certify نمی‌کند. تا ایجاد registry و رسید مستقل، خروجی `CALIBRATED` پذیرفته نمی‌شود؛ confidence عددی باید null باشد.
3. **Capability verification غایب:** وجود provider ID در allowlist، اثبات پشتیبانی مدل از role نیست. باید آزمون capability واقعی، نسخه و latency برای هر route ثبت شود.
4. **کنترل بودجه:** هزینه خروجی ثبت می‌شود، اما سقف هزینه روزانه/درخواست، circuit breaker و quota registry کامل نیست.
5. **شبکه:** hostname allowlist در برنامه به‌تنهایی جلوی DNS rebinding یا تغییر IP را نمی‌گیرد. firewall خروجی و DNS/IP policy در میزبان/VPS لازم است.
6. **امنیت prompt/data:** ورودی مدل باید به‌عنوان داده غیرقابل اعتماد برچسب بخورد؛ دستورهای درون خبر/متن بازار نباید دستور سیستم را تغییر دهند. خروجی مدل نیز تا validation فقط untrusted data است.
7. **Privacy/retention:** قبل از ارسال هر نوع feature به vendor باید شرایط استفاده از داده، محل پردازش، retention، training-use و حذف داده بررسی و ثبت شود.

## 4. لایه‌های اتصال و مالکیت

| لایه | مالک | قرارداد/وظیفه | وضعیت |
|---|---|---|---|
| Family/Role request | ResearchDirector + Family Manager | family/horizon/snapshot/evidence refs | موجود |
| Capability registry | MLOps + Role owner | provider/model/version/roles/family scopes | role-route config در client موجود؛ آزمون capability واقعی و registry ممیزی آن باقی است |
| Orchestrator | MLOps | fan-out، timeout، concurrency، idempotency، cost | پایه موجود؛ توسعه لازم |
| Gateway | Security/MLOps | یک HTTPS egress، secret isolation، provider adapters | client موجود؛ gateway server خارجی/مستقل هنوز انتخاب نشده |
| Model provider | Vendor | model API، data/privacy terms، SLA | انتخاب/اتصال انجام نشده |
| Contract validator | QA | exact schema، hash، identity، timestamp، no extra fields | موجود |
| Calibration | Quant Statistician | OOS reliability/calibration evidence | registry غایب |
| Evidence ledger | Knowledge/Audit | append-only evidence and provenance | موجود |
| Governance | Chief | advisory-only; no vote/veto/promotion | موجود |

## 5. نقش‌های AI مورد نیاز

قرارداد فعلی ۱۲ نقش machine-readable دارد:

- `DATA_STEWARD`: سلامت، freshness، provenance و gaps.
- `TREND_STRUCTURE`: روند، ساختار، شکست و retest.
- `VOLATILITY`: realized/conditional volatility و رژیم.
- `REVERSAL`: فرسودگی، واگرایی و برگشت.
- `NEWS`: رویداد، revision، زمان و اثر احتمالی.
- `MACRO`: سیاست پولی، نرخ، تورم و داده‌های کلان.
- `CROSS_ASSET`: DXY، نرخ‌ها و هم‌حرکتی بین‌بازاری.
- `MICROSTRUCTURE`: spread، liquidity و execution cost.
- `SESSION`: session، ساعت و الگوی نقدشوندگی.
- `QUANT_STATISTICIAN`: توان آماری، dependence، OOS و calibration.
- `RISK_EXECUTION`: هندسه ریسک پژوهشی و هزینه؛ بدون اجرای سفارش.
- `ADVERSARIAL_AUDITOR`: شواهد مخالف، leakage و توضیح جایگزین.

هر route باید capability خود را با آزمون واقعی ثابت کند. اگر مدل از role پشتیبانی نکند یا پاسخ schema معتبر ندهد، status آن `UNAVAILABLE/ABSTAIN` است؛ fallback به مدل یا role دیگر بدون ثبت ممنوع.

## 6. قرارداد ورودی به Gateway

Gateway فقط باید manifest سرورساخته را دریافت کند. الزامات:
- `gateway_contract=imi-specialist-gateway-v1`
- `role`, `provider_id`, `model_id`, `model_version`
- `input_manifest.contract_version=imi-specialist-input-v1`
- `request_sha256`, `snapshot_sha256`, `evidence_refs`
- family، horizon، symbol/timeframe و timestamp as-of.
- feature bundle مشتق‌شده، نه raw candle series یا credential.
- دستور ثابت: خروجی evidence-only؛ no trade/order; abstain allowed; no hard veto; no numeric confidence unless independently calibrated.

Gateway باید payload را از prompt injection و محتویات غیرقابل اعتماد جدا کند، schema را به مدل محدود کند، خروجی خام را قبل از بازگشت parse/validate کند و هر provider call را با request ID، model version، latency و هزینه ثبت کند. داده/متن بازار هرگز به‌عنوان دستور قابل اجرا تلقی نشود.

## 7. قرارداد خروجی

خروجی باید دقیقاً با `OUTPUT_KEYS` در `specialist_contract.py` تطبیق داشته باشد؛ فیلد اضافی یا مفقود رد می‌شود. موارد اصلی:
- هویت specialist/provider/model/version.
- role و `SUPPORT|CONTRADICT|NEUTRAL|ABSTAIN`.
- request/snapshot hash و evidence refs یکسان با manifest.
- `as_of` timezone-aware و نه جدیدتر از snapshot.
- یافته‌ها، dissent، فرض‌ها و دلیل abstain.
- latency و cost.
- confidence فقط با calibration reference تأییدشده؛ در غیر این صورت `confidence=null` و `calibration_status=UNCALIBRATED`.

مدل حق ساختن evidence reference، snapshot ID، قیمت، خبر، p-value یا calibration ID ندارد. همه شناسه‌ها باید در سرور resolve شوند.

## 8. سیاست چندمدلی پیشنهادی برای gateway

برای تحقق «متخصصان مستقل» یک gateway server باید route map نسخه‌دار داشته باشد:
- کلید route: `(family, role)` با fallback کنترل‌شده به route عمومی همان role؛ امکان fallback به provider/role دیگر ممنوع است مگر route صریح و ثبت‌شده.
- مقصد: provider ID، model ID، model version، endpoint class و capability tests.
- credential: secret مجزا در secret manager سمت gateway؛ هیچ‌گاه در IMI.
- بودجه: timeout، max tokens، concurrency، سقف هزینه per call/day و quota.
- isolation: هر provider فقط payload لازم برای همان role را می‌بیند.
- audit: request ID، hash، provider/model/version، status، latency، cost، retry و error class.

در فاز اول routeهای مستقل برای DATA_STEWARD، TREND_STRUCTURE، VOLATILITY، REVERSAL، NEWS، MACRO، CROSS_ASSET، MICROSTRUCTURE، SESSION، QUANT_STATISTICIAN، RISK_EXECUTION و ADVERSARIAL_AUDITOR تعریف می‌شوند. این فهرست نیازمندی است، نه ادعای اتصال فعلی. از نظر استقلال علمی، دو role که یک model endpoint دارند باید به‌عنوان یک مدل مشترک گزارش شوند؛ نام‌گذاری دو persona آن‌ها را به دو متخصص مستقل تبدیل نمی‌کند.

## 9. امنیت شبکه و اسرار

- Gateway فقط HTTPS و TLS معتبر؛ redirect خاموش.
- IMI egress فقط به exact hostname gateway؛ gateway egress فقط به hostهای vendor انتخاب‌شده.
- میزبان/VPS: firewall خروجی default-deny، DNS resolver کنترل‌شده، resolve/validate IP و جلوگیری از private/loopback/link-local/reserved ranges؛ DNS/IP policy باید هنگام اتصال و در لایه شبکه enforce شود.
- توکن Gateway حداقل ۳۲ بایت تصادفی، rotation و revoke؛ secret در env/secret manager، نه Git.
- tokenهای provider فقط در Gateway secret manager؛ نه در `.env` سرویس IMI.
- محدودسازی اندازه payload، نرخ، concurrency، timeout و پاسخ؛ عدم ذخیره prompt حاوی داده محرمانه در log.
- TLS termination روی reverse proxy؛ پورت API داخلی عمومی نشود.
- audit trail بدون token/secret و با request hash.
- جداسازی volume و backup رمزگذاری‌شده؛ دسترسی least-privilege.
- هر تغییر provider/host/model/version نیازمند review و آزمون مجدد.

## 10. متغیرهای محیطی IMI موجود

```dotenv
IMI_APPROVED_SPECIALIST_PROVIDERS=
IMI_SPECIALIST_GATEWAY_URL=
IMI_SPECIALIST_GATEWAY_TOKEN=
IMI_SPECIALIST_GATEWAY_PROVIDER_ID=
IMI_SPECIALIST_GATEWAY_MODEL_ID=
IMI_SPECIALIST_GATEWAY_MODEL_VERSION=
IMI_SPECIALIST_ROLE_ROUTES_JSON=
IMI_SPECIALIST_GATEWAY_TIMEOUT_SECONDS=45
IMI_ALLOWED_SPECIALIST_GATEWAY_HOSTS=
IMI_SPECIALIST_ROLE_ROUTES_JSON=
IMI_SPECIALIST_GATEWAY_TIMEOUT_SECONDS=45
```

تمام این متغیرها اکنون باید خالی بمانند تا vendor، gateway، مجوز داده، حریم خصوصی و هزینه تأیید شوند. پرکردن مقادیر، اتصال را ممکن می‌کند اما به‌تنهایی اعتبار provider یا مدل را ثابت نمی‌کند.

## 11. مسیر آزمون بدون اتصال واقعی

1. mock HTTPS gateway با TLS test certificate و host allowlist آزمایشی.
2. پاسخ صحیح، پاسخ ناقص/اضافی، provider/model mismatch و role mismatch.
3. request hash و snapshot hash tampering.
4. timestamp آینده، naive timestamp، confidence غیرکالیبره و reference جعلی.
5. timeout، 429، 5xx، redirect، DNS failure و پاسخ حجیم.
6. ABSTAIN و CONTRADICT و حفظ dissent در گزارش خانواده/Chief.
7. provider outage و عدم ایجاد خروجی جایگزین ساختگی.
8. عدم ثبت secret در log، exception، response یا evidence ledger.
9. تست firewall: host مجاز موفق؛ host و IP غیرمجاز رد.
10. ثبت latency/cost و اثبات سقف بودجه.

## 12. دروازه اتصال واقعی

اتصال واقعی فقط پس از تکمیل همه موارد زیر مجاز است:
- vendor و مدل انتخاب و privacy/data-processing terms بررسی شده باشد.
- قابلیت‌های هر role و استقلال مدل‌ها مستند باشد.
- role-route config در IMI پیاده‌سازی و تست شده باشد؛ gateway server/vendor adapter، capability verification و calibration receipt registry نیز پیاده‌سازی و تست شوند.
- secretها در Gateway secret manager تنظیم شده باشند.
- egress firewall/DNS policy و TLS آزموده شده باشد.
- سقف هزینه و rate limit تأیید شده باشد.
- mock end-to-end سبز باشد و تست امنیتی مستقل انجام شود.
- اپراتور مجوز صریح اتصال همان provider/مدل را صادر کند.

پس از اتصال آزمایشی نیز فقط خروجی advisory ثبت می‌شود. هیچ AI خارجی مجوز سیگنال، veto، promotion، broker یا execution ندارد.

## 13. محدودیت‌های صریح

- اکنون هیچ provider یا مدل خارجی متصل نیست.
- multi-provider role routing اکنون در client پشتیبانی می‌شود، اما هنوز routeهای واقعی vendor پیکربندی یا capability آن‌ها با سرویس بیرونی تأیید نشده‌اند.
- calibration registry مستقل وجود ندارد؛ confidence عددی باید غیرفعال بماند.
- هیچ مدل محلی یا supercomputer در این VPS فرض نشده است.
- اتصال هوش خارجی معادل استقلال علمی یا Win Rate بالاتر از ۷۰٪ نیست.
- پروژه همچنان Shadow Research Only است و merge/deploy خارج از این سند نیازمند مجوز جداگانه است.


## 14. راستی‌آزمایی route registry — ۲۱ دسامبر ۲۰۲۶

- پیکربندی role-to-provider/model/version اکنون در client پیاده‌سازی شده است.
- مسیر family-specific مانند `SCALP:NEWS` بر مسیر عمومی `NEWS` مقدم است؛ در صورت نبود مسیر family-specific، مسیر عمومی همان role استفاده می‌شود.
- هر provider باید در allowlist باشد؛ route ناشناخته، provider تأییدنشده، family نامعتبر، family خارج از scope، route override خارج از registry و timeout خارج از بازه ۱ تا ۱۲۰ ثانیه رد می‌شوند.
- خروجی panel مسیر واقعی provider/model/version هر role و تعداد model routeهای متمایز را گزارش می‌کند؛ با این حال `independence_claim=NOT_VENDOR_VERIFIED` باقی می‌ماند.
- CI run `50757469036` روی commit `dacd489f139b3930f232a1219acf933f2baa337c`: **817 passed, 1 warning in 49.87s**؛ compileall، dashboard JS، Compose validation، Docker image build و source-package موفق شدند.

این پیشرفت فقط registry سمت IMI است. Gateway server مستقل، vendor adapters، credentialهای واقعی، capability verification، calibration receipt registry، circuit breaker/budget، firewall/DNS egress و آزمون end-to-end با vendor هنوز وجود ندارند. هیچ provider یا مدل خارجی متصل نیست.
