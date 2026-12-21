# رجیستری رسیدهای کالیبراسیون OOS — ۰۰۱

- شناسه: IMI-CALIBRATION-RECEIPT-REGISTRY-001
- وضعیت: پیاده‌سازی آفلاین و آزمون‌شده؛ بدون گواهی کالیبراسیون یا ارتقای مدل

## قابلیت اضافه‌شده

ماژول `app/research/calibration_receipt_registry.py` یک دفتر SQLite append-only برای ثبت و بازپخش گزارش‌های توصیفی کالیبراسیون احتمال ایجاد می‌کند. این دفتر فقط گزارش‌هایی را ثبت می‌کند که از حداقل نمونهٔ evaluator موجود عبور کرده باشند؛ نمونه ناکافی رسید نمی‌گیرد.

هر رسید به این مشخصات مقید است:
- family، symbol، session؛
- model_id و model_version؛
- preregistration_id و holdout_id؛
- SHA-256 مجموعه‌داده و SHA-256 ردیف‌های مشاهدات؛
- تمام مشاهدات OOS، گزارش Brier/log-loss/reliability و digest کل رسید.

استفاده مجدد از holdout با محتوای متفاوت رد می‌شود. ثبت تکراری همان محتوا idempotent است. read path، digestها را بررسی و گزارش را از مشاهدات ذخیره‌شده دوباره محاسبه می‌کند. triggerهای SQLite تغییر و حذف عادی را رد می‌کنند.

## مرزهای علمی

- وضعیت رسید `DESCRIPTIVE_OOS_RECEIPT_NOT_CERTIFIED` است.
- `calibration_status=NOT_CERTIFIED` حفظ می‌شود.
- بازبینی مستقل و replication دست‌نخورده همچنان لازم‌اند.
- این رجیستری اصالت vendor، صحت مجوز dataset، استقلال نمونه‌ها، trusted timestamp یا صحت برچسب‌های اقتصادی را مستقلاً اثبات نمی‌کند.
- ثبت رسید به‌معنی approval، model promotion، signal authorization یا trading نیست؛ همه این موارد بسته‌اند.

## آزمون‌ها

`tests/test_calibration_receipt_registry.py` ثبت و بازپخش، نمونه ناکافی، جلوگیری از استفاده مجدد از holdout، append-only و کشف tampering را می‌آزماید.
