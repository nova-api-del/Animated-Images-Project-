"""Offline combinatorial horror idea generator. No API key or paid service needed."""
import datetime
import hashlib
import json
import os
import pathlib
import random
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = ROOT / "stories" / "hallway-light"
OUT = ROOT / "stories"

OPENERS = [
    "Mia heard three knocks from the hallway.",
    "At midnight, the baby monitor whispered her name.",
    "The hallway camera showed someone standing behind her.",
    "Every night, the bedroom door opened a little wider.",
    "A voice from the dark asked Mia to come outside.",
    "The night-light began casting two shadows.",
    "Someone was humming her lullaby in the empty hall.",
    "Her reflection waved after she stopped moving.",
    "The family photo changed while she watched.",
    "A tiny hand slid a note under the bedroom door.",
    "The footsteps stopped whenever she held her breath.",
    "The hallway clock began counting backwards."
]
RULES = [
    "Her mother had warned her: never answer after midnight.",
    "There was one rule: never look into the dark hallway.",
    "She was told never to open the door twice.",
    "The night-light had to stay on until sunrise.",
    "If she heard her name, she had to stay completely still.",
    "She must never count the footsteps."
]
THREATS = [
    "A tall shape appeared at the far end of the hall.",
    "The shadow moved closer every time the bulb flickered.",
    "The doorknob slowly turned from the other side.",
    "Two pale eyes appeared beneath the door.",
    "The footsteps were now coming from inside her room.",
    "A second shadow appeared beside her own."
]
ESCALATIONS = [
    "Then the light went out for exactly three seconds.",
    "The voice repeated a secret only her mother knew.",
    "The door opened, but nobody was there.",
    "Something scratched the wood from the inside.",
    "The hallway became silent. Even the clock stopped.",
    "A whisper came from directly behind her."
]
ENDINGS = [
    "The door opened. Her mother was still asleep.\nSo who had just called her name?",
    "In the morning, the hallway was empty.\nBut the footprints ended beside her bed.",
    "She turned on the light.\nHer shadow stayed in the dark.",
    "Her mother said she never left the bedroom.\nThen who had been holding Mia's hand?",
    "The footsteps stopped.\nThen something under the bed whispered: your turn.",
    "The light came back on.\nBut now there were two Mias in the mirror."
]
TITLES = [
    "The Last Flicker", "Someone in the Hall", "The Room Wasn't Empty",
    "The Voice at Midnight", "Don't Open the Door", "The Second Shadow",
    "The Light Behind You", "The Footsteps Upstairs"
]

def create_story():
    seed_text = os.environ.get("GITHUB_RUN_ID") or datetime.datetime.now(datetime.timezone.utc).isoformat()
    rng = random.Random(int(hashlib.sha256(seed_text.encode()).hexdigest()[:16], 16))
    opening = rng.choice(OPENERS)
    rule = rng.choice(RULES)
    threat = rng.choice(THREATS)
    escalation = rng.choice(ESCALATIONS)
    ending = rng.choice(ENDINGS)
    title = rng.choice(TITLES)
    slug = "auto-" + hashlib.sha1(seed_text.encode()).hexdigest()[:10]
    folder = OUT / slug
    folder.mkdir(parents=True, exist_ok=False)
    source = (BASE / "index.html").read_text(encoding="utf-8")
    source = source.replace("The Hallway Light", title).replace("Hallway Light", title)
    captions = [
        [0.5, 5.8, opening, 0],
        [7.2, 10.8, rule, 0],
        [11.2, 15.0, "Mia promised she would never break it.", 0],
        [15.4, 19.4, "But tonight, something was different.", 0],
        [22.0, 27.0, threat, 0],
        [29.0, 34.0, escalation, 0],
        [38.5, 43.0, "She hid beneath the blanket and held her breath.", 0],
        [45.0, 50.0, "Then she heard slow footsteps beside the bed.", 0],
        [50.6, 54.6, "It whispered: I know you're awake.", 0],
        [56.2, 61.4, ending, 1]
    ]
    source = re.sub(r"var CAPS=\[[\s\S]*?\];\nfunction wrapLine",
                    "var CAPS=" + json.dumps(captions, ensure_ascii=False) + ";\nfunction wrapLine",
                    source, count=1)
    (folder / "index.html").write_text(source, encoding="utf-8")
    meta = {
        "title": title + " #Shorts",
        "description": opening + "\n\nAn original animated horror short.\n\n#Shorts #horror #scarystories #animation #creepy",
        "tags": ["horror", "scary story", "shorts", "animation", "creepy", "nightmare"]
    }
    (folder / "story.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("[ideas] generated fresh story:", title, slug)
    return slug
