#!/usr/bin/env python3
"""Sprachausgabe mit Piper (Stimme Thorsten) für jedes Segment aus narration.json."""
import json
import subprocess
import sys
import wave
from pathlib import Path

model = sys.argv[1]
base = Path(sys.argv[2] if len(sys.argv) > 2 else "video")
out = base / "tts"
out.mkdir(parents=True, exist_ok=True)
segs = json.loads((base / "narration.json").read_text(encoding="utf-8"))
try:
    from piper import PiperVoice
    voice = PiperVoice.load(model)
except Exception as e:  # noqa: BLE001
    print("Python-API nicht nutzbar:", e)
    voice = None
for i, scene in enumerate(segs):
    for k, text in enumerate(scene):
        wav = out / f"s{i:02d}_{k}.wav"
        if voice is not None:
            with wave.open(str(wav), "wb") as w:
                voice.synthesize_wav(text, w)
        else:
            subprocess.run(["piper", "-m", model, "-f", str(wav)], input=text.encode(), check=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-c:a", "flac", str(wav.with_suffix(".flac"))], check=True)
        wav.unlink()
        print(i, k, "ok")
