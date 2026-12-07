"""Pick the next story, render it, add narration, and (optionally) publish it to YouTube.

Env: STORY (force a folder), UPLOAD (true/false), PRIVACY (public/unlisted/private), FPS, CHROME_PATH.
"""
import json
import os
import pathlib
import subprocess
import sys
import datetime

sys.path.insert(0, os.path.dirname(__file__))
import notify  # noqa: E402
import render  # noqa: E402
import idea_generator  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
QUEUE = ROOT / "queue.json"
OUT = ROOT / "out"


def truthy(v):
    return str(v).strip().lower() in ("1", "true", "yes")


def pick_story(queue):
    forced = os.environ.get("STORY", "").strip()
    if forced:
        return forced
    for name in queue["order"]:
        if name not in queue["published"]:
            return name
    return None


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
    queue = json.loads(QUEUE.read_text())
    forced = os.environ.get("STORY", "").strip()
    name = idea_generator.create_story() if forced.lower() == "auto" else pick_story(queue)
    if not name:
        print("Queue is empty: every story is already published. Add a folder under stories/ and list it in queue.json.")
        return
    story_dir = ROOT / "stories" / name
    meta = json.loads((story_dir / "story.json").read_text())
    print(f"[run] story: {name}")

    info = render.run(story_dir, OUT)

    narration = None
    if not truthy(os.environ.get("NO_NARRATION", "")):
        try:
            import tts
            narration = tts.make_narration(info["captions"], str(OUT / "narration.wav"))
            print("[run] narration ready")
        except Exception as exc:  # the video is still good without a narrator
            print("[run] narration skipped:", exc)

    final = OUT / f"{name}.mp4"
    mux(info["silent"], info["wav"], narration, info["duration"], str(final))
    print(f"[run] video: {final} ({final.stat().st_size // 1024} KB)")

    if not truthy(os.environ.get("UPLOAD", "")):
        print("[run] upload off, done")
        return

    import upload
    if not upload.have_credentials():
        raise RuntimeError("YouTube secrets are missing: set YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN")
    vid = upload.upload(str(final), meta["title"], meta["description"], meta["tags"], os.environ.get("PRIVACY", "public") or "public")
    url = f"https://youtube.com/shorts/{vid}"
    print("[run] published:", url)

    queue["published"][name] = {"video_id": vid, "date": datetime.date.today().isoformat()}
    QUEUE.write_text(json.dumps(queue, indent=2, ensure_ascii=False) + "\n")
    notify.send(f"✅ تم نشر القصة: {meta['title']}\n{url}")


if __name__ == "__main__":
    main()
