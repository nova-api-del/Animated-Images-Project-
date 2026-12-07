"""Narration. Kokoro (open source, runs on the free GitHub CPU) first, Edge-TTS if Kokoro fails.

Each caption becomes one clip placed at its start time. A clip longer than its slot is sped up (max 1.3x)
so it never runs into the next line. Returns (wav_path, engine_name).
"""
import asyncio
import json
import os
import subprocess
import tempfile
import urllib.request

MODELS_DIR = os.environ.get("MODELS_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models"))
BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
MODEL_URLS = [BASE + "model-files-v1.0/kokoro-v1.0.int8.onnx", BASE + "model-files-v1.1/kokoro-v1.0.int8.onnx",
              BASE + "model-files-v1.0/kokoro-v1.0.onnx", BASE + "model-files-v1.1/kokoro-v1.0.onnx"]
VOICES_URLS = [BASE + "model-files-v1.0/voices-v1.0.bin", BASE + "model-files-v1.1/voices-v1.0.bin"]
PREFERRED_VOICES = ["bm_george", "am_michael", "bm_lewis", "am_adam"]


def _download(urls, dest, min_bytes):
    if os.path.exists(dest) and os.path.getsize(dest) >= min_bytes:
        return dest
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    last = None
    for u in urls:
        try:
            print("[tts] downloading", u)
            urllib.request.urlretrieve(u, dest + ".part")
            if os.path.getsize(dest + ".part") >= min_bytes:
                os.replace(dest + ".part", dest)
                return dest
        except Exception as exc:
            last = exc
    raise RuntimeError(f"could not download model file {os.path.basename(dest)}: {last}")


def _duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", path],
                         capture_output=True, text=True, check=True).stdout
    return float(json.loads(out)["format"]["duration"])


def _kokoro_clips(caps, tmp):
    import soundfile as sf
    from kokoro_onnx import Kokoro

    model = _download(MODEL_URLS, os.path.join(MODELS_DIR, "kokoro.onnx"), 50_000_000)
    voices = _download(VOICES_URLS, os.path.join(MODELS_DIR, "voices.bin"), 1_000_000)
    k = Kokoro(model, voices)
    avail = list(k.get_voices())
    voice = os.environ.get("TTS_VOICE") or next((v for v in PREFERRED_VOICES if v in avail), None) \
        or next((v for v in avail if v.startswith(("bm_", "am_"))), avail[0])
    print("[tts] kokoro voice:", voice)
    items = []
    for i, c in enumerate(caps):
        text = c[2].replace("\n", " ... ")
        samples, sr = k.create(text, voice=voice, speed=0.8, lang="en-gb" if voice.startswith("b") else "en-us")
        path = os.path.join(tmp, f"n{i}.wav")
        sf.write(path, samples, sr)
        items.append((c[0], c[1], path))
    return items, "kokoro:" + voice


def _edge_clips(caps, tmp):
    import edge_tts
    voice = os.environ.get("TTS_VOICE") or "en-US-GuyNeural"

    async def run():
        out = []
        for i, c in enumerate(caps):
            path = os.path.join(tmp, f"n{i}.mp3")
            await edge_tts.Communicate(c[2].replace("\n", " ... "), voice, rate="-15%", pitch="-12Hz").save(path)
            out.append((c[0], c[1], path))
        return out
    return asyncio.run(run()), "edge:" + voice


def _eleven_clips(caps, tmp):
    """Optional, best quality. Needs ELEVENLABS_API_KEY (a paid or free ElevenLabs account); uses its credits."""
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        raise RuntimeError("ELEVENLABS_API_KEY is not set")
    voice = os.environ.get("ELEVENLABS_VOICE_ID", "pNInz6obpgDQGcFmaJgB")
    items = []
    for i, c in enumerate(caps):
        body = json.dumps({"text": c[2].replace("\n", " ... "), "model_id": "eleven_multilingual_v2",
                           "voice_settings": {"stability": 0.55, "similarity_boost": 0.8, "style": 0.35}}).encode()
        req = urllib.request.Request(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=mp3_44100_128", body,
            {"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"})
        path = os.path.join(tmp, f"n{i}.mp3")
        with urllib.request.urlopen(req, timeout=90) as r, open(path, "wb") as f:
            f.write(r.read())
        items.append((c[0], c[1], path))
    return items, "elevenlabs:" + voice


def make_narration(caps, out_wav):
    engines = [_eleven_clips, _kokoro_clips, _edge_clips] if os.environ.get("ELEVENLABS_API_KEY") else [_kokoro_clips, _edge_clips]
    pick = os.environ.get("TTS_ENGINE", "auto")
    if pick == "eleven":
        engines = [_eleven_clips]
    elif pick == "edge":
        engines = [_edge_clips]
    elif pick == "kokoro":
        engines = [_kokoro_clips]
    errors = []
    with tempfile.TemporaryDirectory() as tmp:
        items, engine = None, None
        for fn in engines:
            try:
                items, engine = fn(caps, tmp)
                break
            except Exception as exc:
                errors.append(f"{fn.__name__}: {exc}")
                print("[tts] engine failed:", errors[-1])
        if not items:
            raise RuntimeError("no narrator worked: " + " | ".join(errors))

        cmd = ["ffmpeg", "-y", "-loglevel", "error"]
        for _s, _e, p in items:
            cmd += ["-i", p]
        parts = []
        for i, (start, end, p) in enumerate(items):
            slot = max(1.0, end - start + 0.6)
            dur = _duration(p)
            tempo = min(1.3, dur / slot) if dur > slot else 1.0
            ms = int((start + 0.15) * 1000)
            f = f"[{i}:a]" + (f"atempo={tempo:.3f}," if tempo > 1.01 else "") + f"adelay={ms}|{ms}[s{i}]"
            parts.append(f)
        mix = "".join(f"[s{i}]" for i in range(len(items)))
        parts.append(f"{mix}amix=inputs={len(items)}:duration=longest:normalize=0,aecho=0.8:0.5:60|120:0.22|0.1,equalizer=f=180:t=q:w=1:g=3,highpass=f=70,lowpass=f=7000[a]")
        cmd += ["-filter_complex", ";".join(parts), "-map", "[a]", "-ar", "44100", "-ac", "1", out_wav]
        subprocess.run(cmd, check=True)
    return out_wav, engine
