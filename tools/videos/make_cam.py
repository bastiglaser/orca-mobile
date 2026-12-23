#!/usr/bin/env python3
"""Zeichnet ein Platzhalter-Kamerabild „leere Druckplatte“ (für den Simulator im Erklärvideo, kein echtes Foto)."""
import random
import sys

from PIL import Image, ImageDraw, ImageFilter

W, H = 640, 360
im = Image.new("RGB", (W, H), (28, 30, 34))
d = ImageDraw.Draw(im)
for y in range(H):  # Rückwand mit leichtem Verlauf
    g = int(36 + 22 * (1 - y / H))
    d.line([(0, y), (W, y)], fill=(g, g + 2, g + 6))
# Druckplatte (Trapez), Textur
d.polygon([(150, 150), (490, 150), (600, 330), (40, 330)], fill=(176, 160, 128))
random.seed(3)
for _ in range(2500):
    x, y = random.randint(40, 600), random.randint(150, 330)
    if d.im.getpixel((x, y))[0] > 150:
        c = random.randint(150, 195)
        d.point((x, y), fill=(c, c - 14, c - 44))
d.polygon([(150, 150), (490, 150), (505, 168), (135, 168)], fill=(70, 72, 80))  # hintere Kante
d.rectangle([0, 330, W, H], fill=(20, 22, 26))
d.rectangle([20, 60, 36, 330], fill=(58, 62, 70))  # Rahmen links
d.rectangle([604, 60, 620, 330], fill=(58, 62, 70))
d.rectangle([20, 52, 620, 66], fill=(64, 68, 76))
im = im.filter(ImageFilter.GaussianBlur(0.8))
im.save(sys.argv[1], quality=88)
