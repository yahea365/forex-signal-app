# IMI — ممیزی دفتر شواهد متخصصان بیرونی (گام ۱۲)

- تاریخ: ۲۰۲۶-۱۲-۲۰
- مخزن: yahea365/forex-signal-app
- شاخه: independent-market-intelligence/bootstrap
- PR #15: Draft / باز / ادغام‌نشده

## مسئله
دفتر append-only شواهد متخصصان، قبلاً در append تنها اتصال request_sha256 را کنترل می‌کرد و به تنهایی ساختار کامل manifest، digest محتوا، قرارداد output و هم‌ترازی snapshot/family/horizon/evidence_refs را بررسی نمی‌کرد. API اعتبارسنجی بالادستی داشت، اما خود registry نیز باید در مرز persistence دفاع مستقل داشته باشد.

## اصلاح
- الزام کلیدهای دقیق قرارداد manifest و نسخهٔ ورودی.
- بررسی lowercase SHA-256 و محاسبهٔ مجدد request digest روی manifest canonical.
- بررسی snapshot ID/checksum.
- بررسی نسخه و نقش مجاز output.
- الزام تطابق request، snapshot، family، horizon و evidence references خروجی با manifest منجمد.
- جلوگیری از ثبت JSON غیر canonical یا شامل NaN/Infinity.
- افزودن تست‌های tampering و mismatch برای manifest/output و ورودی‌های نامعتبر.

## Commitها
- کد: 1bd26afcb1950d35cf695fbb8a03d888e83f146d
- تست: 84daf9d2beeab094624fc639dffd104775400e74

## وضعیت
CI برای این commitها هنوز نتیجه‌ای برنگردانده؛ تست‌ها PASS اعلام نمی‌شوند. این تغییر فقط integrity و contract enforcement در لایهٔ ثبت را تقویت می‌کند و مدل خارجی را به متخصص مستقل، اثبات علمی یا رأی تصمیم‌گیر تبدیل نمی‌کند.

## مرز ایمنی و موانع
- Shadow Research Only؛ signal emission، سفارش، بروکر و معامله فعال نیستند.
- بدون merge و deployment.
- پروژه‌های ELIA QUANT، ELIA98 و YK65 خارج از دامنه و دست‌نخورده‌اند.
- همچنان نیاز به provider مجاز و پیکربندی امن، دادهٔ دارای مجوز، holdout مستقل و ممیزی علمی مستقل وجود دارد.
