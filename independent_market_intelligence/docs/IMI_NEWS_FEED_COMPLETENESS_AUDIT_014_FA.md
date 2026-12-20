# IMI — ممیزی ادعای کامل بودن تقویم اخبار (گام ۱۴)

- تاریخ: ۲۰۲۶-۱۲-۲۰
- مخزن: yahea365/forex-signal-app
- شاخه: independent-market-intelligence/bootstrap
- PR #15: Draft / باز / ادغام‌نشده
- commit کد: 57076633698bc7a49cb13f489f2612a828a293ee
- commit تست: f054fc2f117edcb818fe897ba880bf9897740361

## نقص
اعتبارسنج خبر قبلاً از bool(feed_complete) استفاده می‌کرد؛ بنابراین مقدارهای truthy غیر Boolean مانند 1 یا "yes" می‌توانستند feed را complete نشان دهند. همچنین فهرست خالی، با complete=True و provenance پر، بدون هیچ خطایی به VALID_ASOF_COMPLETE تبدیل می‌شد. این خروجی قادر نبود وجود پوشش واقعی تقویم را اثبات کند و ممکن بود وضعیت نبود رویداد را به‌اشتباه دادهٔ معتبر جلوه دهد.

## اصلاح
- فقط مقدار دقیق Boolean True برای ادعای completeness پذیرفته می‌شود.
- feed خالی همیشه INCOMPLETE_OR_INVALID است و خطای empty_feed_cannot_prove_calendar_coverage ثبت می‌کند؛ برای تأیید پوشش خالی آینده، قرارداد جداگانهٔ coverage interval و اثبات منبع لازم است.
- تست‌های regression برای truthy/non-boolean inputs و empty feed افزوده شد.
- این اعتبارسنجی همچنان داده و provenance را بررسی می‌کند؛ vendor authenticity را مستقلاً اثبات نمی‌کند.

## اعتبار CI
درخواست workflow runs برای commit تست f054fc2f117edcb818fe897ba880bf9897740361 نتیجهٔ خالی داد. تست‌ها PASS اعلام نمی‌شوند و اجرای محلی در این اتصال در دسترس نبود.

## ایمنی / دامنه
- فقط کد و تست همین پروژه تغییر کرد.
- Shadow Research Only؛ هیچ سیگنال عملیاتی، سفارش، بروکر یا معامله فعال نشد.
- PR #15 Draft و ادغام‌نشده است؛ هیچ deployment انجام نشد.
- ELIA QUANT، ELIA98 و YK65 دست‌نخورده‌اند.
- feedهای واقعی، مجوز vendor، holdout مستقل و ممیزی علمی بیرونی همچنان نیازمند فراهم‌سازی جداگانه‌اند.
