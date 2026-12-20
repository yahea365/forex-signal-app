# AUTONOMOUS / IMI — ممیزی تکمیلی ۲۰۲۶-۱۲-۲۰

## وضعیت مرجع
- پروژه: Independent Market Intelligence — Autonomous Quantitative Research Lab (AUTONOMOUS).
- مخزن میزبانی موقت: `yahea365/forex-signal-app`.
- شاخه: `independent-market-intelligence/bootstrap`.
- PR: #15، باز و Draft؛ ادغام نشده.
- HEAD پس از اصلاح مستندات زمان‌بندی: `2e9ae46b9cd90d1b036c080f800455fdbff36a15`.
- این پروژه همچنان از نظر پوشه‌بندی از برنامه ELIA جداست، اما هنوز از نظر مخزن GitHub جداسازی فیزیکی نشده است.
- هیچ Merge به main، Deploy، اتصال واقعی provider، اتصال broker یا معامله‌ای انجام نشده است.

## اعتبارسنجی CI
- اجرای CI قبلی روی HEAD کد/تست `945e50889e9aef016f07b116cc129963e7f0905a`:
  - compileall موفق.
  - بررسی syntax جاوااسکریپت داشبورد موفق.
  - pytest: **277 passed, 1 warning** در 23.91 ثانیه.
  - تست جدید source-package در همان اجرای CI هنوز در صف بود؛ بنابراین تا زمان دریافت نتیجهٔ نهایی نباید کل workflow را سبز اعلام کرد.
- اجرای CI جدید باید برای HEAD مستندات `2e9ae46...` نیز بررسی شود؛ commit جدید فقط نمونهٔ تنظیمات زمان‌بندی را مستند می‌کند.

## اصلاح واقعی در این نوبت: Scheduler
### نقص شناسایی‌شده
- فایل `app/core/config.py` مقدار پیش‌فرض `IMI_ENABLE_SCHEDULER` را true می‌گرفت، درحالی‌که نمونهٔ env و Scheduler پیش‌فرض false بودند.
- Scheduler زمان و منطقه زمانی را به‌طور کامل از تنظیمات محیطی مصرف نمی‌کرد؛ ساعت و دقیقه در کد ثابت بودند.
- این اختلاف می‌توانست باعث سردرگمی در پیش‌بینی زمان اجرای ممیزی شبانه شود.

### اصلاحات اعمال‌شده
- `app/core/scheduler.py` اکنون تنظیمات را هنگام startup و پس از بارگذاری env می‌خواند.
- زمان‌بندی از `IMI_AUDIT_HOUR`، `IMI_AUDIT_MINUTE` و `IMI_TIMEZONE` استفاده می‌کند.
- مقادیر ساعت/دقیقه نامعتبر یا timezone خالی، با خطای روشن رد می‌شوند.
- Scheduler فقط با opt-in صریح `IMI_ENABLE_SCHEDULER=true` یا مقادیر معادل فعال می‌شود.
- مقدار پیش‌فرض تنظیمات با نمونهٔ env یکسان و خاموش شد.
- تست‌های جدید: خاموشی پیش‌فرض، ساعت و منطقه زمانی سفارشی، پیکربندی نامعتبر، idempotency و shutdown.

### Commitها
- Scheduler implementation: `0b983aefae3cf868b4a427803c72b92fbe4b1e71`
- Default opt-in configuration: `330659a70683afb8445f97f220c18af5d1e90491`
- Scheduler tests: `945e50889e9aef016f07b116cc129963e7f0905a`
- Env example: `2e9ae46b9cd90d1b036c080f800455fdbff36a15`

## گام‌های بعدی — ترتیب اجباری
1. اجرای CI روی HEAD فعلی را تا پایان دنبال کن؛ هر دو job یعنی test و source-package باید موفق باشند.
2. در صورت شکست، log همان job را بخوان، علت را اصلاح کن و دوباره CI بگیر.
3. تست کامل را با شمارش واقعی و هشدارهای دقیق ثبت کن.
4. بررسی امنیتی API و تمام routeها: احراز هویت production، 401/422/403/409/502/503، عدم افشای secrets و عدم side-effect معاملاتی.
5. تکمیل قراردادهای immutable برای artifact، preregistration، market snapshot و context evidence؛ بازبینی replay و تغییرناپذیری.
6. اجرای ممیزی leakage، look-ahead، survivorship، selection bias، overfit، regime drift، وابستگی زمانی، هزینه‌ها و assumptions اجرایی.
7. provider واقعی فقط پس از تعیین vendor، مجوز استفاده، شناسه dataset و اعتبارنامهٔ مستقل؛ تا آن زمان feed خاموش بماند.
8. جداسازی فیزیکی GitHub: ساخت مخزن مستقل AUTONOMOUS و انتقال فقط فایل‌های همین پروژه همراه با audit trail و اجرای CI مجدد. اتصال GitHub فعلی ابزار ساخت repository جدید ارائه نمی‌دهد؛ بنابراین این گام هنوز قابل اجرا از همین اتصال نیست.
9. متخصصان بیرونی AI و زیرساخت محاسباتی فقط پس از تعریف قرارداد، مجوزها، امنیت، budget و approval جداگانه.
10. Workspace کامل و staging فقط پس از جداسازی مخزن، ممیزی امنیتی و اجازهٔ صریح؛ live trading و promotion همچنان ممنوع.

## موانع قطعی و مرزهای ایمنی
- هیچ داده یا قیمت مصنوعی برای تکمیل feed ساخته نشود؛ نبود داده یعنی WAIT/NO_DATA.
- هیچ روش یا خروجی پژوهشی صرفاً به‌دلیل وجود کد، اثبات‌شده یا سودآور معرفی نشود.
- نقش‌های فعلی specialist عمدتاً rule-based هستند؛ به‌عنوان agentهای مستقل AI معرفی نشوند.
- تنظیم provider و license reference، اثبات مستقل قرارداد یا اصالت vendor نیست.
- هیچ دسترسی، تغییر کد، تنظیمات، داده یا سرویس در ELIA QUANT، ELIA98 یا YK65 انجام نشود.
- Merge، Deploy، broker، order routing، live signals و real-money execution بدون مجوز جداگانه ممنوع‌اند.

## تعریف تکمیل
پروژه تا زمان ایجاد مخزن مستقل، اتصال providerهای دارای مجوز، شواهد قابل بازتولید، متخصصان و ابزارهای واقعی، Workspace کامل، CI سبز روی مخزن مستقل، ممیزی علمی/امنیتی مستقل و readiness مستند، تکمیل‌شده محسوب نمی‌شود.
