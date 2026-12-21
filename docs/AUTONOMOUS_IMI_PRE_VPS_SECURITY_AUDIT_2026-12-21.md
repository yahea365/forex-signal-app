# ممیزی امنیت وابستگی‌ها پیش از VPS — ۲۱ دسامبر ۲۰۲۶

## یافته

در اجرای GitHub Actions شماره 2689، job جدید dependency audit اجرا شد. `pip check` موفق بود، اما `pip-audit` برای وابستگی‌های نصب‌شده ۹ رکورد آسیب‌پذیری در دو بسته گزارش کرد:

- `pytest 8.4.2`: شناسه `PYSEC-2026-1845`؛ نسخه اصلاحی اعلام‌شده `9.0.3`.
- `cryptography 46.0.7`: شناسه‌های `PYSEC-2026-3552`, `PYSEC-2026-3553`, `PYSEC-2026-3554` و `GHSA-537c-gmf6-5ccf`؛ نسخه‌های اصلاحی اعلام‌شده در خروجی ممیزی `48.0.1`, `49.0.0` و `50.0.0`.

این ۹ رکورد، ۹ بسته آسیب‌پذیر نیستند؛ یافته‌ها به دو بسته مربوط‌اند و برخی advisoryها در خروجی تکرار شده‌اند.

## اصلاح اعمال‌شده

- `independent_market_intelligence/requirements.txt`: قید pytest به `pytest>=9.0.3,<10` و cryptography به `cryptography>=50.0.0,<51.0.0` ارتقا یافت.
- `independent_market_intelligence/requirements-runtime.txt`: قید cryptography به `cryptography>=50.0.0,<51.0.0` ارتقا یافت.
- source-package به هر دو job `test` و `dependency-audit` وابسته است؛ در نتیجه با شکست ممیزی، بسته توزیع ساخته/منتشر نمی‌شود.

## اعتبارسنجی موردنیاز

اجرای کامل مجدد باید روی commitهای اصلاح وابستگی انجام شود و این موارد را ثابت کند:
1. نصب وابستگی‌ها و `pip check` موفق.
2. `pip-audit` بدون یافته برای وابستگی‌های پروژه.
3. کل pytest، compileall و بررسی syntax داشبورد موفق.
4. Compose validation، runtime image build و hardened container smoke test موفق.
5. source archive فقط پس از موفقیت همه gateهای CI ساخته شود.

تا مشاهده اجرای سبز، یافته امنیتی را «اصلاح‌شده ولی هنوز بازآزمایی‌نشده» می‌دانیم. هیچ استثنا یا ignore برای advisoryها اضافه نشده است.
