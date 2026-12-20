# گزارش توقف خودکار — IMI-AUTONOMOUS-STOP-LOG-003

**تاریخ:** ۲۰۲۶-۱۲-۲۰  
**وضعیت:** متوقف‌شده تا اجرای CI پس از اصلاحات اخیر  
**دامنه:** فقط شاخه `independent-market-intelligence/bootstrap`

## کارهای ثبت‌شده

1. آخرین اجرای پایهٔ تأییدشدهٔ CI، run شمارهٔ ۲۰۱۳ (شناسهٔ `50645116578`) روی commit `95b28f6c9c14557cbf033b12b3ff0f6b200e130e`: **۶۳۶ تست موفق، صفر شکست، یک هشدار**؛ هر دو job آزمون و بسته‌بندی موفق بودند.
2. ممیزی کالیبراسیون احتمال سود خالص در `app/research/probability_calibration.py` پیاده‌سازی شد: Brier، Brier Skill، Log Loss، ECE، Maximum Calibration Error و reliability bins.
3. اتصال فقط‌خواندنی به Outcome Ledger اضافه شد؛ پیش‌بینی‌های منجمدشده با outcome خالص بعدی پیوند می‌خورند و گزارش بر اساس مدل/نسخه/خانواده/جفت‌ارز/سشن تفکیک می‌شود.
4. مسیر احراز هویت‌شدهٔ `GET /api/research/outcomes/calibration` اضافه شد.
5. قرارداد ثبت forecast شامل probability، model_id، model_version، target=NET_PROFIT و generated_at پیش از decision_time اعتبارسنجی می‌شود. هیچ probability از امتیاز heuristic اختراع یا استخراج نمی‌شود.
6. آزمون‌های ماژول، دفتر ثبت و API افزوده شدند.
7. سیاست توقف ماشین اختراع در روزهای ۲۴، ۲۵ و ۲۶ دسامبر و اول ژانویه سخت‌گیرانه شد؛ `IMI_INVENTOR_FORCE_ENABLED` دیگر نمی‌تواند توقف تعطیلات را دور بزند. مشاهدهٔ بازار و ممیزی شبانه همچنان مجازند.
8. سند `IMI_PROBABILITY_CALIBRATION_001_FA.md` و الحاقیهٔ نقشه‌راه مادر به‌روزرسانی شد.

## Commits مرتبط

- `d84e131b48388a1559c653e6d5cf2666f280adb3` — ماژول کالیبراسیون
- `95c3318273e13e3cfb0ea627fb05ef4e5642d65f` — آزمون‌های کالیبراسیون
- `648ec0b3fd39e4f6f72a956d701422ad1c4d685b` — اتصال به دفتر immutable
- `62d9502240f7c3645785fd683b0afba3f79c4728` — API ممیزی
- `62963aa30e10e901c574afd2d2eb9c0e450566e4` — آزمون اتصال دفتر
- `9407cd6bed0ad9d1e8cc3139d25d138f43718893` — اعتبارسنجی forecast در ثبت کاندیدا
- `1ee7cc8d8b6a50a43b87904472e89c5ac47a7671` — آزمون قرارداد زمان/هویت مدل
- `12fcb31aa7c69d3da253930730fd64b6776c5ef7` — سند کالیبراسیون
- `2aabb09d1ad2e86fd5ceaff2f2583fdc7f59f193` — الحاقیهٔ نقشه‌راه
- `618e47e581370c31ee162f214defa09cbfb6feda` — اصلاح SyntaxError در import آزمون
- `a09e7311d7059188fb8198abfad1fc9a895513c8` — توقف غیرقابل‌دورزدن اختراع در تعطیلات
- `f7438a70f1dfb70c987f448848dce6ed93c4f5aa` — آزمون توقف تعطیلات

## مانع

اجرای CI شمارهٔ ۲۰۲۳، run ID `50645808455` روی commit `2aabb09d1ad2e86fd5ceaff2f2583fdc7f59f193` در مرحلهٔ `compileall` شکست خورد؛ علت دقیق SyntaxError در خط ۵ فایل `tests/test_probability_calibration.py` بود: newlineهای import به‌صورت backslash+n ثبت شده بودند. این خطا در commit `618e47e581370c31ee162f214defa09cbfb6feda` اصلاح شد.

پس از این اصلاح و تغییرات بعدی، GitHub Actions run جدیدی برای commit نهایی در دسترس نبود. بنابراین آزمون کامل نسخهٔ فعلی **تأیید نشده است** و نباید ادعای سبز بودن CI کرد.

## اقدام لازم برای ادامه

- اجرای CI روی HEAD فعلی شاخه و رفع تمام خطاها بدون حذف/تضعیف آزمون.
- سپس بررسی یکپارچگی API کالیبراسیون و آزمون تقویم تعطیلات در همان run.
- تا تأیید CI، probability calibration همچنان NOT_CERTIFIED، ارتقای مدل FORBIDDEN و سیگنال/معامله DISABLED باقی می‌ماند.

## ایمنی و عدم اقدام

هیچ merge، deployment، اتصال بروکر، فعال‌سازی معامله، ارتقای مدل یا تغییر در ELIA QUANT / ELIA98 / YK65 انجام نشده است.
