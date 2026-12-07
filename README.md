# Animated Images Project

مصنع قصص رعب متحركة. كل قصة ملف JSON صغير فيه النص والألوان، والمحرك يرسمها بالكود ويولّد الصوت ويركّب فيديو MP4 عمودي (1080x1920) وينشره على يوتيوب. يكتب الذكاء الاصطناعي (Groq، مجاني) قصة جديدة كل يوم، وإن فشل تُستخدم قصة من المكتبة الجاهزة.

## كيف يعمل
1. `scripts/gen_story.py`: يطلب من Groq قصة جديدة (نص + ألوان)، ويتحقق منها بصرامة (أطوال الأسطر، مواضيع ممنوعة، عدم تكرار العناوين السابقة في `history.json`). القصص المقبولة تُحفظ في `stories/generated/`.
2. `stories/*.json` و`queue.json`: مكتبة قصص جاهزة تُستخدم احتياطاً إذا فشل الذكاء الاصطناعي.
3. `templates/haunted-hallway/index.html`: المحرك الذي يرسم الغرفة والممر والكائن ويولّد الموسيقى والمؤثرات.
4. `scripts/tts.py`: الراوي. ElevenLabs إن وُجد مفتاحه، ثم Kokoro (مفتوح المصدر)، ثم Edge-TTS. والموسيقى تنخفض تلقائياً أثناء كلام الراوي.
5. `scripts/run.py`: يجمع كل شيء، ينشر على يوتيوب، ويرسل إشعار تيليجرام بملخص عربي للقصة.

## الأسرار المطلوبة
Settings → Secrets and variables → Actions:
`GROQ_API_KEY` (مفتاح مجاني من console.groq.com)، `YT_CLIENT_ID` `YT_CLIENT_SECRET` `YT_REFRESH_TOKEN` (يوتيوب)، و `TELEGRAM_BOT_TOKEN` `TELEGRAM_CHAT_ID` (اختياري).
اختياري لأفضل جودة صوت: `ELEVENLABS_API_KEY` (يستهلك رصيد حسابك في ElevenLabs).
للحصول على الـ refresh token: `python scripts/get_refresh_token.py`.

## إضافة قصة
1. انسخ ملفاً من `stories/` وغيّر النص والألوان (الأسطر العشرة لها حدود طول لأن كل سطر له وقت ثابت).
2. شغّل `python scripts/check_stories.py` للتحقق.
3. أضف اسم الملف (بدون .json) في `queue.json` داخل `order`.

## تشغيل يدوي
Actions → Publish story → Run workflow (`upload` مطفأ افتراضياً: يخرج الفيديو كملف للتحميل بدون نشر).
