"""Ask a free LLM (Groq) to write a new horror story AND direct its scenes for the story-engine template.

The model chooses, for every scene, the place, the creature, the lighting, the weather and what the creature does.
The result is checked hard. If the model answers badly three times this raises and run.py falls back to a curated story.

Env: GROQ_API_KEY (required), GROQ_MODEL (default llama-3.3-70b-versatile), GEN_MOCK (path to a JSON file, for tests).
"""
import json
import os
import random
import re
import time
import urllib.error
import urllib.request

API = "https://api.groq.com/openai/v1/chat/completions"
MODEL = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")

LOCS = {
    "hallway": "long apartment or house corridor with doors",
    "hospital": "empty hospital corridor, gurney, green light",
    "school": "school corridor with lockers",
    "basement": "stone basement with pipes and barrels",
    "cave": "cave with torches and stalactites",
    "subway": "empty subway platform with pillars",
    "bedroom": "a bedroom (the hero is seen from behind)",
    "kitchen": "a kitchen",
    "classroom": "a classroom with desks and a blackboard",
    "livingroom": "a living room with a sofa and a TV",
    "house-night": "outside a house at night, one lit window",
    "forest": "dark forest with a path",
    "road": "empty night road with street lamps",
    "graveyard": "graveyard with tombstones and fog",
}
ENTS = {
    "tall": "very tall thin figure with long arms and glowing eyes",
    "child": "pale child with long black hair hiding the face",
    "crawler": "pale thing crawling on all fours",
    "faceless": "man in a black suit and red tie with a blank face",
    "shadow": "living shadow with glowing eyes",
    "masked": "hooded figure with a smiling white mask",
}
MOODS = ["night", "fog", "dusk", "sickly", "storm", "red"]
LIGHTS = {"steady": "normal", "dim": "dim lights", "flicker": "lights flicker (creature seems to move closer on each blink)", "out": "lights go out"}
ACTIONS = {"none": "nothing", "idle": "creature just stands there", "appear": "creature fades into view far away", "approach": "creature comes closer", "retreat": "creature backs away", "jump": "JUMP SCARE: creature rushes the camera"}
EYES = ["white", "red", "green", "amber"]
MELODIES = ["lullaby", "minor", "eerie"]
LOOKS = ["girl", "boy", "woman", "man"]
HAIRS = ["brown", "black", "auburn", "blonde", "gray"]
OUTFITS = ["blue", "pink", "green", "yellow", "red", "gray"]
BANNED = re.compile(r"suicide|self[- ]harm|rape|kill yourself|nazi|racis|porn|nsfw|\bgore\b|dismember|torture", re.I)
MAX_LINE, MAX_FINAL = 60, 38

# ---- worlds: the model designs the places itself, so the scenes are not limited to a fixed list ----
LIBRARY = ("rock crater flag lander rover dome antenna boat shipwreck lighthouse coral seaweed fish anchor chest tent campfire "
           "pine deadtree cactus crystal pyramid igloo car building cabin desk note radio door").split()
HORIZONS = ["none", "flat", "hills", "mountains", "craters", "dunes", "city", "trees", "ice"]
PARTICLES = ["none", "rain", "snow", "bubbles", "dust", "sandstorm", "embers", "fireflies", "ash", "spores"]
AMBIENCE = ["wind", "water", "space", "hum", "rain", "silence"]
GEAR = ["none", "spacesuit", "diver", "backpack"]
POSES = ["stand", "walk", "run", "none"]
BODIES = ["moon", "sun", "earth", "ringed", "planet"]
SETTINGS = [
    "a research base on the Moon", "the red deserts of Mars", "a small boat on the open sea at night", "the deep ocean floor beside a shipwreck",
    "a space station drifting above Earth", "an Antarctic ice field", "a desert near an ancient pyramid", "a lighthouse island in a storm",
    "a crystal cavern planet", "an abandoned city street", "a mountain camp above the clouds", "a submarine control room",
    "a frozen moon of Saturn", "a jungle of glowing mushrooms", "a ghost ship", "a lonely desert highway", "a volcano island",
    "a snowbound cabin", "an empty amusement park", "a mining tunnel on an asteroid", "an underwater research lab", "a village in thick fog",
    "a train stopped on a bridge", "a rooftop in a sleeping city", "a salt flat under a huge sun", "a swamp with wooden walkways",
]
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _num(v, default, lo, hi):
    return max(lo, min(hi, v)) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else default


def _hex(v, default):
    return v if isinstance(v, str) and HEX.match(v) else default


def _pick(v, allowed, default):
    return v if v in allowed else default


def clean_shapes(shapes):
    """Keeps only well formed shapes; anything odd the model wrote is dropped instead of failing the story."""
    out = []
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and -200 <= x <= 200
    for s in shapes if isinstance(shapes, list) else []:
        if not isinstance(s, list) or len(s) < 3 or not isinstance(s[-1], str) or not HEX.match(s[-1]):
            continue
        k, a = s[0], s[1:-1]
        sizes = {"rect": 4, "circle": 3, "ellipse": 4, "glow": 3}
        if k in sizes and len(a) == sizes[k] and all(map(num, a)):
            out.append(s)
        elif k in ("poly", "line") and a and isinstance(a[0], list) and len(a[0]) >= 4 and all(map(num, a[0])) \
                and (len(a) == 1 if k == "poly" else len(a) == 2 and num(a[1])):
            out.append(s)
    return out[:30]


def _list(v):
    return v if isinstance(v, list) else []


def clean_world(w, objects):
    sky = w.get("sky") if isinstance(w.get("sky"), list) and len(w["sky"]) == 2 else ["#080a18", "#2c2846"]
    out = {
        "interior": _pick(w.get("interior"), ["room", "tunnel"], None),
        "sky": [_hex(sky[0], "#080a18"), _hex(sky[1], "#2c2846")],
        "ground": _hex(w.get("ground"), "#2a2830"), "wall": _hex(w.get("wall"), "#556070"), "ceiling": _hex(w.get("ceiling"), "#3a4050"),
        "horizon": _pick(w.get("horizon"), HORIZONS, "flat"), "horizonColor": _hex(w.get("horizonColor"), "#16141c"),
        "surface": "water" if w.get("surface") == "water" else "land", "underwater": w.get("underwater") is True,
        "stars": w.get("stars") is True, "particles": _pick(w.get("particles"), PARTICLES, "none"),
        "ambience": _pick(w.get("ambience"), AMBIENCE, "wind"), "gear": _pick(w.get("gear"), GEAR, "none"),
        "seed": int(_num(w.get("seed"), 3, 0, 99)),
        "bodies": [{"kind": _pick(b.get("kind"), BODIES, "moon"), "x": _num(b.get("x"), 0.7, 0, 1), "y": _num(b.get("y"), 0.15, 0, 0.45),
                    "r": _num(b.get("r"), 40, 6, 200), "color": _hex(b.get("color"), "#e8e8e0")}
                   for b in _list(w.get("bodies"))[:3] if isinstance(b, dict)],
        "objects": [{"name": o["name"], "x": _num(o.get("x"), 0.5, -1.1, 1.1), "depth": _num(o.get("depth"), 2, 0.4, 6),
                     "size": _num(o.get("size"), 1, 0.2, 3), "count": int(_num(o.get("count"), 1, 1, 8)), "float": o.get("float") is True}
                    for o in _list(w.get("objects"))[:14]
                    if isinstance(o, dict) and isinstance(o.get("name"), str) and (o["name"] in LIBRARY or o["name"] in objects)],
    }
    return out


def sanitize(d):
    """Cleans the free-form drawing parts (worlds, custom objects, custom creature) in place."""
    if not isinstance(d, dict) or not isinstance(d.get("worlds"), dict):
        return d
    objects = {k: clean_shapes(v) for k, v in (d.get("objects") or {}).items()} if isinstance(d.get("objects"), dict) else {}
    d["objects"] = {k: v for k, v in list(objects.items())[:12] if v}
    d["worlds"] = {k: clean_world(v, d["objects"]) for k, v in list(d["worlds"].items())[:5] if isinstance(v, dict)}
    c = d.get("creature")
    if isinstance(c, dict):
        eyes = [e for e in _list(c.get("eyes")) if isinstance(e, list) and len(e) == 2 and all(isinstance(n, (int, float)) for n in e)]
        shapes = clean_shapes(c.get("shapes"))
        d["creature"] = {"shapes": shapes, "eyes": eyes[:6]} if len(shapes) >= 3 else None
    else:
        d["creature"] = None
    for s in d.get("scenes") or []:
        if isinstance(s, dict):
            s["pose"] = _pick(s.get("pose"), POSES, "stand")
            if s.get("focus") not in LIBRARY and s.get("focus") not in d["objects"]:
                s["focus"] = None
    return d


def pick_setting(history):
    recent = " ".join(history[-12:]).lower()
    fresh = [s for s in SETTINGS if s.lower() not in recent]
    return random.choice(fresh or SETTINGS)


def build_prompt(history, setting=None):
    setting = setting or os.environ.get("SETTING") or pick_setting(history)
    system = (
        "You are a horror short-film writer, director AND set designer for a 60-second animated vertical YouTube Short. "
        "An animation engine draws exactly what you describe: you design every world (colours, land, sky, weather, objects) so the pictures match each sentence. "
        "Whatever a sentence mentions must be visible in that scene. "
        "Keep it PG-13: no gore, no real people or brands, nothing about suicide, self-harm, sexual content or hate. "
        "Plain, simple English, short sentences, quiet dread, a strong twist at the end. Reply with one compact JSON object only."
    )
    avoid = "; ".join(history[-30:]) if history else "none yet"
    user = f"""Write a new story set in: {setting}. Earlier stories to avoid repeating: {avoid}.

Return exactly this JSON shape:
{{
  "title": "2-4 words, max 28 characters",
  "tagline": "max 24 characters",
  "setting": "{setting}",
  "eyes": one of {EYES}, "melody": one of {MELODIES},
  "hero": {{"look": one of {LOOKS}, "hair": one of {HAIRS}, "outfit": one of {OUTFITS}}},
  "objects": {{"my-object": [shapes]}},
  "creature": {{"shapes": [8 to 20 shapes], "eyes": [[x,y],[x,y]]}},
  "worlds": {{"my-place": WORLD, "another-place": WORLD}},
  "scenes": [8 to 10 scenes],
  "youtube_title": "max 80 characters, no hashtags",
  "youtube_description": "2-3 sentences plus 5 hashtags including #Shorts",
  "tags": [6 to 10 short lowercase tags],
  "arabic": "3-4 sentences in Arabic summarizing the story and the twist"
}}

SHAPES draw one thing in a box: x from -50 to 50, y from 0 (ground) to -100 (top, negative is up). Colours are "#rrggbb". Formats:
["rect",x,y,width,height,colour] ["circle",x,y,r,colour] ["ellipse",x,y,rx,ry,colour] ["poly",[x1,y1,x2,y2,x3,y3],colour] ["line",[x1,y1,x2,y2],thickness,colour] ["glow",x,y,r,colour]
Ready-made objects you can use by name without drawing: {" ".join(LIBRARY)}.
Draw your own in "objects" when the story needs something else.
"creature" is the monster of THIS story, drawn by you with the same shapes, fitting the setting.

WORLD = {{"sky":["#top","#bottom"], "ground":"#colour", "horizon": one of {HORIZONS}, "horizonColor":"#colour",
 "surface":"land" or "water" (open sea, hero is in a boat), "underwater":true/false, "stars":true/false,
 "bodies":[{{"kind": one of {BODIES}, "x":0-1, "y":0-0.45, "r":10-160, "color":"#colour"}}],
 "particles": one of {PARTICLES}, "ambience": one of {AMBIENCE}, "gear": one of {GEAR} (what the hero wears),
 "objects":[{{"name":"rock","x":-1 to 1,"depth":0.5 to 6 (bigger is farther),"size":0.3 to 3,"count":1-8,"float":false}}]}}
For an indoor place add "interior":"room" or "tunnel" with "wall" and "ceiling" colours.
Use colours bright enough to be seen on a phone.

SCENE = {{"loc": a key of "worlds", "mood": one of {MOODS}, "entity": "custom" or null, "light": one of {list(LIGHTS)},
 "action": one of {list(ACTIONS)}, "pose": one of {POSES} (the hero), "focus": object name shown close-up or null, "text": "narrated sentence"}}

RULES:
- 2 to 4 different worlds, 8 to 10 scenes in story order.
- "text" is one sentence, max {MAX_LINE} characters, no quotation marks, no emojis.
- If a sentence is about an item (a note, a radio, a chest), set "focus" to that object.
- First scene: entity null, action none. Then appear, approach (more than once), lights out.
- Exactly one scene has action "jump", the second to last one, with a short breathless line.
- Last scene: action "none", entity null, text is the twist in exactly 3 short lines separated by \\n, each max {MAX_FINAL} characters."""
    return system, user


def validate(d):
    errs = []
    sanitize(d)
    worlds = d.get("worlds") if isinstance(d.get("worlds"), dict) else {}
    ents_ok = dict(ENTS)
    if d.get("creature"):
        ents_ok["custom"] = "the creature drawn for this story"

    def need(k, typ, where=d):
        if not isinstance(where.get(k), typ):
            errs.append(f"{k} missing or wrong type")
            return False
        return True

    for k in ("title", "tagline", "youtube_title", "youtube_description", "arabic"):
        need(k, str)
    for k, allowed in (("eyes", EYES), ("melody", MELODIES)):
        if d.get(k) not in allowed:
            errs.append(f"{k} must be one of {allowed}")
    h = d.get("hero")
    if not isinstance(h, dict) or h.get("look") not in LOOKS or h.get("hair") not in HAIRS or h.get("outfit") not in OUTFITS:
        errs.append(f"hero needs look in {LOOKS}, hair in {HAIRS}, outfit in {OUTFITS}")
    sc = d.get("scenes")
    if not isinstance(sc, list) or not (8 <= len(sc) <= 10):
        errs.append("scenes must be a list of 8 to 10 objects")
    else:
        ents = set()
        for i, s in enumerate(sc):
            if not isinstance(s, dict):
                errs.append(f"scenes[{i}] must be an object")
                continue
            if s.get("loc") not in LOCS and s.get("loc") not in worlds:
                errs.append(f"scenes[{i}].loc must be a key of worlds: {list(worlds)}")
            if s.get("mood") not in MOODS:
                errs.append(f"scenes[{i}].mood must be one of {MOODS}")
            if s.get("light") not in LIGHTS:
                errs.append(f"scenes[{i}].light must be one of {list(LIGHTS)}")
            if s.get("action") not in ACTIONS:
                errs.append(f"scenes[{i}].action must be one of {list(ACTIONS)}")
            e = s.get("entity")
            if e is not None and e not in ents_ok:
                errs.append(f"scenes[{i}].entity must be null or one of {list(ents_ok)} (custom needs creature shapes)")
            if s.get("action") not in (None, "none") and e is None:
                errs.append(f"scenes[{i}] has an action but no entity")
            if e:
                ents.add(e)
            t = s.get("text")
            if not isinstance(t, str) or not t.strip():
                errs.append(f"scenes[{i}].text empty")
                continue
            if i < len(sc) - 1:
                if "\n" in t or len(t) > MAX_LINE:
                    errs.append(f"scenes[{i}].text must be one line of max {MAX_LINE} characters (now {len(t)})")
            else:
                parts = t.split("\n")
                if len(parts) != 3 or any(not p.strip() or len(p) > MAX_FINAL for p in parts):
                    errs.append(f"last scene text must be exactly 3 lines of max {MAX_FINAL} characters separated by \\n")
        if len({str(s.get("loc")) for s in sc if isinstance(s, dict)}) < 2:
            errs.append("use at least 2 different places")
        if len(ents) > 1:
            errs.append("use one creature for the whole story")
        jumps = [i for i, s in enumerate(sc) if isinstance(s, dict) and s.get("action") == "jump"]
        if jumps != [len(sc) - 2]:
            errs.append("exactly one jump scene, and it must be the second to last scene")
        last = sc[-1] if isinstance(sc[-1], dict) else {}
        if last.get("action") != "none" or last.get("entity") is not None:
            errs.append("last scene must have action none and entity null")
    if isinstance(d.get("title"), str) and not (2 <= len(d["title"]) <= 28):
        errs.append("title length must be 2-28")
    if isinstance(d.get("tagline"), str) and not (1 <= len(d["tagline"]) <= 24):
        errs.append("tagline length must be 1-24")
    if isinstance(d.get("youtube_title"), str) and not (3 <= len(d["youtube_title"]) <= 80):
        errs.append("youtube_title length must be 3-80")
    if not isinstance(d.get("tags"), list) or not (3 <= len(d.get("tags", [])) <= 12) or not all(isinstance(t, str) for t in d.get("tags", [])):
        errs.append("tags must be 3-12 strings")
    if isinstance(d.get("arabic"), str) and not re.search(r"[؀-ۿ]", d["arabic"]):
        errs.append("arabic must be written in Arabic")
    blob = json.dumps(d, ensure_ascii=False)
    if BANNED.search(blob):
        errs.append("contains a banned topic")
    if re.search(r"[\U0001F300-\U0001FAFF☀-➿]", blob):
        errs.append("no emojis")
    return errs


def to_story(d):
    desc = d["youtube_description"].strip()
    if "#Shorts" not in desc:
        desc += "\n\n#Shorts"
    story = {
        "template": "story-engine",
        "title": d["title"].strip(),
        "tagline": d["tagline"].strip(),
        "eyes": d["eyes"], "melody": d["melody"], "hero": d["hero"],
        "scenes": [{"loc": s["loc"], "mood": s["mood"], "entity": s.get("entity"), "light": s["light"],
                    "action": s["action"], "pose": s.get("pose", "stand"), "focus": s.get("focus"),
                    "text": s["text"].strip()} for s in d["scenes"]],
        "youtube": {
            "title": (d["youtube_title"].strip() + " #Shorts")[:100],
            "description": desc + "\n\nAn original animated horror short.",
            "tags": [t.strip().lower() for t in d["tags"]][:12],
        },
        "arabic": d["arabic"].strip(),
    }
    for k in ("setting", "worlds", "objects", "creature"):
        if d.get(k):
            story[k] = d[k]
    return story


def call_groq(messages):
    body = json.dumps({
        "model": MODEL, "messages": messages, "temperature": 0.95, "max_tokens": 6000,
        "response_format": {"type": "json_object"},
    }).encode()
    req = urllib.request.Request(API, body, {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + os.environ["GROQ_API_KEY"],
        "User-Agent": "story-bot/1.0",
    })
    for wait in (65, 65, None):  # the free tier limits tokens per minute
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read())["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            if e.code == 429 and wait:
                print(f"[gen] rate limited, waiting {wait}s")
                time.sleep(wait)
                continue
            raise RuntimeError(f"Groq HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")


def generate(history, tries=3):
    mock = os.environ.get("GEN_MOCK")
    if mock:
        d = json.load(open(mock, encoding="utf-8"))
        errs = validate(d)
        if errs:
            raise RuntimeError("mock story invalid: " + "; ".join(errs))
        return to_story(d)
    if not os.environ.get("GROQ_API_KEY"):
        raise RuntimeError("GROQ_API_KEY is not set")
    system, user = build_prompt(history)
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    last = ""
    for attempt in range(1, tries + 1):
        raw = call_groq(messages)
        try:
            d = json.loads(raw)
            errs = validate(d)
            if not errs and not d.get("worlds"):
                errs = ["design your own worlds"]
        except json.JSONDecodeError as e:
            d, errs = None, [f"not valid JSON: {e}"]
        except (TypeError, ValueError, KeyError, AttributeError, IndexError) as e:
            d, errs = None, [f"wrong JSON structure, follow the shape exactly: {e}"]
        if not errs:
            print(f"[gen] story accepted on try {attempt}: {d['title']}")
            return to_story(d)
        last = "; ".join(errs)
        print(f"[gen] try {attempt} rejected: {last}")
        messages += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": "Fix these problems and return the full JSON again: " + last}]
    raise RuntimeError("story generation failed 3 times: " + last)


if __name__ == "__main__":
    print(json.dumps(generate([]), indent=2, ensure_ascii=False))
