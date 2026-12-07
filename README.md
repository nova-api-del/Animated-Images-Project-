# Animated Images Project

مصنع قصص رعب متحركة. كل قصة ملف JSON صغير فيه النص والألوان، والمحرك يرسمها بالكود ويولّد الصوت ويركّب فيديو MP4 عمودي (1080x1920) وينشره على يوتيوب. لا يستخدم أي ذكاء اصطناعي أثناء التشغيل.

## كيف يعمل
1. `stories/*.json`: مكتبة القصص (النص بالإنجليزية، ملخص بالعربي، عنوان يوتيوب وتفاصيله).
2. `queue.json`: ترتيب القصص، ويسجّل ما نُشر. كل يوم تُنشر القصة التالية.
3. `templates/haunted-hallway/index.html`: المحرك الذي يرسم الغرفة والممر والكائن ويولّد الموسيقى والمؤثرات.
4. `scripts/tts.py`: الراوي. Kokoro (مفتوح المصدر) أولاً، وإن فشل Edge-TTS.
5. `scripts/run.py`: يجمع كل شيء، ينشر على يوتيوب، ويرسل إشعار تيليجرام بملخص عربي للقصة.

## الأسرار المطلوبة
Settings → Secrets and variables → Actions:
`YT_CLIENT_ID` `YT_CLIENT_SECRET` `YT_REFRESH_TOKEN` (يوتيوب) و `TELEGRAM_BOT_TOKEN` `TELEGRAM_CHAT_ID` (اختياري).
للحصول على الـ refresh token: `python scripts/get_refresh_token.py`.

## إضافة قصة
1. انسخ ملفاً من `stories/` وغيّر النص والألوان (الأسطر العشرة لها حدود طول لأن كل سطر له وقت ثابت).
2. شغّل `python scripts/check_stories.py` للتحقق.
3. أضف اسم الملف (بدون .json) في `queue.json` داخل `order`.

## تشغيل يدوي
Actions → Publish story → Run workflow (`upload` مطفأ افتراضياً: يخرج الفيديو كملف للتحميل بدون نشر).
