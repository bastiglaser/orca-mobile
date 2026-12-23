#!/usr/bin/env python3
"""Sprachausgabe mit Piper (Stimme Thorsten): ein WAV je Schlüssel aus narration.py → <out>/<schlüssel>.wav"""
import subprocess
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from narration import N, SPOKEN  # noqa: E402

model, out = sys.argv[1], Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
voice = None
try:
    from piper import PiperVoice
    voice = PiperVoice.load(model)
except Exception as e:  # noqa: BLE001
    print("Python-API nicht nutzbar:", e)
for key, text in N.items():
    text = SPOKEN.get(key, text)
    wav = out / f"{key}.wav"
    if voice is not None:
        with wave.open(str(wav), "wb") as w:
            voice.synthesize_wav(text, w)
    else:
        subprocess.run(["piper", "-m", model, "-f", str(wav)], input=text.encode(), check=True)
    print(key, "ok")
