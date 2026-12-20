# پیاده‌سازی ارزیابی Walk-Forward — IMI-WF-005

- شناسه: `IMI-WF-005`
- نسخه: `1.0.0`
- تاریخ: `2026-12-20`
- وضعیت: `IMPLEMENTED_UNVALIDATED`
- شاخه: `independent-market-intelligence/bootstrap`

## ۱. دامنه

این مرحله فقط تقسیم‌بندی زمانی داده‌های پژوهشی را می‌سازد. هیچ مدل یا روشی را fit نمی‌کند، هیچ metric عملکردی تولید نمی‌کند و هیچ مجوز علمی، سیگنال یا معامله‌ای صادر نمی‌کند.

## ۲. کد و API

- پیاده‌سازی: `app/research/walk_forward.py`
- آزمون‌ها: `tests/test_walk_forward.py`
- API: `GET /api/research/outcomes/walk-forward`
- مسیر API نیازمند همان احراز هویت Outcome API است.
- ورودی‌ها: `n_splits`، `min_train_size`، `test_size` و `embargo_seconds`.
- API از دفتر immutable برای خواندن candidateها و outcomeهای ثبت‌شده استفاده می‌کند و پیش از ساخت fold سلامت hash-chain را بررسی می‌کند.

## ۳. قرارداد تقسیم‌بندی

1. زمان تصمیم هر candidate باید ISO-8601 و timezone-aware باشد.
2. شناسهٔ candidateها باید یکتا باشد.
3. هر feature provenance موجود با قرارداد point-in-time بررسی می‌شود؛ زمان دسترسی و revision باید حداکثر تا زمان تصمیم باشد. رویدادهای مشاهده‌شده نباید زمان رخداد پس از تصمیم داشته باشند، مگر آنکه صریحاً از نوع `KNOWN_FUTURE_EVENT` باشند و از قبل در دسترس بوده باشند.
4. زمان تصمیم‌ها مرتب می‌شود و foldها به‌صورت expanding و فقط رو به جلو ساخته می‌شوند.
5. candidateهای آزمون بر مبنای بلوک‌های متوالی timestamp تصمیم انتخاب می‌شوند؛ هیچ shuffle تصادفی انجام نمی‌شود.
6. candidate فقط زمانی وارد train می‌شود که outcome آن `RESOLVED` باشد و زمان پایان برچسب آن **قبل از** شروع test باشد.
7. برچسب‌هایی که در شروع test یا پس از آن پایان می‌یابند، purge می‌شوند.
8. embargo به‌صورت فاصلهٔ زمانی قبل از شروع test اعمال می‌شود و candidateهای نزدیک به مرز را از train کنار می‌گذارد.
9. candidateهای بدون outcome حل‌شده از train حذف می‌شوند، اما از ledger حذف نمی‌شوند و می‌توانند در test باقی بمانند.

## ۴. معنای خروجی

وضعیت خروجی `SPLITS_BUILT_NOT_PERFORMANCE_EVALUATED` است. این خروجی فقط شناسه‌های train/test و موارد کنارگذاشته‌شده را ارائه می‌کند. API صریحاً `performance_evaluation=NOT_PERFORMED`، `automatic_promotion=DISABLED` و `signal_emission=DISABLED` برمی‌گرداند.

این نسخه هنوز evaluator مخصوص foldها، metricهای تفکیک‌شدهٔ چهار خانواده، تحلیل چندنمادی/چندافقی، confidence intervalهای وابسته به fold، nested walk-forward برای انتخاب hyperparameter و multiple-testing correction را پیاده‌سازی نمی‌کند. هیچ نتیجهٔ performance نباید از صرف ساخت foldها استنتاج شود.

## ۵. آزمون و CI

- CI شمارهٔ `1915` برای commit `3535fb8f39b091e3a9d29e8aeab98b86116e56ac` موفق شد.
- `557 passed` و یک هشدار pytest.
- ساخت بستهٔ منبع موفق.
- هشدار pytest مربوط به deprecation استفاده از httpx در Starlette TestClient است؛ هشدارهای Node.js نیز در actionهای CI دیده شدند و شکست محسوب نشدند.

## ۶. کارهای بعدی

1. افزودن گزارش صریح unresolved/pending در هر fold و شمارش train/test به تفکیک family.
2. افزودن آزمون مرز زمانی برای برچسبی که دقیقاً در test_start پایان می‌یابد.
3. بررسی وابستگی‌های متقاطع بین نمادها و خانواده‌ها و تعریف واحد مستقل نمونه‌گیری؛ تعداد candidateها معادل تعداد مشاهدات مستقل نیست.
4. پیاده‌سازی fold evaluator فقط پس از تثبیت معیارها و قراردادهای outcome.
5. اجرای OOS با baseline از پیش ثبت‌شده، هزینه‌های کامل، عدم‌قطعیت و کنترل multiple testing.
6. بازبینی مستقل و انسانی پیش از هر تغییر وضعیت علمی.

## ۷. محدودیت‌های غیرقابل‌مذاکره

- وضعیت علمی تمام خروجی‌ها `RESEARCH_ONLY` باقی می‌ماند.
- هیچ ارتقای خودکار یا operational promotion وجود ندارد.
- پروژه از ELIA QUANT، ELIA98 و YK65 مستقل می‌ماند.
- PR شمارهٔ 15 باز و Draft می‌ماند؛ merge و deployment انجام نمی‌شود.
