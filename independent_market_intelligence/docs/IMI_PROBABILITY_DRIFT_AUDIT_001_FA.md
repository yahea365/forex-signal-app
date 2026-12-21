# ممیزی تغییر توزیع و افت کالیبراسیون — ۰۰۱

- شناسه: IMI-PROBABILITY-DRIFT-AUDIT-001
- ماژول: `app/research/probability_drift.py`
- وضعیت: پیاده‌سازی آفلاین؛ فقط تشخیص توصیفی و غربال هشدار
- اجرای خودکار، اتصال به feed یا promotion: غیرفعال

## قرارداد ورودی

دو پنجرهٔ OOS مستقل و زمانیِ متوالی برای همان `model_id/model_version` لازم است:
- هر پنجره حداقل ۲۰۰ مشاهده، هر دو کلاس outcome و حداقل ۲۰ خوشهٔ تاریخ مستقل داشته باشد.
- شناسهٔ candidate در دو پنجره تکرار نشود.
- آخرین outcome مشاهده‌شده در baseline باید پیش از اولین prediction در پنجرهٔ جاری باشد.
- هر observation باید probability، label خالص پس از spread/commission/slippage/swap و timestampهای تولید پیش‌بینی/مشاهدهٔ outcome را داشته باشد.
- اجرای ارزیابی باید با `preregistration_id` ثبت‌شده همراه باشد؛ این ماژول وجود خارجی یا اصالت preregistration را به‌تنهایی احراز نمی‌کند.

## شاخص‌ها

- PSI توزیع probability پیش‌بینی‌شده با binهای ثابت؛
- تغییر Brier score؛
- تغییر observed net win rate؛
- تغییر Expected Calibration Error.

Thresholdها ورودی صریح و قابل نسخه‌بندی‌اند. پیش‌فرض PSI=0.20، افزایش Brier=0.05 و تغییر مطلق نرخ outcome=0.10 صرفاً screening heuristic هستند؛ آزمون آماری یا اثبات drift محسوب نمی‌شوند. عبور از هر آستانه فقط `DRIFT_REVIEW_REQUIRED` می‌سازد.

## مرزهای علمی و عملیاتی

هیچ calibrator fit یا اصلاح نمی‌شود؛ هیچ retraining، rollback، promotion، signal authorization یا معامله‌ای انجام نمی‌شود. نتیجه `NO_CONFIGURED_REVIEW_THRESHOLD_EXCEEDED` نیز به معنی نبود drift نیست؛ فقط یعنی شاخص‌های فعلی از thresholdهای انتخابی عبور نکرده‌اند. وابستگی زمانی و overlap معاملات می‌تواند effective sample size را کمتر از شمارش ردیف‌ها کند.

برای تفسیر علمی، منبع داده، license، holdout و reviewer مستقل باید جداگانه بررسی شوند.
