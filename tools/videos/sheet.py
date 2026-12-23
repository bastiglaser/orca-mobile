#!/usr/bin/env python3
"""Kontaktbögen (Standbilder alle ~N Sekunden) aus den fertigen Videos – zur schnellen Sichtprüfung."""
import subprocess
import sys
from pathlib import Path

from PIL import Image

out = Path(sys.argv[1])
for mp4 in sorted(out.glob("*.mp4")):
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp4)],
                               capture_output=True, text=True, check=True).stdout)
    n = 12
    ims = []
    for i in range(n):
        t = dur * (i + 0.5) / n
        png = out / f"_f{i}.png"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(mp4), "-frames:v", "1", "-vf", "scale=640:-1", str(png)], check=True)
        ims.append(Image.open(png))
    w, h = ims[0].size
    sheet = Image.new("RGB", (w * 3, h * 4))
    for i, im in enumerate(ims):
        sheet.paste(im, ((i % 3) * w, (i // 3) * h))
    sheet.save(out / f"{mp4.stem}-bogen.jpg", quality=80)
    for i in range(n):
        (out / f"_f{i}.png").unlink()
    print(mp4.name, round(dur), "s")
