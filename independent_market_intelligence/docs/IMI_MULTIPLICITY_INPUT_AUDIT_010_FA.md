# IMI — ممیزی و اصلاح کنترل ورودی multiplicity — 2026-12-20

## تغییرات کد
- مسیر مستقل: `independent-market-intelligence/bootstrap`
- اصلاح `app/research/multiple_testing.py`:
  - تابع `adjust_pvalues` دیگر ورودی tuple، رشته عددی، boolean، None، NaN، infinity یا مقدار خارج از بازه [0,1] را با تبدیل خودکار نمی‌پذیرد.
  - ورودی روش correction باید رشته معتبر باشد؛ نوع نامعتبر به ValueError کنترل‌شده تبدیل می‌شود، نه AttributeError.
  - قرارداد fail-closed حفظ شده است.
- تست‌های منفی جدید در `tests/test_multiple_testing.py`:
  - ورودی‌های نامعتبر احتمالاتی؛
  - نوع collection و method؛
  - Boolean p-value در خانوادهٔ preregistered.
- Commit کد: `63c8274ff79776fa389eeaf8b9974c6919e2a818`
- Commit تست: `21cdffd4079c1aec8544aba8584484a0b1973338`

## بررسی اتصال علمی موجود
- Multiplicity API مقدار p را از assessment علمی ثبت‌شده و سمت سرور استخراج می‌کند، نه از درخواست خام کاربر.
- Complete-family assessment، عضویت family، digest، primary evidence و p-value محاسبه‌شده را به preregistration و evaluator متصل می‌کند.
- در نبود assessment کامل یا در صورت اختلاف provenance، مسیر fail-closed است.
- Gate ریاضی فقط theorem allowlisted را می‌پذیرد؛ verifier عمومی نیست.
- ارزیابی، research screen است و promotion/signal emission همچنان ممنوع است.

## CI و وضعیت تأیید
- برای commit جدید، workflow و combined status هنوز نتیجه‌ای برنگردانده‌اند؛ CI سبز ادعا نمی‌شود.
- پس از اجرای workflow باید pytest، compileall، dashboard JS و source-package هر دو job بازبینی شوند.
- تست محلی در این اتصال/چرخه اجرا نشده است؛ فقط تست‌های CI قابل استنادند.

## موانع باقیمانده
- جداسازی فیزیکی به مخزن مستقل و انتقال provenance.
- provider واقعی و مجوز dataset؛ هیچ feed/credential وصل نشده.
- holdout مستقل و بازبینی علمی/امنیتی خارج از تیم.
- هزینه‌های اجرایی و slippage/swap واقعی با شواهد provider/broker.
- DNS/IP pinning و outbound firewall در زیرساخت.
- external AI specialistها و calibration registry.
- زیرساخت مستقل، budget و approval.

## مرزهای اجرا
- هیچ Merge، Deployment، broker connection، order، معامله یا live signal انجام نشده.
- هیچ تغییری در ELIA QUANT، ELIA98 یا YK65 انجام نشده.
- دادهٔ مصنوعی برای ادعای عملکرد ممنوع؛ پروژه Shadow Research Only.
