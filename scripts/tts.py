"""Narration: one Edge-TTS clip per caption, placed at the caption's start time, with a dark echo."""
import asyncio
import os
import subprocess
import tempfile

import edge_tts

VOICE = os.environ.get("TTS_VOICE", "en-US-GuyNeural")


async def _clips(caps, tmp):
    items = []
    for i, c in enumerate(caps):
        start, _end, text = c[0], c[1], c[2]
        path = os.path.join(tmp, f"n{i}.mp3")
        await edge_tts.Communicate(text.replace("\n", " "), VOICE, rate="-15%", pitch="-12Hz").save(path)
        items.append((start, path))
    return items


def make_narration(caps, out_wav):
    with tempfile.TemporaryDirectory() as tmp:
        items = asyncio.run(_clips(caps, tmp))
        cmd = ["ffmpeg", "-y", "-loglevel", "error"]
        for _, p in items:
            cmd += ["-i", p]
        parts = []
        for i, (start, _) in enumerate(items):
            ms = int((start + 0.15) * 1000)
            parts.append(f"[{i}:a]adelay={ms}|{ms}[s{i}]")
        mix = "".join(f"[s{i}]" for i in range(len(items)))
        parts.append(f"{mix}amix=inputs={len(items)}:duration=longest:normalize=0,aecho=0.8:0.55:70|140:0.25|0.12,lowpass=f=5500[a]")
        cmd += ["-filter_complex", ";".join(parts), "-map", "[a]", "-ar", "44100", "-ac", "1", out_wav]
        subprocess.run(cmd, check=True)
    return out_wav
