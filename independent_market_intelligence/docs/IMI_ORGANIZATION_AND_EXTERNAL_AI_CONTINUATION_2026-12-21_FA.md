# گزارش ادامه و وضعیت سازمان و اتصال هوش خارجی — 2026-12-21

## شناسه و مرجع
- پروژه: Independent Market Intelligence — Autonomous Quantitative Research Lab
- مخزن فعلی: `yahea365/forex-signal-app`
- شاخه: `independent-market-intelligence/bootstrap`
- PR: #15 — باز و Draft
- آخرین commit تأییدشده در این مرحله: `dacd489f139b3930f232a1219acf933f2baa337c`
- CI نهایی: run `50757469036` — هر دو job موفق؛ **817 passed, 1 warning**، compileall و dashboard JS validation و Docker/Compose build و source-package موفق.
- این گزارش و تغییرات فقط در محدوده پروژه مستقل IMI هستند.

## کارهای تکمیل‌شده در این مرحله

1. دفتر عملیاتی سازمان چهارخانواده‌ای:
   - چارت سازمانی و اختیارهای سرپرست، Chief Decision Engineer، Super-Trader و واحدهای مرکزی.
   - مأموریت و داده اصلی/زمینه چهار خانواده SCALP، SWING، MULTI_DAY و FUTURE_TURNING_POINT.
   - چرخه snapshot → context → family dispatch → specialist → risk/exit → manager → chief → synthesis → scientific gates → outcome feedback.
   - جدول تفکیک «پیاده‌سازی‌شده»، «نیازمند اعتبارسنجی» و «پیاده‌سازی‌نشده».
   - معیارهای تکمیل واقعی و مرزهای عدم معامله.

2. زیرساخت اتصال هوش خارجی:
   - قرارداد ورودی/خروجی متخصص و manifest سرورساخته با hash و evidence refs.
   - gateway client با HTTPS، exact-host allowlist، عدم دنبال‌کردن redirect و اعتبارسنجی هویت.
   - routing چندمدلی به تفکیک role و family؛ کلید عمومی role و کلید اختصاصی `FAMILY:ROLE` پشتیبانی می‌شود. route اختصاصی خانواده بر route عمومی همان role اولویت دارد.
   - هر provider باید در `IMI_APPROVED_SPECIALIST_PROVIDERS` تأیید شده باشد؛ family scope و provider/model/version در خروجی کنترل می‌شوند.
   - timeout gateway محدود به ۱ تا ۱۲۰ ثانیه و readiness فهرست roleها و routeهای تنظیم‌شده را بدون ادعای اتصال واقعی گزارش می‌کند.
   - تست‌های route عمومی، route خانواده، provider تأییدنشده، family scope، identity mismatch و timeout اضافه/اصلاح شدند.
   - PR body با تغییرات و وضعیت واقعی به‌روزرسانی شد.

3. اسناد راهنما:
   - `docs/IMI_ORGANIZATION_OPERATING_MODEL_002_FA.md`
   - `docs/IMI_EXTERNAL_AI_INFRASTRUCTURE_001_FA.md`
   - `docs/RENDER_DEPLOYMENT_READINESS_001_FA.md`
   - `docs/IMI_VPS_DOCKER_DEPLOYMENT_001_FA.md`
   - `README.md` به اسناد و محدودیت‌ها پیوند داده شده است.

## نتیجه اعتبارسنجی
- Run `50757183495` چهار خطای integration/test fixture را آشکار کرد؛ هیچ‌کدام پنهان نشدند.
- اصلاح route lookup خانواده، فهرست routeهای readiness و test double اعمال شد.
- Run نهایی `50757469036`: **817 تست موفق، 1 warning**؛ job تست و job source-package هر دو موفق.
- هشدار باقی‌مانده از نوع deprecation ابزار CI است و خطای تست پروژه نیست.
- CI، صحت کد و بسته‌بندی را می‌سنجد؛ اثبات علمی، کیفیت مدل یا سودآوری نیست.

## وضعیت واقعی اتصال AI
**NOT CONNECTED — آماده‌سازی سمت IMI انجام شده، اما سرویس gateway خارجی/adapter vendor هنوز انتخاب و provision نشده است.**
- `IMI_SPECIALIST_ROLE_ROUTES_JSON` و allowlist در نمونه خالی هستند.
- هیچ API key واقعی یا credential در مخزن ثبت نشده است.
- هیچ مدل/فروشنده‌ای فراخوانی نشده و هیچ قابلیت role با endpoint واقعی تأیید نشده است.
- ماژول `probability_calibration.py` ممیزی توصیفی OOS انجام می‌دهد، اما calibration receipt registry مستقل برای صدور اعتماد عددی مدل متخصص وجود ندارد؛ بنابراین confidence عددی متخصصان همچنان غیرفعال است.
- وجود دو route یا دو persona به‌تنهایی استقلال علمی دو مدل را ثابت نمی‌کند.

## موانع باقیمانده برای تکمیل نهایی سازمان

1. انتخاب vendor/model و تأیید شرایط privacy, retention, training-use, data-processing و هزینه.
2. استقرار/تأمین gateway server واقعی و adapterهای provider؛ نگهداری کلیدهای vendor فقط در secret manager همان gateway.
3. آزمون capability واقعی برای هر family/role، health، latency، quota، cost و model-version.
4. تکمیل calibration receipt registry مستقل، قابل ممیزی و متصل به OOS outcomeهای frozen.
5. circuit breaker، idempotency، request budget، rate limit و مدیریت retry.
6. firewall خروجی default-deny، DNS/IP enforcement و جلوگیری از private/loopback/link-local/reserved destinations در سطح شبکه.
7. تست end-to-end و adversarial: prompt injection، data poisoning، malformed output، 429/5xx، timeout، redirect، provider outage و عدم نشت secret.
8. داده واقعی بازار/news/macro با لایسنس قابل‌تأیید و آزمون point-in-time.
9. استقلال علمی واقعی چهار واحد risk/exit؛ اکنون adapter/ledger/policy جدا هستند اما geometry library مشترک است و policyها هنوز unvalidated هستند.
10. تکمیل feedback/drift و UI/workspace سازمانی.
11. جداسازی فیزیکی مخزن GitHub از مخزن مشترک فعلی و انتقال کنترل‌شده CI/history/secrets؛ سپس بازبینی مستقل امنیتی/علمی.
12. انتخاب و خرید VPS فقط پس از بررسی قیمت/پرداخت/منابع؛ deployment فقط با مجوز جداگانه.

## مرزهای ایمنی و اقدام ممنوع
- وضعیت سازمان: `SHADOW_RESEARCH_ONLY`.
- signal emission، broker، order routing و trading: `DISABLED`.
- automatic promotion: `FORBIDDEN`.
- PR #15 همچنان Draft و باز است.
- هیچ merge، deployment، VPS procurement، تغییر Railway/Render، اتصال feed یا AI vendor، broker یا معامله‌ای در این مرحله انجام نشده است.
- هیچ کدی در ELIA QUANT، ELIA98 یا YK65 تغییر نکرده و این پروژه به آن‌ها متصل نشده است.

## گام بعدی پیشنهادی برای ادامه خودکار
تکمیل calibration receipt registry و capability/audit registry برای family-role routes؛ سپس ساخت gateway server/provider adapter قابل تست با mock، بدون وارد کردن credential واقعی. پس از آن، تست egress/network policy و تنها پس از انتخاب vendor و مجوز صریح، اتصال آزمایشی advisory.
