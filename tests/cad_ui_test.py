"""Oberflächentest für Orca CAD (Playwright, Handy- und Tabletgröße). Läuft lokal:
python3 tests/cad_ui_test.py http://127.0.0.1:8768 [--shots DIR] [--orca http://127.0.0.1:8766]
--orca: zusätzlich der ganze Weg Orca Mobile → „Bauen“ → Orca CAD → „An Orca“ → Teil auf der Platte."""
import json, os, sys, time
from playwright.sync_api import sync_playwright

URL = sys.argv[1].rstrip("/")
PORT = URL.rsplit(":", 1)[-1]  # 8767 (Orca CAD) oder 8768 (Orca CAD Beta)
ORCA = sys.argv[sys.argv.index("--orca") + 1].rstrip("/") if "--orca" in sys.argv else None
SHOTS = sys.argv[sys.argv.index("--shots") + 1] if "--shots" in sys.argv else None
errors, fails = [], []


def check(cond, msg):
    print(("OK  " if cond else "FEHLER ") + msg)
    if not cond:
        fails.append(msg)


def shapes(page):
    return page.evaluate("window.__cad.S.design.shapes")


def wait_meshes(page, n, t=10):
    end = time.time() + t
    while time.time() < end:
        if page.evaluate("[...window.__cad.rt.values()].filter(r=>r.mesh).length") >= n:
            return True
        time.sleep(0.1)
    return False


def run(device, size):
    with sync_playwright() as p:
        exe = os.environ.get("CHROMIUM") or ("/opt/pw-browsers/chromium" if os.path.exists("/opt/pw-browsers/chromium") else None)
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        ctx = b.new_context(viewport=size, device_scale_factor=1, has_touch=True, is_mobile=device == "handy")
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(f"{device}: {e}"))
        page.on("console", lambda m: m.type == "error" and errors.append(f"{device} console: {m.text}"))
        page.goto(URL + "/?bed=256x256")
        page.wait_for_selector("#m-help:not(.hidden)", timeout=10000)
        page.click("#m-help [data-act=close]")
        # Neues Teil
        page.click("[data-act=menu]"); page.click("[data-act=new]")
        page.wait_for_timeout(500)
        # Würfel
        page.click("#bar [data-act=add]"); page.click("#add-tiles [data-kind=box]")
        check(wait_meshes(page, 1), f"{device}: Würfel erscheint")
        check(page.is_visible("#panel"), f"{device}: Eigenschaften sichtbar")
        page.fill("#pp-sx", "40"); page.press("#pp-sx", "Enter"); page.locator("#pp-sx").blur()
        page.wait_for_timeout(600)
        s = shapes(page)
        check(s[0]["p"]["sx"] == 40, f"{device}: Breite geändert")
        # Bohrung als Loch
        page.click("#bar [data-act=add]"); page.click("#add-tiles [data-kind=hole-cyl]")
        check(wait_meshes(page, 2), f"{device}: Bohrung erscheint")
        s = shapes(page)
        check(s[1]["hole"] is True, f"{device}: Bohrung ist Loch")
        check(abs(s[1]["pos"][0] - s[0]["pos"][0]) > 5, f"{device}: neue Form liegt daneben (nicht hinein)")
        # Bohrung in die Mitte des Würfels
        page.fill("#p-x", str(s[0]["pos"][0])); page.locator("#p-x").blur()
        page.fill("#p-y", str(s[0]["pos"][1])); page.locator("#p-y").blur()
        page.wait_for_timeout(300)
        # Tippen und Ziehen mit dem Finger (Zeiger) auf dem Würfel
        page.click("[data-act=fit]"); page.wait_for_timeout(400)
        u0, u1 = s[0]["uid"], s[1]["uid"]
        page.mouse.click(5, 300)  # freie Fläche (links) → nichts ausgewählt
        page.wait_for_timeout(200)
        check(page.evaluate("window.__cad.S.sel.length") == 0, f"{device}: Tippen auf freie Fläche hebt Auswahl auf")
        pt = page.evaluate(f"window.__cad.screen('{u0}')")
        page.mouse.click(pt["x"], pt["y"] + 15)
        page.wait_for_timeout(200)
        check(page.evaluate("window.__cad.S.sel") == [u0], f"{device}: Tippen wählt Würfel")
        before = shapes(page)[0]["pos"][:]
        pt = page.evaluate(f"window.__cad.screen('{u0}')")  # Eigenschaften-Leiste verkleinert die Ansicht
        page.mouse.move(pt["x"], pt["y"] + 15); page.mouse.down()
        page.mouse.move(pt["x"] + 60, pt["y"] + 15, steps=10); page.mouse.up()
        page.wait_for_timeout(300)
        after = shapes(page)[0]["pos"]
        check(after[0] > before[0] + 3 and abs(after[0] - round(after[0])) < 1e-6, f"{device}: Ziehen verschiebt im 1-mm-Raster ({before[0]} → {after[0]})")
        page.click("[data-act=undo]"); page.wait_for_timeout(300)
        check(shapes(page)[0]["pos"] == before, f"{device}: Rückgängig nach Ziehen")
        # Mehrfachauswahl per Tippen
        page.mouse.click(5, 300); page.wait_for_timeout(200)
        page.click("[data-act=multi]")
        pt = page.evaluate(f"window.__cad.screen('{u0}')")
        page.mouse.click(pt["x"] + 25, pt["y"] + 15)
        page.wait_for_timeout(200)
        pt1 = page.evaluate(f"window.__cad.screen('{u1}', true)")  # Bohrung ragt oben heraus
        page.mouse.click(pt1["x"], pt1["y"])
        page.wait_for_timeout(200)
        check(sorted(page.evaluate("window.__cad.S.sel")) == sorted([u0, u1]), f"{device}: zwei Teile ausgewählt")
        check(page.is_visible("#multi-panel"), f"{device}: Gruppieren-Leiste sichtbar")
        page.click("#multi-panel [data-act=group]")
        page.wait_for_timeout(1500)
        s = shapes(page)
        check(len(s) == 1 and s[0]["kind"] == "group" and len(s[0]["children"]) == 2, f"{device}: gruppiert")
        check(wait_meshes(page, 1), f"{device}: Gruppe angezeigt")
        # Ergebnis
        page.click("[data-act=result]")
        page.wait_for_timeout(1500)
        check(page.evaluate("document.querySelector('#busy').classList.contains('hidden')"), f"{device}: Ergebnis berechnet")
        if SHOTS:
            page.screenshot(path=f"{SHOTS}/{device}-ergebnis.png")
        page.click("[data-act=result]")
        # Rückgängig / Wiederholen
        page.click("[data-act=undo]"); page.wait_for_timeout(300)
        check(len(shapes(page)) == 2, f"{device}: Rückgängig hebt Gruppieren auf")
        page.click("[data-act=redo]"); page.wait_for_timeout(300)
        check(len(shapes(page)) == 1, f"{device}: Wiederholen")
        # Gruppe auflösen
        pt = page.evaluate("window.__cad.screen(window.__cad.S.design.shapes[0].uid)")
        page.mouse.click(pt["x"] + 25, pt["y"] + 15)
        page.wait_for_timeout(200)
        page.click("#p-ungroup")
        page.wait_for_timeout(500)
        s = shapes(page)
        check(len(s) == 2 and abs(s[1]["pos"][0] - s[0]["pos"][0]) < 0.01, f"{device}: aufgelöst, Lage erhalten")
        page.click("[data-act=undo]"); page.wait_for_timeout(300)
        # Vorlage
        page.click("#bar [data-act=templates]"); page.click("#tpl-tiles [data-tpl=sign]")
        page.wait_for_timeout(1500)
        s = shapes(page)
        check(s[-1].get("tpl", {}).get("id") == "sign", f"{device}: Vorlage Schild eingefügt")
        check(page.is_visible("#p-tpl"), f"{device}: Vorlagen-Regler sichtbar")
        n0 = json.dumps(s[-1]["children"])
        page.fill("#p-tpl [data-tk=text]", "Basti")
        page.wait_for_timeout(1500)
        s = shapes(page)
        check(json.dumps(s[-1]["children"]) != n0 and any(c["p"].get("text") == "Basti" for c in s[-1]["children"]), f"{device}: Vorlage neu erzeugt")
        if SHOTS:
            page.screenshot(path=f"{SHOTS}/{device}-vorlage.png")
        # Umriss zeichnen
        page.click("#bar [data-act=sketch]")
        page.wait_for_timeout(400)
        box = page.locator("#cv").bounding_box()
        cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        page.mouse.move(cx - 40, cy - 40); page.mouse.down()
        for x, y in [(40, -40), (40, 40), (-40, 40), (-40, -38)]:
            page.mouse.move(cx + x, cy + y, steps=8)
        page.mouse.up()
        page.click("[data-act=sk-done]")
        page.wait_for_timeout(1200)
        s = shapes(page)
        check(s[-1]["kind"] == "sketch" and len(s[-1]["p"]["pts"]) >= 4, f"{device}: Umriss als Form ({len(s[-1]['p'].get('pts', []))} Punkte)")
        # Speichern auf dem Server
        page.wait_for_timeout(1200)
        did = page.evaluate("window.__cad.S.design.id")
        page.reload()
        page.wait_for_timeout(1500)
        check(page.evaluate("window.__cad.S.design.id") == did and len(shapes(page)) == len(s), f"{device}: nach Neuladen alles da")
        # Löschen
        page.evaluate("""() => { const {S}=window.__cad; S.sel=[S.design.shapes.at(-1).uid]; }""")
        page.keyboard.press("Delete")
        page.wait_for_timeout(300)
        check(len(shapes(page)) == len(s) - 1, f"{device}: Löschen")
        wall_and_logo(page, device)
        flex_tools(page, device)
        gridfinity_folder(page, device)
        construction(page, device)
        if SHOTS:
            page.screenshot(path=f"{SHOTS}/{device}-ende.png")
        b.close()


def png(w, h, px):
    import struct, zlib
    raw = b"".join(b"\0" + b"".join(bytes(px(x, y)) for x in range(w)) for y in range(h))
    ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw)) + ch(b"IEND", b"")


def wall_and_logo(page, device):
    """Text an eine senkrechte Wand setzen (📌), Loch-Umschalten graviert, Logo mehrfarbig einfügen."""
    page.click("[data-act=menu]"); page.click("[data-act=new]")
    page.wait_for_timeout(500)
    page.click("#bar [data-act=add]"); page.click("#add-tiles [data-kind=box]")
    wait_meshes(page, 1)
    for k, v in (("sx", 60), ("sy", 4), ("sz", 40)):
        page.fill(f"#pp-{k}", str(v)); page.locator(f"#pp-{k}").blur(); page.wait_for_timeout(500)
    page.wait_for_timeout(600)
    wall = shapes(page)[0]
    page.click("#bar [data-act=add]"); page.click("#add-tiles [data-kind=text]")
    check(wait_meshes(page, 2), f"{device}: Text erscheint")
    page.click("[data-act=fit]"); page.wait_for_timeout(400)
    page.click("#panel [data-act=tools]"); page.click("#p-face")
    check(page.is_visible("#face-bar"), f"{device}: Hinweis „Tippe auf die Fläche“ sichtbar")
    wx, wy, wz = wall["pos"]
    pt = page.evaluate(f"window.__cad.proj({wx}, {wy - 2}, {wz + 5})")  # Vorderseite der Wand (zur Kamera)
    page.mouse.click(pt["x"], pt["y"])
    page.wait_for_timeout(800)
    t = shapes(page)[1]
    ok = t.get("face") and abs(t["rot"][0] - 90) < 0.5 and abs(t["pos"][1] - (wy - 2 - 0.8)) < 0.05
    check(bool(ok), f"{device}: Text steht senkrecht an der Wand (rot {t['rot']}, pos {t['pos']})")
    check(page.is_hidden("#face-bar"), f"{device}: Hinweis wieder weg")
    if SHOTS:
        page.screenshot(path=f"{SHOTS}/{device}-wand-text.png")
    page.click("#p-type [data-type=hole]"); page.wait_for_timeout(400)
    t = shapes(page)[1]
    check(t["hole"] and abs(t["pos"][1] - (wy - 2 + 0.9)) < 0.05, f"{device}: als Loch eingraviert (pos y {t['pos'][1]})")
    page.click("[data-act=undo]"); page.wait_for_timeout(300)
    # Farben: immer mindestens 4 zur Auswahl
    check(page.locator("#p-colors [data-col]").count() >= 4, f"{device}: 4 Farben wählbar")
    # Logo
    def logo(x, y):
        if 10 <= x < 40 and 15 <= y < 45:
            return (220, 30, 30, 255)
        return (30, 60, 220, 255) if 16 ** 2 < (x - 75) ** 2 + (y - 30) ** 2 < 24 ** 2 else (255, 255, 255, 255)
    page.set_input_files("#imgfile", files=[{"name": "logo.png", "mimeType": "image/png", "buffer": png(110, 60, logo)}])
    page.wait_for_selector("#m-img:not(.hidden)", timeout=10000)
    check(page.locator("#img-sw .sw").count() == 2, f"{device}: Logo-Farben angezeigt")
    page.click("#img-multi")
    page.wait_for_timeout(300)
    check(wait_meshes(page, 3), f"{device}: Logo erscheint")
    g = shapes(page)[-1]
    check(g["kind"] == "group" and g.get("img") and [c["color"] for c in g["children"]] == [1, 2], f"{device}: Logo mehrfarbig als Gruppe (Farbe 1 + 2)")
    page.fill("#pp-sx", "30"); page.locator("#pp-sx").blur(); page.wait_for_timeout(800)
    g = shapes(page)[-1]
    check(all(c["p"]["sx"] == 30 for c in g["children"]), f"{device}: Logo-Breite gilt für alle Farben")
    if SHOTS:
        page.wait_for_timeout(800)
        page.screenshot(path=f"{SHOTS}/{device}-logo.png")


def flex_tools(page, device):
    """Neue Formen, Höhe per Regler, angepinntes Teil über die Wand schieben/drehen/Abstand, Ausrichten, Verteilen, Stapeln."""
    page.click("[data-act=menu]"); page.click("[data-act=new]")
    page.wait_for_timeout(500)
    for k in ("star", "heart", "halfsphere", "slot", "shell", "arrow", "countersink"):
        page.click("#bar [data-act=add]"); page.click(f"#add-tiles [data-kind={k}]")
    check(wait_meshes(page, 7, 20), f"{device}: 7 neue Formen erscheinen")
    s = shapes(page)
    check([x["kind"] for x in s] == ["star", "heart", "halfsphere", "slot", "shell", "arrow", "countersink"] and s[-1]["hole"],
          f"{device}: neue Formen angelegt, Senkbohrung ist Loch")
    page.click("[data-act=menu]"); page.click("[data-act=new]")
    page.wait_for_timeout(500)
    page.click("#bar [data-act=add]"); page.click("#add-tiles [data-kind=box]")
    wait_meshes(page, 1)
    for k, v in (("sx", 80), ("sy", 4), ("sz", 40)):
        page.fill(f"#pp-{k}", str(v)); page.locator(f"#pp-{k}").blur(); page.wait_for_timeout(500)
    page.wait_for_timeout(600)
    # Höhe per Schieberegler: Unterkante bleibt auf dem Boden
    check(page.is_visible("#p-hr"), f"{device}: Höhen-Regler sichtbar")
    page.evaluate("""() => { const r = document.querySelector('#p-hr'); r.focus(); r.value = 30;
      r.dispatchEvent(new Event('input', {bubbles: true})); r.dispatchEvent(new Event('change', {bubbles: true})); r.blur(); }""")
    page.wait_for_timeout(1200)
    w = shapes(page)[0]
    check(w["p"]["sz"] == 30 and abs(w["pos"][2] - 15) < 0.01, f"{device}: Höhe per Regler 30 mm, steht auf dem Boden (z {w['pos'][2]})")
    page.click("[data-act=undo]"); page.wait_for_timeout(800)
    check(shapes(page)[0]["p"]["sz"] == 40, f"{device}: Regler-Änderung rückgängig")
    wall = shapes(page)[0]
    # Text an die Wand, dann über die Wand schieben
    page.click("#bar [data-act=add]"); page.click("#add-tiles [data-kind=text]")
    wait_meshes(page, 2)
    page.click("[data-act=fit]"); page.wait_for_timeout(400)
    page.click("#panel [data-act=tools]"); page.click("#p-face")
    wx, wy, wz = wall["pos"]
    pt = page.evaluate(f"window.__cad.proj({wx}, {wy - 2}, {wz})")
    page.mouse.click(pt["x"], pt["y"]); page.wait_for_timeout(800)
    t0 = shapes(page)[1]
    check(bool(t0.get("face")) and page.is_visible("#p-facerow"), f"{device}: angepinnt, Flächen-Zeile sichtbar")
    a = page.evaluate(f"window.__cad.screen('{t0['uid']}')")
    page.mouse.move(a["x"], a["y"]); page.mouse.down(); page.mouse.move(a["x"] + 50, a["y"] - 20, steps=8); page.mouse.up()
    page.wait_for_timeout(400)
    t1 = shapes(page)[1]
    check(t1.get("face") and t1["pos"][0] > t0["pos"][0] + 3 and abs(t1["pos"][1] - t0["pos"][1]) < 0.01 and t1["pos"][2] > t0["pos"][2] + 1,
          f"{device}: Text gleitet über die Wand (x {t0['pos'][0]}→{t1['pos'][0]}, z {t0['pos'][2]}→{t1['pos'][2]}, y bleibt)")
    page.fill("#p-foff", "1"); page.locator("#p-foff").blur(); page.wait_for_timeout(300)
    t2 = shapes(page)[1]
    check(abs(t2["pos"][1] - (t1["pos"][1] - 1)) < 0.01, f"{device}: Abstand +1 mm (y {t1['pos'][1]}→{t2['pos'][1]})")
    page.click("[data-act=rot-r]"); page.wait_for_timeout(300)
    t3 = shapes(page)[1]
    check(t3.get("face", {}).get("spin") == 15 and abs(t3["pos"][1] - t2["pos"][1]) < 0.01, f"{device}: auf der Wand gedreht (15°), bleibt an der Wand")
    if SHOTS:
        page.screenshot(path=f"{SHOTS}/{device}-flaeche.png")
    page.click("[data-act=face-off]"); page.wait_for_timeout(200)
    check(not shapes(page)[1].get("face"), f"{device}: Lösen")
    # Ausrichten an der Druckplatte (ein Teil)
    page.evaluate("() => { const {S}=window.__cad; S.sel=[S.design.shapes[0].uid]; }")
    page.click("[data-act=floor]")  # Panel neu zeichnen
    page.fill("#p-x", "50"); page.locator("#p-x").blur(); page.wait_for_timeout(300)
    page.click("#panel [data-act=tools]"); page.click("#m-tools [data-act=align-t]")
    check(page.is_hidden("#al-ref") and page.is_disabled("#m-align [data-al=z1]"), f"{device}: Ausrichten (ein Teil) nur an der Druckplatte")
    page.click("#m-align [data-al=x5]"); page.wait_for_timeout(300)
    check(abs(shapes(page)[0]["pos"][0]) < 0.01, f"{device}: mittig auf die Platte (x {shapes(page)[0]['pos'][0]})")
    page.click("#m-align [data-act=close]")
    # Mehrere: Verteilen und Stapeln
    page.click("[data-act=menu]"); page.click("[data-act=new]")
    page.wait_for_timeout(500)
    for _ in range(3):
        page.click("#bar [data-act=add]"); page.click("#add-tiles [data-kind=cylinder]")
    wait_meshes(page, 3)
    page.wait_for_timeout(500)
    page.evaluate("""() => { const {S}=window.__cad; const s=S.design.shapes; s[0].pos[0]=0; s[1].pos[0]=30; s[2].pos[0]=100; s.forEach(x=>x.pos[1]=0); window.__cad.sync(); }""")
    page.click("[data-act=view]"); page.click("[data-act=view]"); page.click("[data-act=fit]"); page.wait_for_timeout(300)
    page.click("[data-act=multi]")
    for i in range(2):  # die anderen beiden dazu antippen (das letzte ist schon gewählt)
        q = page.evaluate(f"window.__cad.screen(window.__cad.S.design.shapes[{i}].uid)")
        page.mouse.click(q["x"], q["y"]); page.wait_for_timeout(150)
    page.click("#multi-panel [data-act=align]")
    check(page.is_visible("#al-ref") and page.is_visible("#al-dist"), f"{device}: Bezug und Verteilen bei mehreren")
    page.click("#m-align [data-al=dx]"); page.wait_for_timeout(300)
    check(abs(shapes(page)[1]["pos"][0] - 50) < 0.01, f"{device}: gleichmäßig verteilt (x {shapes(page)[1]['pos'][0]})")
    page.click("#m-align [data-al=st]"); page.wait_for_timeout(300)
    zs = sorted(x["pos"][2] for x in shapes(page))
    xs = {round(x["pos"][0], 2) for x in shapes(page)}
    check(zs == [10, 30, 50] and len(xs) == 1, f"{device}: gestapelt (z {zs}, x {xs})")
    page.click("#m-align [data-ref=first]"); page.wait_for_timeout(100)
    check("bleibt stehen" in page.inner_text("#al-note"), f"{device}: Bezug „Erstes Teil“ erklärt")
    page.click("#m-align [data-act=close]")
    page.click("[data-act=multi]")


def gridfinity_folder(page, device):
    """Vorlagen: Ordner „Gridfinity“, Box einfügen, Häkchen (Magnetlöcher) ändert die Vorlage."""
    page.click("[data-act=menu]"); page.click("[data-act=new]")
    page.wait_for_timeout(500)
    page.click("#bar [data-act=templates]")
    check(page.locator("#tpl-tiles [data-tpl=gfbits]").count() == 0 and page.locator("#tpl-tiles [data-folder=Gridfinity]").count() == 1,
          f"{device}: Gridfinity als eigener Ordner")
    page.click("#tpl-tiles [data-folder=Gridfinity]")
    check(page.locator("#tpl-tiles [data-tpl]").count() == 4 and "Gridfinity" in page.inner_text("#tpl-title"), f"{device}: Ordner zeigt 4 Gridfinity-Vorlagen")
    if SHOTS:
        page.screenshot(path=f"{SHOTS}/{device}-gridfinity-ordner.png")
    page.click("#tpl-tiles [data-tpl=gridfinity]")
    check(wait_meshes(page, 1, 15), f"{device}: Gridfinity-Box erscheint")
    page.locator("#p-tpl [data-tk=magnets]").check()
    page.wait_for_timeout(1500)
    g = shapes(page)[0]
    check(g["tpl"]["params"]["magnets"] == 1 and g["children"][0]["p"].get("magnets") == 1, f"{device}: Häkchen Magnetlöcher übernommen")
    if SHOTS:
        page.click("#tpl-tiles", force=True) if False else None
        page.screenshot(path=f"{SHOTS}/{device}-gridfinity.png")
    page.click("#bar [data-act=templates]")
    check(page.locator("#tpl-tiles [data-folder=Gridfinity]").count() == 1, f"{device}: Vorlagen öffnen wieder oben")
    page.click("#m-tpl [data-act=close]")


def construction(page, device):
    """Schraubloch, Muster (Reihe, Kreis), Spiegeln, Messen, Profil/Drehkörper, Druckspiel, Kanten."""
    page.click("[data-act=menu]"); page.click("[data-act=new]")
    page.wait_for_timeout(500)
    page.click("#bar [data-act=add]"); page.click("#add-tiles [data-kind=screw]")
    check(wait_meshes(page, 1), f"{device}: Schraubloch erscheint")
    s = shapes(page)[0]
    check(s["kind"] == "screw" and s["hole"] and s["p"]["m"] == 3, f"{device}: Schraubloch M3 als Loch")
    page.select_option("#pp-type", "3"); page.wait_for_timeout(300)
    page.select_option("#pp-m", "5"); page.wait_for_timeout(500)
    s = shapes(page)[0]
    check(s["p"]["type"] == 3 and s["p"]["m"] == 5, f"{device}: Art Mutterfalle, Größe M5 gewählt")
    # Muster: Reihe 3 × 25 mm
    page.click("#panel [data-act=tools]"); page.click("#m-tools [data-act=pattern]")
    page.fill("#pt-nx", "3"); page.fill("#pt-dx", "25"); page.click("[data-act=pt-go]"); page.wait_for_timeout(400)
    xs = sorted(round(x["pos"][0] - shapes(page)[0]["pos"][0], 2) for x in shapes(page))
    check(xs == [0, 25, 50], f"{device}: Reihe mit 25 mm Abstand ({xs})")
    page.click("[data-act=undo]"); page.wait_for_timeout(300)
    # Kreis: 6 Stück, Radius 30
    page.evaluate("() => { const {S}=window.__cad; S.sel=[S.design.shapes[0].uid]; }")
    page.click("[data-act=multi]"); page.click("[data-act=multi]")
    page.evaluate("() => window.__cad.sync()")
    page.click("#panel [data-act=tools]"); page.click("#m-tools [data-act=pattern]"); page.click("#pt-mode [data-pm=circle]")
    page.fill("#pt-n", "6"); page.fill("#pt-r", "30"); page.click("[data-act=pt-go]"); page.wait_for_timeout(400)
    sh = shapes(page)
    x0 = sh[0]["pos"][0] - 30
    rs = [round(((x["pos"][0] - x0) ** 2 + (x["pos"][1] - sh[0]["pos"][1]) ** 2) ** 0.5, 2) for x in sh]
    check(len(sh) == 6 and all(abs(r - 30) < 0.01 for r in rs), f"{device}: Lochkreis 6 × r 30 ({rs})")
    page.click("[data-act=multi]")
    # Spiegeln: Keil als Kopie
    page.click("[data-act=menu]"); page.click("[data-act=new]"); page.wait_for_timeout(400)
    page.click("#bar [data-act=add]"); page.click("#add-tiles [data-kind=wedge]")
    wait_meshes(page, 1)
    page.click("#panel [data-act=tools]"); page.click("#m-tools [data-act=mirror]"); page.check("#mi-copy"); page.click("#m-mirror [data-mi='0']"); page.wait_for_timeout(500)
    sh = shapes(page)
    check(len(sh) == 2 and sh[1].get("mir") and abs((sh[1]["pos"][0] - sh[0]["pos"][0]) - 20) < 0.01, f"{device}: gespiegelte Kopie daneben ({sh[1].get('mir')}, dx {sh[1]['pos'][0] - sh[0]['pos'][0]})")
    check(wait_meshes(page, 2), f"{device}: Spiegelbild wird angezeigt")
    page.click("[data-act=multi]")
    # Messen: zwei Punkte auf dem Boden, 50 mm auseinander
    page.click("[data-act=menu]"); page.click("[data-act=new]"); page.wait_for_timeout(800)
    page.click("[data-act=measure]")
    a = page.evaluate("window.__cad.proj(-25, 0, 0)"); b2 = page.evaluate("window.__cad.proj(25, 0, 0)")
    page.mouse.click(a["x"], a["y"]); page.mouse.click(b2["x"], b2["y"]); page.wait_for_timeout(200)
    last = page.evaluate("window.__cad.S.measure && window.__cad.S.measure.last")
    check(last and abs(last["d"] - 50) < 1.5, f"{device}: Messen Boden 50 mm ({last and round(last['d'], 2)})")
    if SHOTS:
        page.screenshot(path=f"{SHOTS}/{device}-messen.png")
    page.click("[data-act=ms-done]")
    check(page.is_hidden("#measure-bar") and len(shapes(page)) == 0, f"{device}: Messen beendet, nichts verändert")
    # Profil mit Maßen: Drehkörper
    page.click("[data-act=menu]"); page.click("[data-act=new]"); page.wait_for_timeout(400)
    page.click("#bar [data-act=add]"); page.click("#add-tiles [data-kind=revolve]")
    page.fill("#pf-pts", "0 ; 0\n10 ; 0\n10 ; 5\n4 ; 12\n0 ; 12"); page.click("[data-act=pf-go]")
    check(wait_meshes(page, 1), f"{device}: Drehkörper erscheint")
    s = shapes(page)[0]
    check(s["kind"] == "revolve" and len(s["p"]["pts"]) == 5, f"{device}: Drehkörper aus 5 Profilpunkten")
    page.fill("#pp-pts", "0 ; 0\n12,5 ; 0\n12,5 ; 12\n0 ; 12"); page.locator("#pp-pts").blur(); page.wait_for_timeout(600)
    check(shapes(page)[0]["p"]["pts"][1] == [12.5, 0], f"{device}: Profil im Eigenschaften-Feld geändert (Komma als Dezimalzeichen)")
    if SHOTS:
        page.screenshot(path=f"{SHOTS}/{device}-drehkoerper.png")
    # Profil hochziehen
    page.click("#bar [data-act=add]"); page.click("#add-tiles [data-kind=prof]")
    page.click("#pf-mode [data-pf=extrude]")
    page.fill("#pf-pts", "0 ; 0\n30 ; 0\n30 ; 20\n0 ; 20"); page.fill("#pf-h", "5"); page.click("[data-act=pf-go]")
    check(wait_meshes(page, 2), f"{device}: Profil hochgezogen")
    s = shapes(page)[-1]
    check(s["kind"] == "sketch" and s["p"]["sz"] == 5, f"{device}: Profil als Umriss mit 5 mm Höhe")
    # Würfel mit Fase
    page.click("#bar [data-act=add]"); page.click("#add-tiles [data-kind=box]")
    wait_meshes(page, 3)
    page.click("#p-adv summary")
    page.fill("#pp-et", "2"); page.locator("#pp-et").blur(); page.wait_for_timeout(300)
    page.select_option("#pp-ek", "1"); page.wait_for_timeout(500)
    s = shapes(page)[-1]
    check(s["p"]["et"] == 2 and s["p"]["ek"] == 1, f"{device}: Würfel mit Fase oben")
    # Druckspiel
    page.click("#bar [data-act=add]"); page.click("#add-tiles [data-kind=screw]"); wait_meshes(page, 4)
    page.click("[data-act=menu]"); page.click("[data-act=fit-set]")
    page.fill("#dlg-i", "0,3"); page.click("#dlg-ok"); page.wait_for_timeout(300)
    check(shapes(page)[-1]["p"]["c"] == 0.3, f"{device}: Druckspiel 0,3 mm übernommen")
    page.evaluate("localStorage.removeItem('orca_cad_fit')")


def roundtrip():
    """Orca Mobile → Bauen → Würfel mit Bohrung → An Orca → zurück, Teil liegt auf der Platte → Im CAD bearbeiten."""
    with sync_playwright() as p:
        exe = os.environ.get("CHROMIUM") or ("/opt/pw-browsers/chromium" if os.path.exists("/opt/pw-browsers/chromium") else None)
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        page = b.new_page(viewport={"width": 390, "height": 800}, has_touch=True, is_mobile=True)
        page.on("pageerror", lambda e: errors.append(f"orca: {e}"))
        import httpx
        httpx.put(ORCA + "/api/state", json={"setup_done": True})  # kein Einrichtungsassistent im Test
        page.goto(ORCA + "/")
        page.wait_for_function("window.__omCadReady", timeout=20000)
        page.evaluate("document.querySelectorAll('.modal, #wizard').forEach(m => m.classList.add('hidden'))")
        n0 = page.evaluate("window.__om.plate.objects.length")
        page.evaluate("document.querySelector('[data-act=add]').click()")
        page.wait_for_selector("#modal-add [data-act=cad]:not(.hidden)", timeout=5000)
        check(True, "Orca: „Bauen (Orca CAD)“ im Menü sichtbar")
        page.click("#modal-add [data-act=cad]")
        page.wait_for_url(f"**:{PORT}/**", timeout=10000)
        check("back=" in page.url and "orca=" in page.url, "Orca CAD geöffnet (mit Rücksprung)")
        page.wait_for_function("window.__cad && window.__cad.S.design", timeout=10000)
        page.evaluate("document.querySelectorAll('.modal').forEach(m => m.classList.add('hidden'))")
        check(page.is_visible("#btn-back"), "CAD: Knopf „← Orca“ sichtbar")
        page.click("[data-act=menu]"); page.click("[data-act=new]"); page.wait_for_timeout(400)
        page.click("#bar [data-act=add]"); page.click("#add-tiles [data-kind=box]")
        wait_meshes(page, 1)
        page.click("#bar [data-act=add]"); page.click("#add-tiles [data-kind=hole-cyl]")
        wait_meshes(page, 2)
        page.click("#bar [data-act=send]")
        page.fill("#s-name", "Halter Test")
        page.click("[data-act=send-go]")
        page.wait_for_url(ORCA + "/**", timeout=15000)
        page.wait_for_function("window.__omCadReady", timeout=20000)
        names = page.evaluate("window.__om.plate.objects.map(o => o.name)")
        check(len(names) == n0 + 1 and names[-1] == "Halter Test", f"Orca: Teil liegt auf der Platte ({names})")
        if SHOTS:
            page.screenshot(path=f"{SHOTS}/orca-zurueck.png")
        # Hin und her: Bauen → nichts ändern → ← Orca (ohne Nachfrage)
        def to_cad():
            page.evaluate("document.querySelectorAll('.modal, #wizard').forEach(m => m.classList.add('hidden'))")
            page.evaluate("document.querySelector('[data-act=add]').click()")
            page.click("#modal-add [data-act=cad]")
            page.wait_for_url(f"**:{PORT}/**", timeout=10000)
            page.wait_for_function("window.__cad && window.__cad.S.design && window.__cad.S.openSnap !== undefined", timeout=10000)
            page.evaluate("document.querySelectorAll('.modal').forEach(m => m.classList.add('hidden'))")
            wait_meshes(page, 1)
        to_cad()
        hist0 = page.evaluate("history.length")
        page.click("#btn-back")
        page.wait_for_url(ORCA + "/**", timeout=10000)
        page.wait_for_function("window.__omCadReady", timeout=20000)
        n0 += 1  # das gesendete Teil liegt auf der Platte
        check(page.evaluate("window.__om.plate.objects.length") == n0, "← Orca ohne Änderung: sofort zurück, nichts übernommen")
        # Rückgängig übersteht den Wechsel: Kugel dazu → ohne Senden zurück → wieder ins CAD → ↶ nimmt die Kugel weg
        to_cad()
        check(page.is_disabled("#btn-undo"), "nach dem Senden beginnt Rückgängig von vorne")
        k0 = len(shapes(page))
        page.click("#bar [data-act=add]"); page.click("#add-tiles [data-kind=sphere]")
        wait_meshes(page, k0 + 1)
        page.click("#btn-back")
        page.wait_for_selector("#m-leave:not(.hidden)", timeout=5000)
        page.click("[data-act=lv-keep]")
        page.wait_for_url(ORCA + "/**", timeout=10000)
        page.wait_for_function("window.__omCadReady", timeout=20000)
        to_cad()
        check(len(shapes(page)) == k0 + 1 and page.is_enabled("#btn-undo"), "zurück im CAD: Kugel noch da, ↶ möglich")
        page.click("#btn-undo"); page.wait_for_timeout(300)
        check(len(shapes(page)) == k0, "↶ nimmt die Kugel auch nach dem Wechsel weg")
        page.click("#btn-back")  # jetzt wieder wie gesendet → ohne Nachfrage zurück
        page.wait_for_url(ORCA + "/**", timeout=10000)
        page.wait_for_function("window.__omCadReady", timeout=20000)
        check(True, "unverändert gegenüber dem Gesendeten: ohne Nachfrage zurück")
        # Bauen → Kugel dazu → Zurück-Taste (Handy) → Nachfrage → weiter bauen → ← Orca → verwerfen
        to_cad()
        did = page.evaluate("window.__cad.S.design.id")
        n_sh = page.evaluate("window.__cad.S.design.shapes.length")
        page.click("#bar [data-act=add]"); page.click("#add-tiles [data-kind=sphere]")
        wait_meshes(page, n_sh + 1)
        page.go_back()
        page.wait_for_selector("#m-leave:not(.hidden)", timeout=5000)
        check(f":{PORT}" in page.url, "Zurück-Taste im CAD fragt erst nach (bleibt im CAD)")
        page.click("#m-leave [data-act=lv-stay] >> nth=1")
        check(page.is_hidden("#m-leave") and len(shapes(page)) == n_sh + 1, "„Weiter bauen“: alles noch da")
        page.click("#btn-back")
        page.wait_for_selector("#m-leave:not(.hidden)", timeout=5000)
        page.click("[data-act=lv-discard]")
        page.wait_for_url(ORCA + "/**", timeout=10000)
        page.wait_for_function("window.__omCadReady", timeout=20000)
        saved = len(httpx.get(f"{URL}/api/designs/{did}").json()["shapes"])
        check(page.evaluate("window.__om.plate.objects.length") == n0 and saved == n_sh, "„Verwerfen“: Kugel weg, nichts in Orca")
        # nochmal hin und senden
        to_cad()
        page.click("#bar [data-act=send]"); page.click("[data-act=send-go]")
        page.wait_for_url(ORCA + "/**", timeout=15000)
        page.wait_for_function("window.__omCadReady", timeout=20000)
        page.wait_for_function(f"window.__om.plate.objects.length === {n0 + 1}", timeout=10000)
        check(True, "Erneut gesendet: Teil liegt auf der Platte")
        check(page.evaluate("history.length") <= hist0 + 1, f"Verlauf wächst nicht bei jedem Wechsel ({page.evaluate('history.length')})")
        # Im CAD bearbeiten → ersetzt das Teil, Lage bleibt
        page.evaluate("document.querySelectorAll('.modal, #wizard').forEach(m => m.classList.add('hidden'))")
        o = page.evaluate("(() => { const o = window.__om.plate.objects.filter(x => x.name === 'Halter Test').at(-1); window.__om.plate.select(o); return {uid: o.uid, x: o.x, id: o.id}; })()")
        page.evaluate("document.querySelector('[data-act=cad-edit]').click()")
        try:
            page.wait_for_url(f"**:{PORT}/**", timeout=10000)
        except Exception:
            print("   Meldung:", page.evaluate("document.querySelector('#toast')?.textContent"), o)
            raise
        check("replace=" in page.url and "design=" in page.url, "„Im CAD bearbeiten“ öffnet den Entwurf")
        page.wait_for_function("window.__cad && window.__cad.S.design && window.__cad.S.design.shapes.length >= 2", timeout=10000)
        page.evaluate("document.querySelectorAll('.modal').forEach(m => m.classList.add('hidden'))")
        page.click("#bar [data-act=add]"); page.click("#add-tiles [data-kind=sphere]")
        wait_meshes(page, 3)
        page.click("#bar [data-act=send]"); page.click("[data-act=send-go]")
        page.wait_for_url(ORCA + "/**", timeout=15000)
        page.wait_for_function("window.__omCadReady", timeout=20000)
        page.wait_for_function(f"(() => {{ const o = window.__om.plate.objects.find(x => x.uid === '{o['uid']}'); return o && o.id !== '{o['id']}'; }})()", timeout=15000)
        o2 = page.evaluate(f"(() => {{ const o = window.__om.plate.objects.find(x => x.uid === '{o['uid']}'); return {{x: o.x, n: window.__om.plate.objects.length}}; }})()")
        check(abs(o2["x"] - o["x"]) < 0.01, "Bearbeitetes Teil ersetzt das alte an derselben Stelle")
        b.close()


if ORCA:
    roundtrip()
run("handy", {"width": 390, "height": 800})
run("tablet", {"width": 1100, "height": 800})
print("\nJS-Fehler:", errors or "keine")
if fails or errors:
    print(f"{len(fails)} Prüfungen fehlgeschlagen")
    sys.exit(1)
print("Alles OK")
