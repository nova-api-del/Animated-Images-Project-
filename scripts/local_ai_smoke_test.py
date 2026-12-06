"""Smoke-test fully local, keyless story writing and Kokoro narration.

Both models are downloaded at runtime. No API key or paid hosted inference is used.
This deliberately creates a plan/audio sample only; it does not alter the production
story queue or publish anything.
"""
import json
import os
import pathlib
import re
import requests

from huggingface_hub import hf_hub_download
from llama_cpp import Llama
from kokoro_onnx import Kokoro
import soundfile as sf

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
OUT.mkdir(exist_ok=True)


def generate_plan():
    print("[AI] Downloading Qwen3-0.6B GGUF (no API key)...", flush=True)
    model_path = hf_hub_download(
        repo_id="ggml-org/Qwen3-0.6B-GGUF",
        filename="Qwen3-0.6B-Q4_0.gguf",
    )
    llm = Llama(
        model_path=model_path,
        n_ctx=4096,
        n_threads=max(2, min(4, os.cpu_count() or 2)),
        verbose=False,
    )
    prompt = """Create an original English horror short plan for a vertical animated video.
Return ONLY valid JSON with this exact structure:
{
  "title": "short title",
  "logline": "one sentence hook",
  "description": "YouTube description with relevant hashtags",
  "tags": ["horror", "shorts"],
  "scenes": [
    {
      "start": 0,
      "end": 7,
      "visual_description": "clear visual direction for the animator",
      "narration": "spoken English narration",
      "caption": "short readable on-screen caption"
    }
  ]
}
Create 8 scenes covering about 55 seconds. Each scene must have distinct visual direction,
continuous story logic, escalating suspense, and a strong final twist. Keep narration natural,
original, concise, and suitable for a general audience. Do not include markdown fences."""
    response = llm.create_chat_completion(
        messages=[
            {"role": "system", "content": "You are a professional horror short-film writer and storyboard artist. Output valid JSON only."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.85,
        max_tokens=1800,
    )
    content = response["choices"][0]["message"]["content"].strip()
    content = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", content)
    start, end = content.find("{"), content.rfind("}")
    if start < 0 or end <= start:
        raise RuntimeError("Qwen did not return a JSON story plan: " + content[:500])
    data = json.loads(content[start:end + 1])
    if not isinstance(data.get("scenes"), list) or len(data["scenes"]) < 4:
        raise RuntimeError("Generated story plan is missing its scenes.")
    (OUT / "ai_story_plan.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"[AI] Story plan ready: {data.get('title', 'Untitled')} / {len(data['scenes'])} scenes")
    return data


def download(url, destination):
    destination = pathlib.Path(destination)
    if destination.exists() and destination.stat().st_size > 1_000_000:
        return str(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    print(f"[TTS] Downloading {destination.name}...", flush=True)
    with requests.get(url, stream=True, timeout=90) as response:
        response.raise_for_status()
        with destination.open("wb") as f:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)
    return str(destination)


def generate_voice(data):
    cache = pathlib.Path.home() / ".cache" / "animated-images-kokoro"
    model = download(
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
        cache / "kokoro-v1.0.onnx",
    )
    voices = download(
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
        cache / "voices-v1.0.bin",
    )
    text = " ".join(str(scene.get("narration", "")).strip() for scene in data["scenes"])
    tts = Kokoro(model, voices)
    try:
        audio, sample_rate = tts.create(
            text[:3500],
            voice="am_adam",
            speed=0.92,
            lang="en-us",
        )
        sf.write(OUT / "kokoro_test.wav", audio, sample_rate, subtype="PCM_16")
    finally:
        close = getattr(getattr(tts, "voices", None), "close", None)
        if callable(close):
            close()
    print("[TTS] Kokoro narration sample ready.")


if __name__ == "__main__":
    plan = generate_plan()
    generate_voice(plan)
