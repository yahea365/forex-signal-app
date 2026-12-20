# IMI — ممیزی تأیید feed در Chief Decision Engineer (گام ۱۵)

- تاریخ: ۲۰۲۶-۱۲-۲۰
- مخزن: yahea365/forex-signal-app
- شاخه: independent-market-intelligence/bootstrap
- PR #15: Draft / باز / ادغام‌نشده
- commit کد: 3721badf14c1fde8c5ec92da3a53b6290a5e9ec9
- commit تست: 55ce58dbbf1b4f9e6e5870c37649e5c925d28a05

## نقص
در arbitrate، شرط all(_asof_valid(...)) برای فهرست خالی به‌طور پیش‌فرض True است. بنابراین caller با news_feed_verified=True یا macro_feed_verified=True و لیست خالی، می‌توانست context را به‌عنوان as-of valid ثبت کند؛ در اخبار، این حتی event_context=NO_EVENT می‌ساخت. همچنین truthy غیر Boolean مانند 1 یا "yes" به‌عنوان attestation پذیرفته می‌شد.

## اصلاح
- فقط attestation دقیقاً True پذیرفته می‌شود.
- feed خالی در news و macro دیگر valid نمی‌شود؛ context به UNKNOWN و غیرمعتبر باقی می‌ماند.
- فقط لیست‌های معتبر و غیرخالی که تمام رکوردهایشان از نظر as-of بررسی شده‌اند می‌توانند از این بررسی عبور کنند.
- تست‌های regression برای empty lists و truthy non-Boolean flags اضافه شد.
- این API همچنان caller-supplied preview evidence را independently attest نمی‌کند؛ هیچ تضمین منبع/مجوز vendor یا coverage interval جایگزین نشده است.

## CI
GitHub workflow runs برای commit تست 55ce58dbbf1b4f9e6e5870c37649e5c925d28a05 برگشت خالی داد. تست‌ها PASS اعلام نمی‌شوند و اجرای محلی در این اتصال در دسترس نبود.

## ایمنی
- Shadow Research Only؛ هیچ سیگنال عملیاتی، سفارش، بروکر یا معامله‌ای فعال نشد.
- PR #15 Draft/ادغام‌نشده؛ بدون deployment.
- ELIA QUANT، ELIA98 و YK65 دست‌نخورده‌اند.
