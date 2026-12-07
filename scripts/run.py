"""One daily run: take the next story from the library, render it, add sound, publish it. No AI is used at run time.

Env: STORY (force a story file name from stories/, without .json), NO_NARRATION, UPLOAD (true/false),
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
OUT = ROOT / "out"
NOTES = []  # things worth telling the owner on Telegram


def truthy(v):
    return str(v).strip().lower() in ("1", "true", "yes")


def load_json(path, default=None):
    try:
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "story"


def pick_story():
    """Returns (name, story). Forced name wins; otherwise the next unpublished story in queue.json."""
    queue = load_json(QUEUE, {"order": [], "published": {}})
    name = os.environ.get("STORY", "").strip()
    if not name or name.lower() == "auto":
        name = next((n for n in queue["order"] if n not in queue["published"]), None)
        if not name:
            msg = "⚠️ انتهت القصص في المكتبة (queue.json). أضف قصصاً جديدة حتى يستمر النشر اليومي."
            print(msg)
            notify.send(msg)
            sys.exit(0)
    story = load_json(ROOT / "stories" / f"{name}.json")
    if story is None:
        sys.exit(f"stories/{name}.json not found")
    return name, story


def mux(silent, wav, narration, duration, out_mp4):
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", silent, "-i", wav]
    if narration:
        cmd += ["-i", narration, "-filter_complex",
                "[1:a]volume=0.85[m];[2:a]volume=1.7[n];[m][n]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]",
                "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-map", "0:v", "-map", "1:a"]
    cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", str(duration), "-movflags", "+faststart", out_mp4]
    subprocess.run(cmd, check=True)


def main():
    name, story = pick_story()
    print(f"[run] story: {story['title']} ({name})")

    template = ROOT / "templates" / story.get("template", "haunted-hallway") / "index.html"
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

    final = OUT / f"{slug(story['title'])}.mp4"
    mux(info["silent"], info["wav"], narration, info["duration"], str(final))
    print(f"[run] video: {final} ({final.stat().st_size // 1024} KB)")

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

    queue = load_json(QUEUE, {"order": [], "published": {}})
    queue["published"][name] = {"video_id": vid, "date": datetime.date.today().isoformat()}
    QUEUE.write_text(json.dumps(queue, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    msg = [f"✅ تم نشر: {story['title']}", url, f"الراوي: {engine}"]
    if story.get("arabic"):
        msg += ["", "ملخص القصة بالعربي:", story["arabic"]]
    msg += ["", "النص الإنجليزي:"] + [ln.replace("\n", " / ") for ln in story["lines"]] + [""] + NOTES
    notify.send("\n".join(msg))


if __name__ == "__main__":
    main()
