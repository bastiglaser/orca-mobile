#!/usr/bin/env python3
"""Nimmt die Anfänger-Videos auf (Playwright gegen einen laufenden Orca Server), legt die Sprachausgabe
(Thorsten, aus tts.py) darüber und schreibt MP4 + SRT.

  python3 tools/videos/record.py --base http://127.0.0.1:8765 --out /tmp/videos [--wavs wavs] [--only 1,2]
Reihenfolge wichtig: Folge 1 braucht einen frischen Server (Einrichtungsassistent), die anderen setzen den Drucker selbst.
Der simulierte Drucker (tests/mock_printer.py) muss laufen. Es werden keine echten Adressen gezeigt."""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
from narration import N  # noqa: E402
from stage import Stage  # noqa: E402

HERE = Path(__file__).parent
MODEL = "/tmp/vase.stl"
PRINTER = {"id": "centauri-carbon", "name": "Centauri Carbon", "type": "sdcp", "host": "127.0.0.1", "vendor": "Elegoo",
           "machine": "Elegoo Centauri Carbon 0.4 nozzle"}

TITLES = {
    "1": ("01-Einrichten", "Folge 1", "Einrichten", ["Add-on installieren", "App öffnen", "Drucker einrichten", "Leere Platte merken"]),
    "2": ("02-Erster-Druck", "Folge 2", "Dein erster Druck", ["Modell laden", "Anordnen", "Qualität wählen", "Slicen", "Vorschau prüfen", "Drucken"]),
    "3": ("03-Druck-ueberwachen", "Folge 3", "Druck überwachen", ["Status & Temperaturen", "Kamera", "Pause & Stopp", "Aufträge"]),
    "4": ("04-Hilfe-und-Tipps", "Folge 4", "Hilfe & Tipps", ["Tipps", "Schnellwahl", "Einstellungen", "Kalibrieren", "Mehr Hilfe"]),
}


def card(big, title, lines, code=None):
    c = f"<code>{code}</code>" if code else ""
    return f"<div class=big>{big}</div><b style='font-size:30px'>{title}</b><div style='margin-top:12px'>{'<br>'.join(lines)}</div>{c}"


def nav(st, view):
    st.tap(f"#bottomnav [data-view={view}]", after=1.0)


def seed(base):
    r = httpx.put(base + "/api/state", json={"printers": [PRINTER], "active_printer": PRINTER["id"], "setup_done": True, "plate": []}, timeout=30)
    r.raise_for_status()


def load_model(st):
    st.tap("[data-act=add]", after=0.8)
    with st.page.expect_file_chooser() as fc:
        st.tap("#modal-add [data-act=add-file]", after=0.2)
    fc.value.set_files(MODEL)
    st.app.wait_for_selector("#object-panel:not(.hidden)", timeout=30000)
    st.wait(1.0)


def slice_and_wait(st):
    st.tap("#btn-slice", after=0.5)
    st.app.wait_for_selector("#view-preview.active", timeout=300000)
    st.wait(1.5)


def start_print(st, fast=False):
    st.tap("[data-act=print]", after=1.0)
    st.app.wait_for_selector("#modal-check:not(.hidden), #modal-check[open]", timeout=30000)
    st.wait(1.5)


# ------------------------------------------------------------------ Folge 1
def v1(st):
    say = st.say
    st.head(*TITLES["1"][1:])
    st.mark(0)
    st.card(card("🧩", "Orca Mobile", ["Dein OrcaSlicer fürs Handy", "Läuft als Add-on in Home Assistant"]))
    say("v1.01"); say("v1.02")
    st.card(card("🏠", "Home Assistant", ["Einstellungen", "→ Apps", "→ App-Store"]))
    say("v1.03")
    st.card(card("⋮", "Repositorys", ["Oben rechts auf die drei Punkte", "→ Repositorys"]))
    say("v1.04")
    st.card(card("🔗", "Repository hinzufügen", ["Diese Adresse eintragen:"], "github.com/bastiglaser/orca-mobile"))
    say("v1.05")
    st.card(card("⬇️", "Orca Server", ["Im Store suchen", "→ Installieren", "→ Starten", "<small>Erster Start: ein paar Minuten</small>"]))
    say("v1.06")
    st.mark(1)
    st.card(card("📱", "Orca Mobile öffnen", ["In der Seitenleiste von Home Assistant", "oder per Android-App mit Adresse:"], "http://&lt;HA-IP&gt;:8765"))
    say("v1.07")
    st.mark(2)
    st.card(None)
    st.open_app()
    st.app.wait_for_selector("[data-v=Elegoo]", timeout=30000)
    say("v1.08")
    say("v1.09", lambda: st.tap("[data-v=Elegoo]", after=1.5))
    st.app.wait_for_selector("[data-m]")
    say("v1.10", lambda: st.tap(".item:has(b:text-is('Elegoo Centauri Carbon')) [data-m]:has-text('0.4')", after=1.2))
    st.app.wait_for_selector("#wz-name")

    def conn():
        st.type("#wz-name", "Centauri Carbon", after=0.3)
        st.type("#wz-host", "192.168.1.50", delay=110, after=0.3)
    say("v1.11", conn)
    def hints():
        st.point("[data-disc]", hold=1.0)
        st.point("[data-test]", hold=1.0)
    say("v1.12", hints)
    st.mark(3)
    def done():
        st.tap("[data-ok]", after=0.5)
        st.app.wait_for_selector("#sel-process", state="attached", timeout=30000)
        st.wait(2.5)
        nav(st, "jobs")
    say("v1.13", done)
    say("v1.14", lambda: st.point("[data-act=q-reference]", hold=2.0))
    st.card(card("✅", "Fertig eingerichtet", ["Weiter mit Folge 2:", "Dein erster Druck"]))
    say("v1.15")


# ------------------------------------------------------------------ Folge 2
def v2(st):
    say = st.say
    st.head(*TITLES["2"][1:])
    st.open_app()
    st.mark(0)
    say("v2.01"); say("v2.02")
    say("v2.03", lambda: load_model(st))
    say("v2.04", lambda: st.wait(1.5))
    st.mark(1)
    say("v2.05", lambda: st.tap("[data-act=arrange]", after=1.5))
    st.mark(2)
    def quality():
        st.tap("#quick-mode >> text=Max. Qualität", after=1.2)
        st.tap("#quick-mode >> text=Stabil", after=1.2)
        st.tap("#quick-mode >> text=Profil", after=0.8)
    say("v2.06", quality)
    say("v2.07", lambda: (st.app.locator("#quick-supports").scroll_into_view_if_needed(), st.point("#quick-supports", hold=1.5)))
    say("v2.08", lambda: st.point("#slots", hold=2.0))
    st.mark(3)
    st.say("v2.09", lambda: slice_and_wait(st))
    st.mark(4)
    say("v2.10", lambda: st.point("#pv-stats", hold=1.5))
    def layers():
        mx = int(st.app.evaluate("+document.querySelector('#layer-max').max"))
        for v in list(range(mx, max(mx // 5, 1), -max(mx // 14, 1))) + [mx]:
            st.app.evaluate("v => { const e = document.querySelector('#layer-max'); e.value = v; e.dispatchEvent(new Event('input')) }", v)
            st.wait(0.35)
    say("v2.11", layers)
    st.mark(5)
    say("v2.12", lambda: start_print(st))
    say("v2.13", lambda: st.wait(1.0))
    def confirm():
        st.tap("#mc-ok", after=0.8)
    say("v2.14", confirm)
    st.tap("[data-act=mc-go]", after=1.0)
    say("v2.15", lambda: st.wait(1.5))


# ------------------------------------------------------------------ Folge 3
def prep_print(browser, base):
    """Startet im Hintergrund (ohne Aufnahme) einen Druck am simulierten Drucker, damit Folge 3 etwas zeigt."""
    ctx = browser.new_context(viewport={"width": 390, "height": 844})
    pg = ctx.new_page()
    pg.goto(base)
    pg.wait_for_selector("#sel-process option", state="attached", timeout=30000)
    pg.set_input_files("#file-input", MODEL)
    pg.wait_for_selector("#object-panel:not(.hidden)", timeout=30000)
    pg.click("[data-act=deselect]")
    pg.click("#btn-slice")
    pg.wait_for_selector("#view-preview.active", timeout=300000)
    pg.click("[data-act=print]")
    pg.wait_for_selector("#modal-check:not(.hidden), #modal-check[open]", timeout=30000)
    time.sleep(1.5)
    pg.check("#mc-ok")
    pg.click("[data-act=mc-go]")
    time.sleep(3)
    ctx.close()


def v3(st):
    say = st.say
    st.head(*TITLES["3"][1:])
    st.open_app()
    nav(st, "device")
    st.mark(0)
    say("v3.01"); say("v3.02", lambda: st.point("#dev-progress", hold=1.5))
    say("v3.03", lambda: st.point("#heat-noz", hold=1.5))
    st.mark(1)
    say("v3.04", lambda: (st.tap("#cam-btn", after=2.0), st.point("#cam-full", hold=1.0)))
    st.mark(2)
    def pause():
        st.tap("[data-act=dev-pause]", after=1.2)
        st.tap("#dlg button[value=ok]", after=2.5)
        st.tap("[data-act=dev-resume]", after=1.0)
        if st.app.locator("#dlg[open]").count():
            st.tap("#dlg button[value=ok]", after=1.5)
    say("v3.05", pause)
    def stop():
        st.tap("[data-act=dev-stop]", after=1.5)
        st.tap("#dlg button[value=cancel]", after=0.8)
    say("v3.06", stop)
    say("v3.07", lambda: st.point("[data-act=dev-light]", hold=1.5))
    def more():
        st.tap("[data-act=dev-more]", after=2.5)
        st.tap("[data-act=dm-close]", after=0.6)
    say("v3.08", more)
    st.mark(3)
    say("v3.09", lambda: st.wait(1.0))
    say("v3.10", lambda: nav(st, "jobs"))
    say("v3.11", lambda: st.point("#q-list", hold=1.5))
    say("v3.12", lambda: st.point("[data-act=q-next]", hold=2.0))
    say("v3.13", lambda: st.wait(1.0))


# ------------------------------------------------------------------ Folge 4
def v4(st):
    say = st.say
    st.head(*TITLES["4"][1:])
    st.open_app()
    st.mark(0)
    def with_model():
        load_model(st)
        st.tap("[data-act=deselect]", after=0.5)
    say("v4.01", with_model)
    say("v4.02", lambda: st.tap("#slice-panel [data-act=help]", after=1.2))
    def scroll_help():
        st.app.evaluate("document.querySelector('#help-list').scrollBy({top: 260, behavior: 'smooth'})")
        st.wait(2.0)
        st.tap("[data-act=help-close]", after=0.6)
    say("v4.03", scroll_help)
    st.mark(1)
    def modes():
        st.tap("#quick-mode >> text=Max. Qualität", after=1.2)
        st.tap("#quick-mode >> text=Stabil", after=1.2)
        st.tap("#quick-mode >> text=Profil", after=0.6)
    say("v4.04", modes)
    st.mark(2)
    say("v4.05", lambda: (nav(st, "settings"), st.point("#set-type", hold=1.2)))
    def easy():
        st.point("#set-mode", hold=1.0)
        st.app.locator("#set-mode").select_option(label="Einfach")
        st.wait(1.5)
    say("v4.06", easy)
    say("v4.07", lambda: st.type("#set-search", "Naht", delay=140, after=1.0))
    st.mark(3)
    def calib():
        st.type("#set-search", "", after=0.2)
        nav(st, "prepare")
        st.top()
        st.tap("[data-act=calib]", after=1.2)
    say("v4.08", calib)
    say("v4.09", lambda: st.tap("#cal-kind button", after=1.5))
    say("v4.10", lambda: st.point("#cal-go", hold=2.0))
    def close_cal():
        st.tap("[data-act=cal-close]", after=0.6)
    close_cal()
    st.mark(4)
    st.card(card("📖", "Mehr Hilfe", ["Anleitung, FAQ, „Wo finde ich …?“", "im Ordner <b>docs</b> auf GitHub"], "github.com/bastiglaser/orca-mobile"))
    say("v4.11")
    say("v4.12", lambda: st.wait(1.0))


VIDEOS = {"1": v1, "2": v2, "3": v3, "4": v4}


# ------------------------------------------------------------------ Ausgabe
def srt_time(t):
    h, r = divmod(t, 3600); m, s = divmod(r, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int((s % 1) * 1000):03d}"


def finish(st, name, out, wavs, total):
    webm = st.close()
    cues = st.cues
    srt = []
    for i, (t, key, d) in enumerate(cues):
        end = min(t + d + 0.3, cues[i + 1][0] if i + 1 < len(cues) else 1e9)
        srt.append(f"{i + 1}\n{srt_time(t)} --> {srt_time(end)}\n{N[key]}\n")
    (out / f"{name}.srt").write_text("\n".join(srt), encoding="utf-8")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(webm)]
    have = [(t, k) for t, k, _ in cues if wavs and (wavs / f"{k}.wav").exists()]
    for _, k in have:
        cmd += ["-i", str(wavs / f"{k}.wav")]
    if have:
        parts = "".join(f"[{i + 1}:a]adelay={int(t * 1000 + 250)}|{int(t * 1000 + 250)}[a{i}];" for i, (t, _) in enumerate(have))
        mix = "".join(f"[a{i}]" for i in range(len(have))) + f"amix=inputs={len(have)}:normalize=0:dropout_transition=0,volume=0.85,alimiter=limit=0.9[aout]"
        cmd += ["-filter_complex", parts + mix, "-map", "0:v", "-map", "[aout]", "-c:a", "aac", "-b:a", "128k"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-pix_fmt", "yuv420p", "-r", "25", "-movflags", "+faststart", str(out / f"{name}.mp4")]
    subprocess.run(cmd, check=True)
    print(name, "fertig", round(total), "s")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8766")
    ap.add_argument("--out", default="/tmp/videos")
    ap.add_argument("--wavs", default="")
    ap.add_argument("--only", default="1,2,3,4")
    ap.add_argument("--chrome", default="")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    wavs = Path(a.wavs) if a.wavs else None
    durs = {}
    if wavs:
        for k in N:
            w = wavs / f"{k}.wav"
            if w.exists():
                durs[k] = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(w)],
                                               capture_output=True, text=True, check=True).stdout)
    if not Path(MODEL).exists():
        subprocess.run([sys.executable, str(HERE / "make_model.py"), MODEL], check=True)
    with sync_playwright() as p:
        kw = {"executable_path": a.chrome} if a.chrome else {}
        b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--autoplay-policy=no-user-gesture-required"], **kw)
        for n in a.only.split(","):
            name = TITLES[n][0]
            if n != "1":
                seed(a.base)
            if n == "3":
                prep_print(b, a.base)
            st = Stage(b, a.base, out / "raw" / name, durs)
            t = time.time()
            try:
                VIDEOS[n](st)
            except Exception:
                st.page.screenshot(path=str(out / f"{name}-FEHLER.png"))
                raise
            st.wait(1.5)
            finish(st, name, out, wavs, time.time() - t)
        b.close()


if __name__ == "__main__":
    main()
