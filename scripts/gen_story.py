"""Ask a free LLM (Groq) to write a new horror story AND direct its scenes for the story-engine template.

The model chooses, for every scene, the place, the creature, the lighting, the weather and what the creature does.
The result is checked hard. If the model answers badly three times this raises and run.py falls back to a curated story.

Env: GROQ_API_KEY (required), GROQ_MODEL (default llama-3.3-70b-versatile), GEN_MOCK (path to a JSON file, for tests).
"""
import json
import os
import re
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


def build_prompt(history):
    vocab = lambda d: "\n".join(f'  "{k}": {v}' for k, v in d.items())
    system = (
        "You are a horror short-film writer AND director for a 60-second animated vertical YouTube Short. "
        "You write original stories and you direct them scene by scene by choosing, for each scene, from a fixed set of places, creatures, lighting and actions "
        "that an animation engine can draw. The visuals are generated from YOUR choices, so make them fit the story: a story about a hospital must use hospital scenes, "
        "a story about a forest must use forest scenes, and so on. Vary the places and the creature across stories. "
        "Keep it PG-13: no gore, no real people or brands, nothing about suicide, self-harm, sexual content or hate. "
        "Plain, simple English, short sentences, quiet dread, a strong twist at the end. Reply with one JSON object only."
    )
    avoid = "; ".join(history[-30:]) if history else "none yet"
    user = f"""Write a new story. Earlier titles to avoid repeating in idea or wording: {avoid}.

PLACES (loc):
{vocab(LOCS)}
CREATURES (entity):
{vocab(ENTS)}
LIGHT (light): {json.dumps(LIGHTS)}
ACTIONS (action): {json.dumps(ACTIONS)}
MOODS (mood, colour grade and weather): {MOODS}

Return exactly this JSON shape:
{{
  "title": "2-4 words, max 28 characters",
  "tagline": "max 24 characters, shown at the end",
  "eyes": one of {EYES} (glow colour of the creature's eyes),
  "melody": one of {MELODIES},
  "hero": {{"look": one of {LOOKS}, "hair": one of {HAIRS}, "outfit": one of {OUTFITS}}},
  "scenes": [8 to 10 scene objects, see rules],
  "youtube_title": "max 80 characters, no hashtags",
  "youtube_description": "2-3 sentences plus 5 hashtags including #Shorts",
  "tags": [6 to 10 short lowercase tags],
  "arabic": "3-4 sentences in Arabic summarizing the whole story, including the ending twist"
}}

Each scene object: {{"loc": ..., "mood": ..., "entity": creature or null, "light": ..., "action": ..., "text": "the narrated sentence"}}

RULES for scenes:
- 8 to 10 scenes, in story order. Use at least 3 different places.
- "text" is one sentence, max {MAX_LINE} characters, no quotation marks, no emojis. It is read aloud while the scene plays.
- Open calm: first scene has entity null and action none. Build tension: appear -> approach (more than once) -> lights out.
- Exactly one scene has action "jump" and it must be the second to last scene. Its text is a short breathless line.
- The last scene: action "none", entity null, and its text is the twist in exactly 3 short lines separated by \\n, each max {MAX_FINAL} characters.
- If action is not "none", entity must be one creature. Keep the same creature for the whole story.
- Use the same hero name wherever someone is named."""
    return system, user


def validate(d):
    errs = []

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
            if s.get("loc") not in LOCS:
                errs.append(f"scenes[{i}].loc must be one of {list(LOCS)}")
            if s.get("mood") not in MOODS:
                errs.append(f"scenes[{i}].mood must be one of {MOODS}")
            if s.get("light") not in LIGHTS:
                errs.append(f"scenes[{i}].light must be one of {list(LIGHTS)}")
            if s.get("action") not in ACTIONS:
                errs.append(f"scenes[{i}].action must be one of {list(ACTIONS)}")
            e = s.get("entity")
            if e is not None and e not in ENTS:
                errs.append(f"scenes[{i}].entity must be null or one of {list(ENTS)}")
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
        if len({s.get("loc") for s in sc if isinstance(s, dict)}) < 3:
            errs.append("use at least 3 different places")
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
    return {
        "template": "story-engine",
        "title": d["title"].strip(),
        "tagline": d["tagline"].strip(),
        "eyes": d["eyes"], "melody": d["melody"], "hero": d["hero"],
        "scenes": [{"loc": s["loc"], "mood": s["mood"], "entity": s.get("entity"), "light": s["light"],
                    "action": s["action"], "text": s["text"].strip()} for s in d["scenes"]],
        "youtube": {
            "title": (d["youtube_title"].strip() + " #Shorts")[:100],
            "description": desc + "\n\nAn original animated horror short.",
            "tags": [t.strip().lower() for t in d["tags"]][:12],
        },
        "arabic": d["arabic"].strip(),
    }


def call_groq(messages):
    body = json.dumps({
        "model": MODEL, "messages": messages, "temperature": 0.95, "max_tokens": 2500,
        "response_format": {"type": "json_object"},
    }).encode()
    req = urllib.request.Request(API, body, {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + os.environ["GROQ_API_KEY"],
        "User-Agent": "story-bot/1.0",
    })
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read())["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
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
        except json.JSONDecodeError as e:
            d, errs = None, [f"not valid JSON: {e}"]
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
