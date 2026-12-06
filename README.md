# Animated Images Project

مصنع قصص رعب متحركة: كل قصة صفحة HTML ترسم نفسها بالكود، وGitHub Actions يحوّلها إلى فيديو MP4 عمودي (1080x1920) بصوت وراوٍ، وينشرها على يوتيوب تلقائياً.

## كيف يعمل
1. `stories/<name>/index.html` هي القصة (رسوم + موسيقى + نصوص).
2. `scripts/render.py` يفتح الصفحة في Chromium ويلتقط كل إطار بـ 30 إطاراً في الثانية، ويولّد الصوت offline.
3. `scripts/tts.py` يولّد صوت الراوي ويضعه عند توقيت كل جملة.
4. `scripts/run.py` يدمج الكل بـ ffmpeg وينشر على يوتيوب ويرسل إشعار تيليجرام.
5. `queue.json` يحدد ترتيب القصص ويسجّل ما نُشر.

## اختبار الذكاء الاصطناعي المحلي بدون مفاتيح
يوجد سير عمل يدوي منفصل باسم **Test keyless AI engines** يختبر:
- **Qwen3-0.6B (GGUF)** محلياً لكتابة فكرة قصة ومخطط مشاهد ونص الراوي بصيغة JSON.
- **Kokoro-82M ONNX** محلياً لتحويل نص الراوي إلى ملف WAV بصوت إنجليزي.
- لا يحتاج Gemini أو OpenAI أو Claude API key، ولا يرسل النص إلى خدمة استدلال سحابية. تُنزّل ملفات النماذج أثناء التشغيل، لذلك أول تشغيل أبطأ ويستهلك مساحة ووقتاً من GitHub Actions.

التشغيل: GitHub → Actions → **Test keyless AI engines** → Run workflow.
ينتج Artifact باسم `keyless-ai-test` يحتوي على `ai_story_plan.json` و`kokoro_test.wav`.
**هذا اختبار منفصل فقط:** لا يغيّر قائمة القصص الحالية ولا ينشر إلى YouTube. كما أن Qwen 0.6B نموذج صغير؛ يجب تقييم جودة النص قبل ربطه بالإنتاج.

## الإعداد (مرة واحدة)
أضف هذه الأسرار في GitHub: Settings → Secrets and variables → Actions → New repository secret

| الاسم | المعنى |
|---|---|
| `YT_CLIENT_ID` | من Google Cloud، نوع OAuth client: **TVs and Limited Input devices** |
| `YT_CLIENT_SECRET` | من نفس الـ client |
| `YT_REFRESH_TOKEN` | تحصل عليه بالأمر في الأسفل |
| `TELEGRAM_BOT_TOKEN` | اختياري، للإشعارات |
| `TELEGRAM_CHAT_ID` | اختياري |

احصل على الـ refresh token من Codespaces:

```bash
pip install google-auth
YT_CLIENT_ID="ضع_القيمة" YT_CLIENT_SECRET="ضع_القيمة" python scripts/get_refresh_token.py
```

افتح الرابط الذي يطبعه، أدخل الرمز، ووافق. انسخ الـ token الذي يظهر في النهاية.

## أول تشغيل (اختبار بدون نشر عام)
Actions → **Publish story** → Run workflow:
- `upload`: true
- `privacy`: **unlisted** (فيديو غير مدرج للتأكد أنه سليم)

بعد النجاح غيّر `privacy` إلى public أو اتركه يعمل يومياً (الافتراضي public عند الجدولة، الساعة 17:00 بتوقيت بغداد).

## إضافة قصة جديدة
1. انسخ مجلد `stories/hallway-light` باسم جديد.
2. عدّل `index.html` (الأحداث في `CAPS` وملف `story.json` للعنوان والوصف).
3. أضف الاسم إلى `queue.json` داخل `order`.

## تشغيل محلي
```bash
pip install -r requirements.txt && python -m playwright install --with-deps chromium
NO_NARRATION=1 python scripts/run.py      # يخرج out/<name>.mp4 بدون نشر
```
