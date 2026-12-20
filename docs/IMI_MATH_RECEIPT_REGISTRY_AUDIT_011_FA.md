# IMI — ممیزی ورودی دفتر رسیدهای ریاضی (گام ۱۱)

- تاریخ: ۲۰۲۶-۱۲-۲۰
- پروژه: Independent Market Intelligence — Autonomous Quantitative Research Lab
- شاخه: independent-market-intelligence/bootstrap
- PR: #15 Draft و ادغام‌نشده

## نقص و اصلاح
دفتر append-only رسیدهای verifier، SHA-256 مربوط به artifact را فقط از نظر طول می‌پذیرفت؛ digestهای غیر hex، حروف بزرگ و مقدار boolean می‌توانستند از اعتبارسنجی اولیه عبور کنند. همچنین اعتبارسنجی نوع verifier identity و canonical JSON رسید سخت‌گیرانه نبود.

اصلاح انجام‌شده:
- artifact digest باید دقیقاً ۶۴ رقم hex کوچک باشد.
- verifier_id و verifier_version باید رشته‌های غیرخالی باشند.
- رسید باید JSON canonical و بدون NaN یا Infinity باشد.
- تست regression برای digest غیر hex، uppercase، طول نامعتبر، boolean، NaN و verifier identity با نوع نامعتبر اضافه شد.

## Commitها
- کد: 26a0403753f84e06e727b54921ee26001d823fca
- تست: 78a7137aa27d5ab1ea9dda3409b2a3ee38a66562

## وضعیت تأیید
CI برای این commitها هنوز تأیید نشده است؛ تا دریافت نتیجه، تست‌ها PASS اعلام نمی‌شوند. این تغییر صرفاً اعتبارسنجی ورودی و حفاظت از دفتر است و به‌تنهایی صحت علمی، عملکرد بازار یا readiness عملیاتی را اثبات نمی‌کند.

## ایمنی و موانع
- پروژه Shadow Research Only؛ signal emission، broker، order routing و live trading خاموش و ممنوع است.
- هیچ merge یا deployment انجام نشد.
- ELIA QUANT، ELIA98 و YK65 خارج از دامنه و دست‌نخورده باقی ماندند.
- جداسازی مخزن مستقل، دادهٔ واقعی دارای مجوز، زیرساخت امن، متخصصان و بررسی علمی مستقل همچنان موانع خارجی‌اند.
