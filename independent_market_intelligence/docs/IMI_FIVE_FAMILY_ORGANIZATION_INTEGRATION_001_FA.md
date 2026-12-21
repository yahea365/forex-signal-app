# تکمیل یکپارچگی خانواده پنجم سازمان IMI — ۲۱ دسامبر ۲۰۲۶

**شناسه سازمان:** `IMI-FIVE-FAMILY-ORGANIZATION-001`  
**شاخه:** `independent-market-intelligence/bootstrap`  
**PR:** #15 — Open / Draft / Unmerged  
**حالت:** `SHADOW_RESEARCH_ONLY`

## نتیجه

خانواده پنجم «هوش مصنوعی مستقل» با شناسه `FAMILY-INDEPENDENT-AI-001` اکنون در manifest سازمانی و فهرست خانواده‌های API ثبت می‌شود. چهار خانواده اصلی پژوهش یعنی SCALP، SWING، MULTI_DAY و FUTURE_TURNING_POINT دست‌نخورده باقی می‌مانند؛ خانواده پنجم یک خانواده مستقل تولید نامزد پژوهشی AI است، نه یک افق معاملاتی پنجم و نه جایگزین مدیران چهار خانواده اصلی.

خانواده AI چهار scope مستقل دارد: `AI-SCOPE-SCALP-001`، `AI-SCOPE-SWING-001`، `AI-SCOPE-MULTI-DAY-001` و `AI-SCOPE-TURNING-POINT-001`. هر candidate همچنان به snapshot/hash، مدل/provider، prompt، ابزارها، dependency graph و lineage خودش مقید است. چند persona یا مدل با داده/مدل پایه مشترک، استقلال آماری ایجاد نمی‌کند.

## تغییرات کد

- `build_organization_manifest()` اکنون پنج عضو سازمانی را نمایش می‌دهد و نوع خانواده پنجم را صریحاً `INDEPENDENT_AI_CANDIDATE_FAMILY` اعلام می‌کند.
- `build_family_team_manifest("INDEPENDENT_AI")` تیم و پنج نقش پژوهشی AI و چهار scope را برمی‌گرداند.
- `GET /api/research/organization/families` خانواده پنجم را همراه scopeها فهرست می‌کند؛ برای آن manager report یا risk/exit ledger چهار خانواده اصلی جعل نمی‌شود.
- endpointهای مستقل `/api/research/independent-ai/*` همچنان مالک candidate ledger و Chief shadow-review ledger هستند.
- وضعیت اتصال provider تا زمان allowlist اپراتور و آزمون اتصال واقعی `NOT_CONNECTED` می‌ماند.

## مرزهای اختیار

خانواده پنجم حق رأی اکثریت، veto، تأیید علمی نهایی، دور زدن پنج gate، انتشار سیگنال یا ارسال سفارش ندارد. پذیرش Chief فقط `ACCEPT_SHADOW` است و به معنی تأیید علمی یا معامله نیست. خانواده‌های اصلی، افق‌ها و دفترهای شواهدشان ادغام یا تضعیف نمی‌شوند.

## وضعیت تأیید

این تغییر صرفاً یکپارچگی ساختاری و قرارداد API را هدف می‌گیرد. تا اجرای کامل CI روی commit جدید، نتیجه آزمون کد جدید تأییدشده نیست. اعتبار علمی، کیفیت پیش‌بینی، دسترسی به داده بازار/اخبار و اتصال مدل‌های خارجی همچنان اثبات نشده‌اند.

هیچ merge، deployment، VPS provisioning، اتصال بروکر یا معامله‌ای انجام نشده است. ELIA QUANT، ELIA98 و YK65 خارج از دامنه و دست‌نخورده‌اند.
