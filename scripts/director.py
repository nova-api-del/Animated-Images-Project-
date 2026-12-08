"""The AI director: writes a new horror story, storyboards it, then WRITES THE DRAWING CODE for every shot.
Nothing is picked from a fixed list of places, characters or shots.

Steps: 1) story + storyboard  2) shared characters + shot code, a few shots per request
       3) every shot is run in a headless browser; broken ones go back to the model
       4) the model looks at a contact sheet and redraws its weakest shots

Env: ANTHROPIC_API_KEY (used if set) or GEMINI_API_KEY; DIRECTOR_MODEL to override; SETTING to force an idea;
     DIRECTOR_MOCK=<folder> reads replies from 1.txt, 2.txt, ... (tests).
The shot code runs only inside the page: no network (blocked here and by CSP) and no access to environment secrets.
"""
import asyncio
import base64
import json
import os
import pathlib
import random
import re
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(__file__))
from gen_story import BANNED, SETTINGS  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "templates" / "director" / "index.html"
AMBIENCE = ["rain", "wind", "water", "hum", "city", "silence"]
SFX = ["hit", "heartbeat", "knock", "creak", "whisper", "screech", "ding", "footsteps", "riser", "splash", "static", "drone", "music"]
BATCH = 4


def available():
    return any(os.environ.get(k) for k in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "DIRECTOR_MOCK"))


# ---------------------------------------------------------------- model calls
_mock_n = 0


def _post(url, body, headers):
    for wait in (30, 70, 130, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), headers), timeout=600) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            text = e.read().decode(errors="replace")[:400]
            if e.code in (429, 500, 503, 529) and wait:
                print(f"[director] HTTP {e.code}, waiting {wait}s")
                time.sleep(wait)
                continue
            raise RuntimeError(f"model HTTP {e.code}: {text}")


def ask(system, user, image_b64=None):
    global _mock_n
    mock = os.environ.get("DIRECTOR_MOCK")
    if mock:
        _mock_n += 1
        f = pathlib.Path(mock) / f"{_mock_n}.txt"
        return f.read_text(encoding="utf-8") if f.exists() else ""
    if os.environ.get("ANTHROPIC_API_KEY"):
        content = [{"type": "text", "text": user}]
        if image_b64:
            content.insert(0, {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image_b64}})
        d = _post("https://api.anthropic.com/v1/messages",
                  {"model": os.environ.get("DIRECTOR_MODEL") or "claude-sonnet-5-5", "max_tokens": 20000, "system": system,
                   "messages": [{"role": "user", "content": content}]},
                  {"content-type": "application/json", "x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"})
        return "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
    model = os.environ.get("DIRECTOR_MODEL") or "gemini-3.8-flash"
    parts = [{"text": user}]
    if image_b64:
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": image_b64}})
    d = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
              {"system_instruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": parts}],
               "generationConfig": {"maxOutputTokens": 60000}},
              {"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    cand = (d.get("candidates") or [{}])[0]
    text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []) if not p.get("thought"))
    if not text:
        raise RuntimeError(f"empty reply from Gemini (finish reason: {cand.get('finishReason')})")
    return text


# ---------------------------------------------------------------- prompts
SYSTEM = (
    "You are a world-class director of short horror films and an expert Canvas 2D animator. "
    "You make 60-second vertical animated films with a cinematic graphic-novel look: dark limited palette, strong rim light, "
    "bold silhouettes, one clear subject per shot. Keep it PG-13: no gore, no real people or brands, nothing about suicide, "
    "self-harm, sexual content or hate."
)


def plan_prompt(history, setting):
    avoid = "; ".join(history[-30:]) if history else "none yet"
    return f"""Invent a NEW horror story and storyboard it. Seed idea (twist it any way you like): {setting}.
Do not resemble these earlier films in plot, place or character: {avoid}.
Avoid the cliche arc "something appears, comes closer, lights go out, jump scare" unless you subvert it. Surprise the viewer.

Reply with ONE JSON object only:
{{"title": "max 24 characters", "tagline": "max 28 characters", "setting": "short", 
 "style": "palette with hex colours, lighting and mood for THIS film",
 "cast": [{{"name": "jsName", "look": "exact appearance: shapes, colours, clothes, hair, face"}}],
 "shots": [{{"dur": seconds 2-6, "text": "narration, max 55 characters, may be empty", "visual": "detailed shot: framing, composition, what moves from start to end",
            "ambience": one of {AMBIENCE}, "cues": [{{"at": 0-1, "sfx": one of {SFX}}}]}}],
 "youtube_title": "max 80 characters", "youtube_description": "2 sentences and 5 hashtags including #Shorts", "tags": [6-10 strings],
 "arabic": "3-5 Arabic sentences summarizing the story and the twist"}}

Directing rules: 12 to 15 shots, 50 to 62 seconds in total. Consecutive shots must differ in framing: mix extreme wide, medium, extreme close-up,
over-the-shoulder, point of view, top view, low angle, insert of an object, reflection. Show, do not tell. Every shot has real movement
(camera push, pan, shake, a character acting, weather). Hook in the first 2 seconds. Strong final twist shown visually."""


EXAMPLE = r"""cast.face=function(cx,cy,s,fear,t){c.save();c.translate(cx,cy);c.scale(s,s);
 k.path('M-128 -60 C-132 -190 -60 -215 0 -215 C70 -215 134 -185 128 -55 C126 50 84 140 0 160 C-84 140 -126 50 -128 -60 Z','#b98a70');
 k.path('M0 -215 C70 -215 134 -185 128 -55 C126 50 84 140 0 160 C40 100 52 30 46 -40 C40 -120 30 -180 0 -215 Z','rgba(8,18,44,0.55)'); // shadow side
 [-52,52].forEach(function(ex){var open=15+fear*17;k.ell(ex,-34,32,open,'#e9e4da');k.ell(ex,-34,k.mix(13,8,fear),k.mix(13,8,fear),'#3a2a1c');k.ell(ex+4,-39,3,3,'#fff');
   var d=ex<0?1:-1;k.stroke('M'+(ex-d*36)+' -78 Q'+ex+' '+(-96-fear*14)+' '+(ex+d*32)+' '+(-78-fear*30),'#17100d',12);});
 k.ell(0,94,30,6+fear*22,'#2a0f10');c.restore();};"""

KIT = """Code API. Canvas is 720 wide x 1280 tall. c = CanvasRenderingContext2D. u = progress of this shot 0..1. t = seconds (for loops and flicker).
k helpers: k.W k.H k.TAU, k.cl(x,min,max) k.ss(a,b,x) k.mix(a,b,q) k.rnd(n) (stable random 0..1), k.box(x,y,w,h,col) k.ell(x,y,rx,ry,col,rot)
k.path(svgPathString,col) k.stroke(svgPathString,col,width) k.poly([[x,y],...],col) k.grad(y0,y1,[[0,col],[1,col]]) k.glow(x,y,r,"r,g,b",alpha)
k.rain(t,alpha,slant,count) k.particles(t,count,col,vx,vy,size) k.fog(y,height,"r,g,b",alpha) k.wrap(text,maxWidth)
Rules: plain JavaScript only, no imports, no network, no images, no DOM, no requestAnimationFrame. Loops must be small and bounded.
Always paint the whole background first. Do NOT draw the narration or a vignette (the engine adds them). Keep the area y=980..1140 free of key detail.
Balance every save() with restore(). Make subjects large and readable on a phone: draw people with curves (Path2D), faces with eyes, brows and mouth,
add rim light and depth layers. Aim for 30-90 lines per shot."""


def split_blocks(text):
    """=== NAME === delimited blocks -> {name: code}"""
    out = {}
    parts = re.split(r"^\s*===\s*(CAST|SHOT\s+\d+)\s*===\s*$", text, flags=re.M | re.I)
    for name, body in zip(parts[1::2], parts[2::2]):
        body = re.sub(r"^\s*```[a-zA-Z]*\s*$", "", body, flags=re.M).strip()
        out[" ".join(name.upper().split())] = body
    return out


def film_brief(plan):
    shots = "\n".join(f"{i + 1}. ({s['dur']}s) {s['visual']}" + (f" | narration: {s['text']}" if s.get("text") else "") for i, s in enumerate(plan["shots"]))
    cast = "\n".join(f"- {x.get('name')}: {x.get('look')}" for x in plan.get("cast", []) if isinstance(x, dict))
    return f"FILM: {plan['title']}\nSTYLE: {plan.get('style', '')}\nCAST:\n{cast}\nSTORYBOARD:\n{shots}"


def cast_prompt(plan):
    return f"""{film_brief(plan)}

{KIT}
Write the SHARED drawing functions for this film so characters and key objects look identical in every shot:
assign them to the object cast, for example cast.name = function(x, y, scale, options) {{...}}. c, k and cast are in scope.
Quality bar example:
{EXAMPLE}

Reply in exactly this format, nothing else:
=== CAST ===
<code>"""


def shots_prompt(plan, cast_code, numbers):
    return f"""{film_brief(plan)}

{KIT}
These shared functions already exist (call them, do not redefine them):
{cast_code}

Write the function BODY for shots {numbers}. Each body receives c, u, t, k, cast. Each shot is its own composition.
Reply in exactly this format, nothing else:
=== SHOT {numbers[0]} ===
<code>
=== SHOT {numbers[-1]} ===
<code>"""


def fix_prompt(plan, cast_code, problems):
    listing = "\n\n".join(f"SHOT {n} failed: {msg}\nCURRENT CODE:\n{code}" for n, msg, code in problems)
    return f"""{film_brief(plan)}

{KIT}
Shared functions:
{cast_code}

Fix these shots.
{listing}

Reply only with the corrected bodies, each after a line like === SHOT 3 ==="""


def review_prompt(plan, cast_code, shots):
    codes = "\n\n".join(f"=== SHOT {i + 1} ===\n{s['code']}" for i, s in enumerate(shots))
    return f"""{film_brief(plan)}

{KIT}
Shared functions:
{cast_code}

The image is a contact sheet of your film, one frame per shot, numbered in yellow. Judge it like a demanding director:
empty or muddy frames, tiny or unreadable subjects, broken anatomy, shots that look alike, frames that do not match the storyboard.
Current code:
{codes}

Rewrite only the weakest shots (at most 4), much better. Reply only with their new bodies, each after === SHOT n ===.
If every shot is already strong reply with the single word OK."""


# ---------------------------------------------------------------- checks
def parse_plan(raw):
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        raise ValueError("no JSON object in the reply")
    d = json.loads(m.group(0))
    errs = []
    for key in ("title", "tagline", "arabic", "youtube_title", "youtube_description"):
        if not isinstance(d.get(key), str) or not d[key].strip():
            errs.append(f"{key} missing")
    shots = d.get("shots")
    if not isinstance(shots, list) or not 9 <= len(shots) <= 18:
        errs.append("shots must be a list of 12 to 15 objects")
    else:
        for i, s in enumerate(shots):
            if not isinstance(s, dict) or not isinstance(s.get("visual"), str):
                errs.append(f"shot {i + 1} needs a visual")
                continue
            try:
                s["dur"] = max(1.5, min(6.5, float(s.get("dur", 4))))
            except (TypeError, ValueError):
                s["dur"] = 4.0
            s["text"] = str(s.get("text") or "")[:90]
            s["ambience"] = s.get("ambience") if s.get("ambience") in AMBIENCE else "silence"
            s["cues"] = [q for q in (s.get("cues") if isinstance(s.get("cues"), list) else []) if isinstance(q, dict) and q.get("sfx") in SFX][:5]
    if BANNED.search(json.dumps(d, ensure_ascii=False)):
        errs.append("contains a banned topic")
    if errs:
        raise ValueError("; ".join(errs))
    return d


class Stage:
    """A headless browser that runs shot code safely. A shot that hangs is cut off and the page is rebuilt."""

    def __init__(self, playwright):
        self.p, self.browser, self.page = playwright, None, None

    async def load(self, story):
        await self.close()
        kw = {"args": ["--no-sandbox"]}
        if os.environ.get("CHROME_PATH"):
            kw["executable_path"] = os.environ["CHROME_PATH"]
        self.browser = await self.p.chromium.launch(**kw)
        self.page = await self.browser.new_page(viewport={"width": 720, "height": 1280})
        await self.page.route(re.compile(r"^(?!file:).*"), lambda route: route.abort())
        await self.page.add_init_script("window.__render = true; window.__STORY = " + json.dumps(story, ensure_ascii=False))
        await asyncio.wait_for(self.page.goto(TEMPLATE.resolve().as_uri()), 40)

    async def js(self, expr, arg=None, timeout=25):
        return await asyncio.wait_for(self.page.evaluate(expr, arg), timeout)

    async def close(self):
        if self.browser:
            try:
                await asyncio.wait_for(self.browser.close(), 15)
            except Exception:
                pass
            self.browser = None

    async def check(self, story, numbers):
        """-> {shot number: problem}"""
        bad = {}
        loaded = False
        for n in numbers:
            try:
                if not loaded:
                    await self.load(story)
                    loaded = True
                r = await self.js("(i) => window.__story.test(i)", n - 1)
                if not r["ok"]:
                    bad[n] = r["msg"]
            except Exception as exc:
                bad[n] = f"hung or crashed the page ({type(exc).__name__}); check for endless loops"
                loaded = False
        return bad


async def build(plan, cast_code, shots):
    from playwright.async_api import async_playwright

    story = {"title": plan["title"], "tagline": plan["tagline"], "cast": cast_code, "shots": shots}
    async with async_playwright() as p:
        stage = Stage(p)
        try:
            numbers = list(range(1, len(shots) + 1))
            bad = await stage.check(story, numbers)
            for round_ in (1, 2):
                if not bad:
                    break
                print(f"[director] repair round {round_}: shots {sorted(bad)}")
                todo = [(n, bad[n], shots[n - 1]["code"]) for n in sorted(bad)][:6]
                for name, code in split_blocks(ask(SYSTEM, fix_prompt(plan, cast_code, todo))).items():
                    if name.startswith("SHOT"):
                        n = int(name.split()[1])
                        if n in bad:
                            shots[n - 1]["code"] = code
                bad = await stage.check(story, sorted(bad))
            if len(bad) > 2:
                raise RuntimeError(f"{len(bad)} shots still broken after repairs: " + "; ".join(f"{n}: {m}" for n, m in list(bad.items())[:3]))
            for n in sorted(bad, reverse=True):  # drop a stubborn shot, keep its narration on the shot before it
                gone = shots.pop(n - 1)
                if gone["text"] and shots and not shots[max(0, n - 2)]["text"]:
                    shots[max(0, n - 2)]["text"] = gone["text"]
                print(f"[director] dropped shot {n}")

            try:  # the director's own eye; optional, the film is already complete without it
                await stage.load(story)
                sheet = await stage.js("() => window.__story.sheet()", timeout=90)
                reply = ask(SYSTEM, review_prompt(plan, cast_code, shots), sheet)
                new = {int(k.split()[1]): v for k, v in split_blocks(reply).items() if k.startswith("SHOT")}
                new = {n: v for n, v in list(new.items())[:4] if 1 <= n <= len(shots)}
                if new:
                    old = {n: shots[n - 1]["code"] for n in new}
                    for n, code in new.items():
                        shots[n - 1]["code"] = code
                    broken = await stage.check(story, sorted(new))
                    for n in broken:
                        shots[n - 1]["code"] = old[n]
                    print(f"[director] improved shots {sorted(set(new) - set(broken))}")
                await stage.load(story)
                out = ROOT / "out"
                out.mkdir(exist_ok=True)
                (out / "storyboard.jpg").write_bytes(base64.b64decode(await stage.js("() => window.__story.sheet()", timeout=90)))
            except Exception as exc:
                print("[director] review skipped:", exc)
        finally:
            await stage.close()
    return story


def make(history, tries=2):
    setting = os.environ.get("SETTING") or random.choice(SETTINGS)
    prompt, plan, last = plan_prompt(history, setting), None, ""
    for _ in range(tries):
        try:
            plan = parse_plan(ask(SYSTEM, prompt + (f"\nYour last reply was rejected: {last}" if last else "")))
            break
        except ValueError as exc:
            last = str(exc)
            print("[director] storyboard rejected:", last)
    if not plan:
        raise RuntimeError("storyboard failed: " + last)
    print(f"[director] storyboard: {plan['title']} ({len(plan['shots'])} shots)")

    cast_code = split_blocks(ask(SYSTEM, cast_prompt(plan))).get("CAST", "")
    shots = [{"dur": s["dur"], "text": s["text"], "ambience": s["ambience"], "cues": s["cues"], "code": ""} for s in plan["shots"]]
    for start in range(1, len(shots) + 1, BATCH):
        numbers = list(range(start, min(start + BATCH, len(shots) + 1)))
        blocks = split_blocks(ask(SYSTEM, shots_prompt(plan, cast_code, numbers)))
        for n in numbers:
            shots[n - 1]["code"] = blocks.get(f"SHOT {n}", "")
        print(f"[director] code written for shots {numbers}")

    story = asyncio.run(build(plan, cast_code, shots))
    desc = plan["youtube_description"].strip()
    if "#Shorts" not in desc:
        desc += " #Shorts"
    story.update({
        "template": "director",
        "setting": str(plan.get("setting") or setting)[:80],
        "youtube": {"title": (plan["youtube_title"].strip()[:90] + " #Shorts"), "description": desc + "\n\nAn original animated horror short.",
                    "tags": [str(x).lower() for x in plan.get("tags", []) if isinstance(x, str)][:12]},
        "arabic": plan["arabic"].strip(),
    })
    return story
