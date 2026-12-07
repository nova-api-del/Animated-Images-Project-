"""Generate a horror story and map every beat to a location-aware animated scene. Engine build: 2."""
import datetime
import hashlib
import json
import os
import pathlib
import random
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "stories" / "scene-engine" / "index.html"
OUT = ROOT / "stories"

SETTINGS = [
    {"place":"ship","name":"abandoned ship","hero":"a night guard","opening":"A night guard woke up aboard an abandoned ship drifting far from shore.","rule":"The captain's log said: never answer anyone calling from below deck.","threat":"Wet footsteps climbed the stairs, although the sea around the ship was perfectly still.","escalation":"The radio crackled, and the voice on it sounded exactly like the guard.","ending":"At sunrise, rescuers found the ship empty. The radio was still transmitting his voice from beneath the ocean."},
    {"place":"hospital","name":"closed hospital","hero":"a young cleaner","opening":"A young cleaner accepted one final shift at a hospital that had been closed for years.","rule":"The old nurse warned: if room  nine calls, do not look through its window.","threat":"A patient-shaped shadow appeared behind the glass of the sealed room.","escalation":"The elevator opened by itself, revealing a corridor that was not on the building plan.","ending":"The cleaner escaped outside, then saw the hospital lights switch on one floor at a time behind them."},
    {"place":"forest","name":"black forest","hero":"a lost hiker","opening":"A lost hiker found a cabin deep inside a forest where no birds ever sang.","rule":"A note on the door said: after dark, ignore any voice that knows your name.","threat":"A second set of footsteps began matching every step from just behind the trees.","escalation":"The cabin door opened, and the hiker saw their own muddy footprints leading inside.","ending":"At dawn, the search team found the cabin. The footprints came out of the woods, but none went back."},
    {"place":"city","name":"empty city","hero":"a taxi driver","opening":"A taxi driver entered a city where every window was lit but every street was empty.","rule":"The dispatcher warned: never stop for a passenger with no reflection.","threat":"A figure appeared in the rear-view mirror, although the back seat was empty.","escalation":"Every traffic light turned red, and the same passenger appeared at each crossing.","ending":"The taxi was found abandoned. Its meter was still running, counting a fare from the driver's home address."},
    {"place":"desert","name":"desert highway","hero":"a stranded traveller","opening":"A stranded traveller spotted a roadside motel in the middle of a desert that was not on any map.","rule":"The receptionist whispered: if you hear knocking from the mirror, keep your eyes closed.","threat":"A second reflection stood behind the traveller, moving a moment too late.","escalation":"The mirror began showing a storm outside, while the real desert remained silent.","ending":"The motel vanished by morning. Only the traveller's reflection remained in the broken glass."},
    {"place":"school","name":"abandoned school","hero":"a security guard","opening":"A security guard heard a school bell ring inside an abandoned building after midnight.","rule":"The caretaker's note said: never enter a classroom where the desks face the wall.","threat":"A chair scraped across the floor in the locked classroom at the end of the hall.","escalation":"The attendance list showed the guard's name beside tomorrow's date.","ending":"The police found every classroom empty except one desk, still warm, with the guard's ID on it."},
    {"place":"cave","name":"underground cave","hero":"a cave explorer","opening":"A cave explorer discovered a fresh set of footprints leading deeper underground.","rule":"The guide warned: if the echoes stop, do not make another sound.","threat":"A shape moved between the rocks, always appearing closer in the next flashlight beam.","escalation":"The explorer's radio played a recording of the same expedition, including words not spoken yet.","ending":"The rescue team found the radio at the entrance. Its battery was dead, but a voice kept whispering from it."},
    {"place":"house","name":"remote farmhouse","hero":"a babysitter","opening":"A babysitter arrived at a remote farmhouse where the child insisted there was someone in the attic.","rule":"The parents said: whatever happens, never count the footsteps overhead.","threat":"Slow footsteps crossed the ceiling, stopping directly above the babysitter.","escalation":"The child pointed at the staircase and whispered that the footsteps were coming down.","ending":"The parents returned to find the child asleep. The babysitter was missing, and the attic door was locked from inside."}
]

def scene_for(text, place, seed):
    s = text.lower()
    event = " ".join([
        "door" if re.search(r"door|room|window|motel|classroom|cabin", s) else "",
        "shadow" if re.search(r"shadow|figure|shape|passenger|reflection|someone", s) else "",
        "water" if re.search(r"sea|ocean|ship|wet|storm|rain", s) else "",
        "light" if re.search(r"light|flashlight|bell|radio|mirror|dark", s) else "",
        "run" if re.search(r"footstep|climb|walk|escape|deeper|coming down", s) else "",
        "creature" if re.search(r"voice|whisper|calling|echo|sang", s) else ""
    ]).strip() or text
    return {"text": text, "place": place, "event": event, "seed": seed}

def create_story():
    seed_text = os.environ.get("GITHUB_RUN_ID") or datetime.datetime.now(datetime.timezone.utc).isoformat()
    rng = random.Random(int(hashlib.sha256(seed_text.encode()).hexdigest()[:16], 16))
    setting = rng.choice(SETTINGS)
    title = "The " + setting["name"].title() + " Mystery"
    slug = "auto-" + hashlib.sha1(seed_text.encode()).hexdigest()[:10]
    folder = OUT / slug
    folder.mkdir(parents=True, exist_ok=False)

    beats = [
        setting["opening"],
        "The place felt abandoned, but small signs showed that someone had arrived only moments earlier.",
        setting["rule"],
        "At first, everything was quiet. Then a sound came from the one place nobody could see.",
        setting["threat"],
        "The exit was suddenly farther away than it had been a moment ago.",
        setting["escalation"],
        setting["ending"]
    ]
    scenes = [scene_for(line, setting["place"], i + rng.randrange(1000, 9999)) for i, line in enumerate(beats)]
    source = TEMPLATE.read_text(encoding="utf-8").replace("__SCENES_JSON__", json.dumps(scenes, ensure_ascii=False))
    (folder / "index.html").write_text(source, encoding="utf-8")
    meta = {
        "title": title + " #Shorts",
        "description": "\\n".join(beats) + "\\n\\nAn original animated horror short.\\n\\n#Shorts #horror #scarystories #animation",
        "tags": ["horror", "scary story", "shorts", "animation", setting["name"]]
    }
    (folder / "story.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    print("[ideas] generated story and scene plan:", title, "setting=", setting["place"], "slug=", slug)
    for i, sc in enumerate(scenes, 1):
        print(f"[scene {i}] place={sc['place']} event={sc['event']} text={sc['text']}")
    return slug

if __name__ == "__main__":
    print(create_story())
