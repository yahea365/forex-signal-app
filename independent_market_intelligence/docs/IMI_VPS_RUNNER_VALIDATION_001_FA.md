# اعتبارسنجی Runner اختصاصی VPS برای IMI

**شناسه:** IMI-VPS-RUNNER-VALIDATION-001  
**تاریخ:** 2026-12-23  
**شاخه:** `independent-market-intelligence/bootstrap`  
**وضعیت:** WORKFLOW ADDED / VPS EXECUTION NOT YET VERIFIED

## هدف
این workflow اجرای همان مجموعه آزمون IMI را روی Runner اختصاصی VPS فراهم می‌کند تا نتیجهٔ محیط GitHub-hosted با نتیجهٔ ماشین مقصد اشتباه گرفته نشود.

## محدوده و کنترل امنیتی
- فقط `workflow_dispatch`؛ هیچ اجرا روی pull_request یا push انجام نمی‌شود.
- فقط روی شاخهٔ دقیق `independent-market-intelligence/bootstrap` اجرا می‌شود.
- Runner باید labelهای `self-hosted`, `Linux`, `X64` را داشته باشد.
- مجوز GitHub Actions حداقلی و فقط `contents: read` است.
- هیچ secret، API key، توکن provider، اعتبارنامهٔ broker یا دادهٔ خصوصی به job تزریق نمی‌شود.
- workflow فقط checkout، نصب وابستگی‌های Python، compileall، بررسی syntax داشبورد و pytest را اجرا می‌کند؛ هیچ deploy، تغییر سرویس، ساخت/ارسال سفارش یا معامله‌ای انجام نمی‌دهد.
- گزارش JUnit به‌عنوان artifact با retention هفت‌روزه ذخیره می‌شود.

## اجرای کنترل‌شده
در GitHub:
1. مخزن `yahea365/forex-signal-app` را باز کن.
2. به Actions برو و workflow با نام **IMI VPS self-hosted runner validation** را انتخاب کن.
3. Run workflow را انتخاب کن و شاخهٔ `independent-market-intelligence/bootstrap` را مشخص کن.
4. نتیجهٔ job با نام `validate-on-vps` و artifact گزارش آزمون را بررسی کن.

## معیار پذیرش
- job باید صراحتاً روی Runner خودمیزبان با labelهای تعیین‌شده اجرا شده باشد.
- نصب وابستگی‌ها، `pip check`، compileall، بررسی JS و کل pytest باید موفق شوند.
- فقط در صورت مشاهدهٔ job موفق روی Runner اختصاصی می‌توان گفت آزمون VPS انجام شده است. موفقیت `ubuntu-latest` جایگزین این مدرک نیست.

## وضعیت هنگام ثبت
آخرین CI عمومی پیش از افزودن این workflow روی commit `26f0f625d4504cd4636347e617ac7bff5f0adba4` هر سه job را با موفقیت گذرانده بود؛ هر سه روی `ubuntu-latest` بودند. workflow خودمیزبان اکنون به شاخه افزوده شده، اما تا اجرای واقعی job وضعیت آن `NOT_YET_VERIFIED` است.

## مرزهای عملیاتی
حالت سامانه `SHADOW_RESEARCH_ONLY` باقی می‌ماند. این workflow هیچ مجوزی برای اتصال provider، فعال‌سازی scheduler دائمی، ارسال سیگنال به بیرون، merge، deploy یا معامله ایجاد نمی‌کند.
