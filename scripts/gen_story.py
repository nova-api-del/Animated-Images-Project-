"""Ask a free LLM (Groq) to write a new horror story as JSON for the haunted-hallway template.

The story is checked hard before it is accepted. If the model answers badly three times, this raises and
run.py falls back to a curated story, so a bad answer never reaches YouTube.

Env: GROQ_API_KEY (required), GROQ_MODEL (default llama-3.3-70b-versatile), GEN_MOCK (path to a JSON file, for tests).
"""
import json
import os
import re
import urllib.error
import urllib.request

API = "https://api.groq.com/openai/v1/chat/completions"
MODEL = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")

PALETTES = ["night-blue", "green-gloom", "violet", "warm-dusk"]
HAIRS = ["brown", "black", "auburn", "blonde"]
PAJAMAS = ["blue", "pink", "green", "yellow"]
EYES = ["white", "red", "green", "amber"]
MELODIES = ["lullaby", "minor", "eerie"]

# (what the line is, max characters). The scene timing is fixed, so each line must fit its slot.
SLOTS = [
    ("1. Opening: a girl and the one thing she always does at bedtime", 56),
    ("2. Setup: a rule someone gave her (first half)", 40),
    ("3. The rule itself, said plainly", 46),
    ("4. Tonight something starts to go wrong (the hallway light flickers)", 46),
    ("5. Something is standing at the far end of the hallway", 58),
    ("6. Each time the light blinks it is closer", 58),
    ("7. She hides under the blanket, then the light goes out", 46),
    ("8. She hears it coming, step by step", 46),
    ("9. A tiny beat before the scare, a count or a whisper", 28),
    ("10. Final twist line in 3 short lines separated by \\n (revealing why the rule existed)", 0),
]
BANNED = re.compile(r"suicide|self[- ]harm|rape|kill yourself|nazi|racis|porn|nsfw|\bgore\b|dismember|torture", re.I)


def build_prompt(history):
    slot_text = "\n".join(f'  lines[{i}] = {d} (max {m} characters)' if m else f'  lines[{i}] = {d} (3 lines, each max 38 characters)'
                          for i, (d, m) in enumerate(SLOTS))
    system = (
        "You write original short horror stories for a 60-second animated YouTube Short. "
        "The animation is fixed: a girl asleep in her bedroom, a lit hallway outside her open door, "
        "a tall dark figure that appears at the end of the hallway and comes closer every time the light flickers, "
        "the light goes out, the door opens, a jump scare, then a twist ending. "
        "You only write the words and choose a look. Keep it PG-13: no gore, no violence shown, no real people or brands, "
        "nothing about suicide, self-harm, sexual content or hate. Plain, simple English, short sentences, quiet dread. "
        "The story must be about the rule/dark hallway/light idea, but the rule, the twist and the reason must be NEW and different from earlier stories. "
        "Reply with one JSON object only."
    )
    avoid = "; ".join(history[-30:]) if history else "none yet"
    user = f"""Write a new story. Earlier titles to avoid repeating in idea or wording: {avoid}.

Return exactly this JSON shape:
{{
  "title": "2-4 words, max 28 characters",
  "tagline": "max 24 characters, shown under the title at the end",
  "palette": one of {PALETTES},
  "hair": one of {HAIRS},
  "pajama": one of {PAJAMAS},
  "eyes": one of {EYES} (eye color of the figure),
  "melody": one of {MELODIES},
  "lines": [10 strings, one per slot, in order],
  "youtube_title": "max 80 characters, no hashtags",
  "youtube_description": "2-3 sentences plus 5 hashtags including #Shorts",
  "tags": [6 to 10 short lowercase tags],
  "arabic": "3-4 sentences in Arabic summarizing the whole story, including the ending twist"
}}

Slots for "lines":
{slot_text}

The girl's name is yours to choose; use the same name wherever she is named. Do not use emojis or quotation marks inside lines."""
    return system, user


def validate(d):
    errs = []

    def need(k, typ):
        if not isinstance(d.get(k), typ):
            errs.append(f"{k} missing or wrong type")
            return False
        return True

    for k in ("title", "tagline", "youtube_title", "youtube_description", "arabic"):
        need(k, str)
    for k, allowed in (("palette", PALETTES), ("hair", HAIRS), ("pajama", PAJAMAS), ("eyes", EYES), ("melody", MELODIES)):
        if d.get(k) not in allowed:
            errs.append(f"{k} must be one of {allowed}")
    if not need("lines", list) or len(d.get("lines", [])) != 10:
        errs.append("lines must be a list of exactly 10 strings")
    else:
        for i, ln in enumerate(d["lines"]):
            if not isinstance(ln, str) or not ln.strip():
                errs.append(f"lines[{i}] empty")
                continue
            if i < 9:
                if "\n" in ln:
                    errs.append(f"lines[{i}] must be one line")
                if len(ln) > SLOTS[i][1]:
                    errs.append(f"lines[{i}] too long ({len(ln)} > {SLOTS[i][1]})")
            else:
                parts = ln.split("\n")
                if len(parts) != 3 or any(not p.strip() or len(p) > 38 for p in parts):
                    errs.append("lines[9] must be exactly 3 non-empty lines of max 38 characters, separated by \\n")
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
        "template": "haunted-hallway",
        "title": d["title"].strip(),
        "tagline": d["tagline"].strip(),
        "palette": d["palette"], "hair": d["hair"], "pajama": d["pajama"], "eyes": d["eyes"], "melody": d["melody"],
        "lines": [s.strip() for s in d["lines"]],
        "youtube": {
            "title": (d["youtube_title"].strip() + " #Shorts")[:100],
            "description": desc + "\n\nAn original animated horror short.",
            "tags": [t.strip().lower() for t in d["tags"]][:12],
        },
        "arabic": d["arabic"].strip(),
    }


def call_groq(messages):
    body = json.dumps({
        "model": MODEL, "messages": messages, "temperature": 0.95, "max_tokens": 1500,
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
