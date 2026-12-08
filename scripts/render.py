"""Render a template page (templates/<name>/index.html) with a story injected into a silent MP4 plus a WAV soundtrack.

The page draws everything on a canvas and exposes window.__story = {render(t), renderAudio(fps), DUR, CAPS}.
We step through time frame by frame, so the result is identical on every run and does not depend on CPU speed.
"""
import asyncio
import base64
import json
import os
import pathlib
import re
import subprocess

from playwright.async_api import async_playwright

FPS = int(os.environ.get("FPS", "30"))


async def render_story(template_html: pathlib.Path, story: dict, out_dir: pathlib.Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    html = template_html.resolve().as_uri()
    silent = out_dir / "silent.mp4"
    wav = out_dir / "soundtrack.wav"

    async with async_playwright() as p:
        kw = {"args": ["--no-sandbox", "--autoplay-policy=no-user-gesture-required"]}
        if os.environ.get("CHROME_PATH"):
            kw["executable_path"] = os.environ["CHROME_PATH"]
        browser = await p.chromium.launch(**kw)
        page = await browser.new_page(viewport={"width": 720, "height": 1280})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.route(re.compile(r"^(?!file:|https://fonts\.).*"), lambda route: route.abort())  # story code gets no network
        await page.add_init_script("window.__render = true; window.__STORY = " + json.dumps(story, ensure_ascii=False))
        await page.goto(html)
        try:
            await page.evaluate("document.fonts.load('italic 44px \"IM Fell English\"')")
            await page.evaluate("document.fonts.ready")
        except Exception as exc:  # fonts are optional, Georgia is the fallback
            print("font load skipped:", exc)

        dur = await page.evaluate("window.__story.DUR")
        caps = await page.evaluate("window.__story.CAPS")

        print(f"[render] soundtrack ({dur}s)")
        b64 = await page.evaluate("(f) => window.__story.renderAudio(f)", FPS)
        wav.write_bytes(base64.b64decode(b64))

        total = int(dur * FPS)
        print(f"[render] {total + 1} frames at {FPS} fps")
        ff = subprocess.Popen(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-f", "image2pipe", "-framerate", str(FPS), "-c:v", "mjpeg", "-i", "-",
                "-vf", "scale=1080:1920:flags=lanczos",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-maxrate", "10M", "-bufsize", "20M", "-pix_fmt", "yuv420p",
                str(silent),
            ],
            stdin=subprocess.PIPE,
        )
        for i in range(total + 1):
            t = i / FPS
            data = await page.evaluate(
                "(t) => { window.__story.render(t); return document.getElementById('cv').toDataURL('image/jpeg', 0.93); }",
                t,
            )
            ff.stdin.write(base64.b64decode(data.split(",", 1)[1]))
            if i % (FPS * 10) == 0:
                print(f"[render] {i}/{total}")
        ff.stdin.close()
        if ff.wait() != 0:
            raise RuntimeError("ffmpeg failed while encoding frames")
        await browser.close()
        if errors:
            raise RuntimeError("page errors: " + "; ".join(errors[:3]))

    return {"duration": dur, "captions": caps, "silent": str(silent), "wav": str(wav)}


def run(template_html, story, out_dir):
    return asyncio.run(render_story(pathlib.Path(template_html), story, pathlib.Path(out_dir)))


if __name__ == "__main__":
    import sys
    story = json.load(open(sys.argv[2], encoding="utf-8"))
    print(json.dumps(run(sys.argv[1], story, sys.argv[3]), indent=2, ensure_ascii=False)[:400])
