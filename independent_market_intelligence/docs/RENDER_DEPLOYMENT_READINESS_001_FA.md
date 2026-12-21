# ممیزی آمادگی استقرار مستقل روی Render — IMI-RENDER-READINESS-001

تاریخ ممیزی: 2026-12-21  
مخزن: `yahea365/forex-signal-app`  
شاخه: `independent-market-intelligence/bootstrap`  
PR: #15 — Draft  
دامنه: فقط `independent_market_intelligence/`

## نتیجه

ورودی‌های build و start از روی فایل‌های واقعی مخزن استخراج شدند. این ممیزی هیچ سرویس Render ایجاد نکرده و هیچ deploy، merge، تغییر Railway، اتصال داده، اتصال متخصص بیرونی، اتصال کارگزار یا معامله‌ای انجام نداده است. ایجاد سرویس و اجرای deploy به تأیید جداگانه نیاز دارد.

## ورودی‌های قطعی برنامه

- Render root directory: `independent_market_intelligence`
- Runtime: Python
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health endpoint واقعی کد: `GET /health`
- Health response ثابت فعلی: `status=ok`, `mode=shadow_research`, `trading=DISABLED`, `market_data_provider=NOT_CONFIGURED`
- API مستندشده برای آمادگی عملیاتی: `GET /api/operations/readiness` و نیازمند Bearer token است.
- وابستگی‌ها از `independent_market_intelligence/requirements.txt` خوانده می‌شوند.
- نقطه ورود واقعی `independent_market_intelligence/app/main.py` است؛ بنابراین دستور `uvicorn main:app` که در README ریشه مخزن برای برنامه دیگری آمده، برای این سرویس مستقل اشتباه است.

## ملاحظات حیاتی پیش از ایجاد سرویس

1. **ماندگاری SQLite:** کد فعلی پایگاه‌های SQLite را در `BASE/data/` می‌سازد؛ `BASE` پوشه `independent_market_intelligence` است. دیسک پایدار Render باید دقیقاً روی مسیر runtime متناظر با `independent_market_intelligence/data` متصل شود. بدون این دیسک، داده‌های پژوهشی پس از جایگزینی instance/deploy قابل اتکا نیستند. مسیر mount نهایی باید با یک بررسی runtime تأیید شود؛ در این مرحله حدس زده نشده است.
2. **توکن API:** در حالت production، `IMI_API_TOKEN` باید پیش از ارائه دسترسی به endpointهای محافظت‌شده به‌صورت secret در Render تنظیم شود. مقدار آن در Git یا این سند قرار نمی‌گیرد.
3. **Scheduler:** چرخه عمر برنامه، ممیزی شبانه را هنگام startup راه‌اندازی می‌کند. پیش از مقیاس‌دهی بیش از یک instance باید از اجرای تکراری scheduler و نوشتن هم‌زمان SQLite جلوگیری شود؛ معماری فعلی برای چند instance تأیید نشده است.
4. **داده و هزینه:** هیچ منبع داده یا NEWS/MACRO دارای مجوز و credential در تنظیمات نمونه فعال نیست؛ provider باید fail-closed باقی بماند. هیچ منبعی در این مرحله تنظیم یا جعل نمی‌شود.
5. **قیمت:** قیمت نهایی سرویس Frankfurt، هزینه دیسک پایدار و محدودیت‌های پلن باید پیش از ایجاد resource در داشبورد Render بررسی شود. سقف بودجه VPS ثبت‌شده کاربر حداکثر ۵ دلار در ماه است؛ تا وقتی هزینه کل با این سقف تطبیق داده نشده، ایجاد resource مجاز نیست.
6. **جداسازی:** سرویس احتمالی باید فقط از همین repository/branch و root directory استفاده کند و هیچ متغیر، volume، database، secret یا سرویس ELIA QUANT/ELIA98/YK65 را مصرف نکند.

## چک‌لیست پس از مجوز صریح استقرار

- [ ] تأیید هزینه ماهانه کل (web service + persistent disk) در سقف مجاز
- [ ] ایجاد سرویس مستقل در Frankfurt از شاخه `independent-market-intelligence/bootstrap`
- [ ] تنظیم root directory و build/start command بالا
- [ ] تنظیم secret مستقل `IMI_API_TOKEN` بدون ثبت مقدار در مخزن
- [ ] اتصال دیسک پایدار به مسیر واقعی `BASE/data` و آزمون نوشتن/خواندن پس از restart
- [ ] تأیید deploy با وضعیت نهایی موفق
- [ ] آزمون `GET /health` و بررسی پاسخ `trading=DISABLED`
- [ ] آزمون endpoint محافظت‌شده با token و رد درخواست بدون token
- [ ] بررسی readiness و تأیید اینکه providerها NOT_CONFIGURED/blocked باقی مانده‌اند
- [ ] تأیید نبود هرگونه اتصال broker، order routing یا اجرای معامله

## وضعیت CI مبنا

آخرین commit مبنای بررسی‌شده: `104c950e18ffb1fc74dba5e2c782d30dc2ff257b`.  
GitHub Actions push run `50670419584` برای workflow مستقل در وضعیت completed/success ثبت شده است. این نتیجه فقط CI کد/بسته‌بندی است و جایگزین deploy، تست runtime روی Render یا تأیید علمی نیست.

## مانع فعلی و تصمیم

**BLOCKED — منتظر مجوز جداگانه ایجاد سرویس/deploy و تأیید قیمت کل به‌همراه مسیر دیسک پایدار.**  
تا رفع این مانع، هیچ resource یا deployment جدیدی ایجاد نشود. پروژه در وضعیت Shadow Research Only باقی می‌ماند.
