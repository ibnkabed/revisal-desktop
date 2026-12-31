<div dir="rtl" align="right">

<p align="center"><img src="docs/icon.png" width="120" alt="أيقونة Revisal Desktop"></p>

<h1 align="center">Revisal Desktop — راجع القدرات والتحصيلي ومنهجك من كمبيوترك</h1>

**Revisal Desktop** برنامج صغير لأجهزة Windows وMac، يختبرك في القدرات والتحصيلي من بنكين كاملين بلا إنترنت، وفي أي منهج بأسئلة من كتابك أنت. مجاني ومفتوح المصدر. وصفحته مع برنامج المعلم: [School Desktop](https://school-desktop.pages.dev).

<p align="center"><a href="https://youtu.be/wEC-EpEI6pA"><img src="docs/demo.gif" width="760" alt="شاهد Revisal Desktop في دقيقة (على YouTube)"></a></p>

<p align="center">
  <a href="https://github.com/ibnkabed/revisal-desktop/releases/latest/download/Revisal-Desktop.exe"><img src="https://img.shields.io/badge/Windows-Revisal%20Desktop-12805d?style=for-the-badge" alt="Revisal Desktop, Windows"></a>
  &nbsp;
  <a href="https://github.com/ibnkabed/revisal-desktop/releases/latest/download/Revisal-Desktop-Mac.dmg"><img src="https://img.shields.io/badge/Mac-Revisal%20Desktop-111111?style=for-the-badge&logo=apple&logoColor=white" alt="Revisal Desktop, Mac"></a>
</p>

> **على الجوال؟** تطبيق [Revisal](https://downloadal.pages.dev/#revisal) لأجهزة iPhone وAndroid يراجع معك المحتوى نفسه، وكل منهما يعمل وحده.

## ماذا يفعل

![Revisal Desktop: القدرات، وسؤال مع شرحه، والمنهج](docs/screens.png)

- **القدرات:** 4007 أسئلة في اللفظي والكمي، ومعها أشكالها.
- **التحصيلي:** 2004 أسئلة في الرياضيات والفيزياء والكيمياء والأحياء.
- **بلا إنترنت ولا حساب:** البنكان داخل البرنامج. تختار من سؤال إلى 30، ولا يتكرر سؤال حتى تمر على البنك كله.
- **المنهج والملخصات:** أضف كتابك أو ملخصك (PDF) بأي حجم، وحدد صفحات الوحدة، فيكتب لك الذكاء الاصطناعي من سؤال إلى 10 من هذه الصفحات وحدها. ويقرأ الكتب المصوّرة أيضًا بمفتاح Gemini.
- **اشرح لي:** بعد إجابتك، يشرح لك الفكرة ولماذا كان اختيارك خطأ. ويُحفظ الشرح فلا يُطلب مرتين.
- **مهاراتي:** ترى قوتك وضعفك في كل مهارة، وتراجع الضعيف وحده بضغطة.
- **أعد أخطائي:** أسئلتك التي أخطأت فيها وحدها، بترتيب جديد لخياراتها.
- **من لوحة المفاتيح:** أجب بالأرقام من 1 إلى 4، وانتقل بمفتاح Enter.

## الذكاء الاصطناعي بمفتاحك المجاني

القدرات والتحصيلي لا يحتاجان إليه. أما أسئلة كتابك و«اشرح لي» فيكتبها مزوّد تختاره أنت، مثل Google Gemini، بمفتاح مجاني تلصقه مرة واحدة من الإعدادات. وإن ربطت مزوّدين راجع الثاني إجابات الأول.

## التشغيل

- **Windows 10 أو 11:** نزّل `Revisal-Desktop.exe` وافتحه، بلا تثبيت. إن ظهر تنبيه SmartScreen فاضغط «More info» ثم «Run anyway». يعمل من أيقونته بجانب الساعة: اضغطها لتفتح النافذة أو تخفيها، وللإغلاق اضغطها بالزر الأيمن ثم «إغلاق».
- **macOS 12 أو أحدث، بمعالج Apple:** افتح `Revisal-Desktop-Mac.dmg` واسحب البرنامج إلى Applications. عند أول فتح اذهب إلى System Settings ثم Privacy & Security واضغط «Open Anyway».

## الخصوصية

لا حساب ولا خادم ولا تتبّع ولا إعلانات. كتبك واختباراتك على جهازك وحده، ومفتاحك في مخزن المفاتيح بنظامك. التفصيل في [docs/PRIVACY.md](docs/PRIVACY.md).

## للمطورين

- `app/` البرنامج نفسه (Python)، و`app/bank/` البنكان، و`mac/` نافذة Mac وبناؤها، و`site/` صفحة School Desktop، و`tools/` البناء والفحص.
- البناء على Windows: `python tools/build_windows.py`. وعلى Mac: `python mac/build.py`. والاختبارات: `python -m pytest app/tests`.
- حزمة Microsoft Store: `python tools/build_store.py` (ملفاتها في `store/`)، وتُبنى وتُثبّت وتُفحص في `.github/workflows/store.yml`.
- الصفحة ببيانات مخترعة في المتصفح: `python tools/demo.py`، وتصوير كل شاشاتها وفحصها: `python tools/shots.py <folder>`.

## الدعم الفني

مشكلة أو سؤال؟ اكتب في [صفحة الدعم](https://ibnkabed-support.pages.dev/?app=revisal-desktop&lang=ar)، أو اختر «الدعم الفني» في الإعدادات.

## الترخيص

MIT (في ملف [LICENSE](LICENSE)). Copyright (c) 2026 IbnKabed

</div>
