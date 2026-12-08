"""One daily run: get a story (AI-written, or curated as a fallback), render it, add sound, publish it.

Env: STORY (force a curated file name from stories/), NO_AI, NO_NARRATION, UPLOAD (true/false),
     GEMINI_API_KEY or ANTHROPIC_API_KEY (the AI director, see director.py),
     PRIVACY (public/unlisted/private), FPS, CHROME_PATH.
"""
import datetime
import json
import os
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(__file__))
import notify  # noqa: E402
import render  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
QUEUE = ROOT / "queue.json"
HISTORY = ROOT / "history.json"
OUT = ROOT / "out"
NOTES = []  # things worth telling the owner on Telegram (fallbacks, skipped steps)


def truthy(v):
    return str(v).strip().lower() in ("1", "true", "yes")


def load_json(path, default):
    try:
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "story"


def get_story(history):
    """Returns (story, source). source is 'forced', 'ai' or 'curated:<name>'."""
    forced = os.environ.get("STORY", "").strip()
    if forced:
        return load_json(ROOT / "stories" / f"{forced}.json", None) or sys.exit(f"stories/{forced}.json not found"), "forced"

    titles = [f'{h["title"]} ({h["setting"]})' if h.get("setting") else h["title"] for h in history]
    if not truthy(os.environ.get("NO_AI", "")):
        try:
            import director
            if not director.available():
                raise RuntimeError("no GEMINI_API_KEY or ANTHROPIC_API_KEY secret")
            return director.make(titles), "ai"
        except Exception as exc:
            NOTES.append(f"⚠️ فشل توليد القصة بالذكاء الاصطناعي، استُخدمت قصة جاهزة بدلها: {exc}")
            print("[run] AI story failed:", exc)

    queue = load_json(QUEUE, {"order": [], "published": {}})
    for name in queue["order"]:
        if name not in queue["published"]:
            return load_json(ROOT / "stories" / f"{name}.json", None), f"curated:{name}"
    raise RuntimeError("no story available: AI is off or failed, and every curated story in queue.json is already published")


def mux(silent, wav, narration, duration, out_mp4):
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", silent, "-i", wav]
    if narration:
        cmd += ["-i", narration, "-filter_complex",
                "[2:a]volume=1.6,asplit=2[n1][n2];[1:a]volume=0.8[m0];[m0][n1]sidechaincompress=threshold=0.015:ratio=10:attack=15:release=450[m];"
                "[m][n2]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]",
                "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-map", "0:v", "-map", "1:a"]
    cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", str(duration), "-movflags", "+faststart", out_mp4]
    subprocess.run(cmd, check=True)


def main():
    history = load_json(HISTORY, [])
    story, source = get_story(history)
    print(f"[run] story: {story['title']} (source: {source})")

    template = ROOT / "templates" / story.get("template", "story-engine") / "index.html"
    info = render.run(template, story, OUT)

    narration, engine = None, "none"
    if not truthy(os.environ.get("NO_NARRATION", "")):
        try:
            import tts
            narration, engine = tts.make_narration(info["captions"], str(OUT / "narration.wav"))
            print("[run] narration ready:", engine)
        except Exception as exc:  # the video is still good without a narrator
            NOTES.append(f"⚠️ الراوي لم يعمل، نُشر الفيديو بالمؤثرات فقط: {exc}")
            print("[run] narration skipped:", exc)
    if engine.startswith("edge"):
        NOTES.append("ℹ️ استُخدم صوت Edge-TTS لأن Kokoro لم يعمل.")

    name = slug(story["title"])
    final = OUT / f"{name}.mp4"
    mux(info["silent"], info["wav"], narration, info["duration"], str(final))
    print(f"[run] video: {final} ({final.stat().st_size // 1024} KB)")

    if source == "ai":
        d = ROOT / "stories" / "generated"
        d.mkdir(exist_ok=True)
        (d / f"{datetime.date.today().isoformat()}-{name}.json").write_text(json.dumps(story, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if not truthy(os.environ.get("UPLOAD", "")):
        print("[run] upload off, done")
        return

    import upload
    if not upload.have_credentials():
        raise RuntimeError("YouTube secrets are missing: set YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN")
    yt = story["youtube"]
    vid = upload.upload(str(final), yt["title"], yt["description"], yt["tags"], os.environ.get("PRIVACY", "public") or "public")
    url = f"https://youtube.com/shorts/{vid}"
    print("[run] published:", url)

    history.append({"title": story["title"], "date": datetime.date.today().isoformat(), "video_id": vid, "source": source, "setting": story.get("setting", "")})
    HISTORY.write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if source.startswith("curated:"):
        queue = load_json(QUEUE, {"order": [], "published": {}})
        queue["published"][source.split(":", 1)[1]] = {"video_id": vid, "date": datetime.date.today().isoformat()}
        QUEUE.write_text(json.dumps(queue, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    msg = [f"✅ تم نشر: {story['title']}", url, f"المصدر: {'ذكاء اصطناعي' if source == 'ai' else 'قصة جاهزة'} | الراوي: {engine}"]
    if story.get("arabic"):
        msg += ["", "ملخص القصة بالعربي:", story["arabic"]]
    msg += ["", "النص الإنجليزي:"] + [str(s.get("text", "")).replace("\n", " / ") for s in story.get("shots") or story.get("scenes") or [] if s.get("text")] + [ln.replace("\n", " / ") for ln in story.get("lines", [])]
    msg += [""] + NOTES
    notify.send("\n".join(msg))


if __name__ == "__main__":
    main()
