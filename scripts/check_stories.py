"""Check every story file against the template's limits (each line must fit its time slot). Run before committing stories."""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
LIMITS = [56, 40, 46, 46, 58, 58, 46, 46, 28]
PALETTES = {"night-blue", "green-gloom", "violet", "warm-dusk"}
HAIRS = {"brown", "black", "auburn", "blonde"}
PAJAMAS = {"blue", "pink", "green", "yellow"}
EYES = {"white", "red", "green", "amber"}
MELODIES = {"lullaby", "minor", "eerie"}


def check(d):
    if d.get("template") == "cinema":
        return [] if d.get("title") and d.get("shots") and all(s.get("shot") and s.get("dur", 0) > 0 for s in d["shots"]) else ["cinema story needs a title and shots"]
    if d.get("template") == "story-engine":
        import sys
        sys.path.insert(0, str(ROOT / "scripts"))
        import gen_story
        return gen_story.validate({**d, "youtube_title": d.get("youtube", {}).get("title", "x")[:80], "youtube_description": d.get("youtube", {}).get("description", ""), "tags": d.get("youtube", {}).get("tags", [])})
    e = []
    for k, allowed in (("palette", PALETTES), ("hair", HAIRS), ("pajama", PAJAMAS), ("eyes", EYES), ("melody", MELODIES)):
        if d.get(k) not in allowed:
            e.append(f"{k} must be one of {sorted(allowed)}")
    if not 2 <= len(d.get("title", "")) <= 28:
        e.append("title must be 2-28 characters")
    if not 1 <= len(d.get("tagline", "")) <= 24:
        e.append("tagline must be 1-24 characters")
    lines = d.get("lines", [])
    if len(lines) != 10:
        e.append("lines must have exactly 10 items")
    else:
        for i, ln in enumerate(lines[:9]):
            if "\n" in ln or not ln.strip() or len(ln) > LIMITS[i]:
                e.append(f"lines[{i}] is empty, has a newline, or is longer than {LIMITS[i]} ({len(ln)})")
        parts = lines[9].split("\n")
        if len(parts) != 3 or any(not p.strip() or len(p) > 38 for p in parts):
            e.append("lines[9] must be 3 lines of at most 38 characters, separated by a newline")
    yt = d.get("youtube", {})
    if not (yt.get("title") and yt.get("description") and len(yt.get("tags", [])) >= 3):
        e.append("youtube needs title, description and at least 3 tags")
    if len(yt.get("title", "")) > 100:
        e.append("youtube title is longer than 100")
    if not re.search(r"[؀-ۿ]", d.get("arabic", "")):
        e.append("arabic summary is missing")
    return e


if __name__ == "__main__":
    bad = 0
    queue = json.loads((ROOT / "queue.json").read_text())
    for f in sorted((ROOT / "stories").glob("*.json")):
        errs = check(json.loads(f.read_text(encoding="utf-8")))
        print(("FAIL " if errs else "ok   ") + f.name)
        for x in errs:
            print("     -", x)
        bad += bool(errs)
    for n in queue["order"]:
        if not (ROOT / "stories" / f"{n}.json").exists():
            print("FAIL queue.json lists a missing story:", n)
            bad += 1
    sys.exit(1 if bad else 0)
