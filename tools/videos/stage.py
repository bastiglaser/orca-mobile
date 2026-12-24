"""Bühne für die Anfänger-Videos: 1280x720-Seite mit Handy-Rahmen (Orca Mobile im iframe), Überschrift,
Untertitel und Tipp-Markierung. Playwright nimmt die ganze Seite als Video auf."""
import subprocess
import time
from pathlib import Path

W, H = 1280, 720
PHONE_W, PHONE_H = 390, 844
SCALE = 0.8

PAGE = f"""<!doctype html><meta charset=utf-8><style>
*{{box-sizing:border-box}}
html{{overflow:clip}}body{{overflow:clip;margin:0;width:{W}px;height:{H}px;background:#0b0d12;font-family:Inter,system-ui,Segoe UI,Roboto,sans-serif;color:#e8ecf2;overflow:hidden;position:relative}}
#phone{{position:absolute;left:70px;top:{(H-PHONE_H*SCALE-16)/2:.0f}px;width:{PHONE_W*SCALE+16:.0f}px;height:{PHONE_H*SCALE+16:.0f}px;border-radius:34px;background:#1b1f29;border:2px solid #2b3140;padding:8px;box-shadow:0 20px 60px #000a}}
#app{{width:{PHONE_W}px;height:{PHONE_H}px;border:0;border-radius:26px;background:#0f1218;transform:scale({SCALE});transform-origin:0 0}}
#side{{position:absolute;left:{70+PHONE_W*SCALE+16+60:.0f}px;top:50px;right:50px;bottom:170px;display:flex;flex-direction:column}}
#kicker{{color:#2dd4bf;font-weight:700;font-size:22px;letter-spacing:.06em;text-transform:uppercase}}
#head{{font-size:46px;font-weight:800;line-height:1.1;margin:14px 0 22px}}
#steps{{font-size:25px;line-height:1.3;color:#c4cbd8;list-style:none;padding:0;margin:0}}
#steps li{{padding:7px 0 7px 46px;position:relative;opacity:.42;transition:opacity .4s}}
#steps li.on{{opacity:1;color:#fff}} #steps li.done{{opacity:.7}}
#steps li b{{position:absolute;left:0;top:7px;width:32px;height:32px;border-radius:16px;background:#2b3140;color:#9aa4b5;font-size:19px;text-align:center;line-height:32px}}
#steps li.on b{{background:#2dd4bf;color:#04201c}} #steps li.done b{{background:#14532d;color:#86efac}}
#cap{{position:absolute;left:{70+PHONE_W*SCALE+16+60:.0f}px;right:50px;bottom:34px;min-height:110px;background:#161b26;border:1px solid #2b3140;border-radius:16px;color:#fff;font-size:27px;line-height:1.35;padding:16px 22px;display:flex;align-items:center}}
#card{{position:absolute;left:70px;top:{(H-PHONE_H*SCALE-16)/2:.0f}px;width:{PHONE_W*SCALE+16:.0f}px;height:{PHONE_H*SCALE+16:.0f}px;border-radius:34px;background:linear-gradient(160deg,#0f2a2a,#10131b);border:2px solid #2dd4bf55;padding:34px 28px;display:none;font-size:29px;line-height:1.45;overflow:hidden;flex-direction:column;justify-content:center}}
#card .big{{font-size:76px;margin-bottom:18px}} #card code{{display:block;background:#0b0d12;border-radius:10px;padding:10px 12px;font-size:19px;color:#2dd4bf;margin:10px 0;word-break:break-all}}
#shade{{position:absolute;inset:0;background:#0b0d12;opacity:0;pointer-events:none;transition:opacity .5s}}
</style>
<div id=phone><iframe id=app src="about:blank"></iframe></div><div id=card></div>
<div id=side><div id=kicker></div><div id=head></div><ul id=steps></ul></div>
<div id=cap></div><div id=shade></div>"""

RING_JS = """
(() => {
  if (window.__ring) return;
  const mk = () => {
    if (!document.body) return setTimeout(mk, 50);
    const s = document.createElement('style');
    s.textContent = '@keyframes ringp{0%{transform:translate(-50%,-50%) scale(.5);opacity:1}100%{transform:translate(-50%,-50%) scale(1.5);opacity:0}}' +
      '#__ring{position:fixed;z-index:2147483647;width:54px;height:54px;border-radius:50%;border:4px solid #2dd4bf;background:#2dd4bf44;pointer-events:none;display:none;transform:translate(-50%,-50%)}' +
      '#__ring.go{display:block;animation:ringp .55s ease-out}';
    document.head.appendChild(s);
    const r = document.createElement('div'); r.id = '__ring'; document.body.appendChild(r);
    window.__ring = (x, y) => { r.style.left = x + 'px'; r.style.top = y + 'px'; r.classList.remove('go'); void r.offsetWidth; r.classList.add('go'); };
  };
  mk();
  // Keine echten Adressen zeigen: Beispieladresse statt Test-IP
  const fix = () => {
    if (!document.body) return;
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode())
      if (/127\\.0\\.0\\.1/.test(n.nodeValue)) n.nodeValue = n.nodeValue.replace(/127\\.0\\.0\\.1/g, '192.168.1.50');
  };
  setInterval(fix, 200);
})();
"""


class Stage:
    def __init__(self, browser, base, outdir, durs=None):
        self.base = base
        self.durs = durs or {}  # Schlüssel -> Sekunden der echten Sprachausgabe
        self.cues = []  # (Startzeit, Schlüssel)
        self.ctx = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1, record_video_dir=str(outdir),
                                       record_video_size={"width": W, "height": H}, has_touch=False)
        self.ctx.add_init_script(RING_JS)
        self.page = self.ctx.new_page()
        self.t0 = time.time()  # Videobeginn = Seitenerzeugung
        self.ctx.route(base.rstrip('/') + '/__stage', lambda r: r.fulfill(status=200, content_type='text/html; charset=utf-8', body=PAGE))
        self.page.goto(base.rstrip('/') + '/__stage')
        self.step_no = 0

    # --- Anzeige ---------------------------------------------------------
    def open_app(self, path="/"):
        self.page.evaluate("u => { document.getElementById('app').src = u }", self.base.rstrip("/") + path)
        self.page.wait_for_timeout(1500)
        self.app.wait_for_selector('#sel-process', state='attached', timeout=30000)
        self.wait(1.2)

    @property
    def app(self):
        return next(f for f in self.page.frames if f.parent_frame is not None)

    def head(self, kicker, title, steps=None):
        self.page.evaluate("""([k,t,s]) => {
            const g = i => document.getElementById(i);
            g('kicker').textContent = k; g('head').textContent = t;
            g('steps').innerHTML = (s||[]).map((x,i)=>`<li><b>${i+1}</b>${x}</li>`).join('');}""", [kicker, title, steps or []])

    def mark(self, i):
        self.page.evaluate("""i => document.querySelectorAll('#steps li').forEach((li,k)=>{li.className = k<i?'done':(k==i?'on':'')})""", i)

    def card(self, html=None):
        self.page.evaluate("""h => { const c = document.getElementById('card'); c.innerHTML = h||''; c.style.display = h ? 'flex' : 'none'; }""", html)

    def caption(self, text):
        self.page.evaluate("t => { document.getElementById('cap').textContent = t }", text)

    def say(self, key, fn=None, min_after=0.4, lead=None):
        """Satz sprechen (Untertitel + Audio-Marke), Aktion parallel ausführen, bis die Sprechzeit um ist."""
        from narration import N
        text = N[key]
        d = self.durs.get(key) or (len(text.split()) / 2.4 + 0.6)
        self.reset_scroll()
        t = time.time()
        self.caption(text)
        self.cues.append((t - self.t0, key, d))
        if fn:
            # Aktion erst nach einem Teil des Satzes, damit Bild und Wort zusammenpassen
            self.wait(min(3.0, d * 0.35) if lead is None else lead)
            fn()
        rest = d + min_after - (time.time() - t)
        if rest > 0:
            self.wait(rest)

    def point(self, sel, nth=0, hold=1.2):
        """Zeigt mit der Markierung auf ein Element, ohne zu tippen."""
        loc = self.app.locator(sel).nth(nth)
        if not loc.count() or not loc.is_visible():
            self.wait(hold)
            return
        loc.scroll_into_view_if_needed(timeout=15000)
        self.reset_scroll()
        box = loc.bounding_box()
        if box:
            self.app.evaluate("([x,y]) => window.__ring && window.__ring(x,y)", [
                (box["x"] - self._ox()) / SCALE + box["width"] / SCALE / 2, (box["y"] - self._oy()) / SCALE + box["height"] / SCALE / 2])
        self.wait(hold)

    def fade(self, on):
        self.page.evaluate("o => { document.getElementById('shade').style.opacity = o }", 1 if on else 0)

    # --- Bedienen --------------------------------------------------------
    def wait(self, s):
        self.page.wait_for_timeout(int(s * 1000))

    def tap(self, sel, after=0.7, nth=0):
        loc = self.app.locator(sel).nth(nth)
        loc.scroll_into_view_if_needed(timeout=15000)
        self.reset_scroll()
        box = loc.bounding_box()
        if box:
            self.app.evaluate("([x,y]) => window.__ring && window.__ring(x,y)", [
                (box["x"] - self._ox()) / SCALE + box["width"] / SCALE / 2, (box["y"] - self._oy()) / SCALE + box["height"] / SCALE / 2])
        self.wait(0.45)
        loc.click(timeout=15000)
        self.reset_scroll()
        self.wait(after)

    def reset_scroll(self):
        self.page.evaluate("document.scrollingElement.scrollTo(0, 0); document.body.scrollTo(0, 0)")

    def _canvas_xy(self, fx, fy):
        """Punkt in der 3D-Ansicht (Bruchteile von Breite/Höhe der Plattenfläche) in Seitenkoordinaten."""
        box = self.app.locator("#plate-wrap").bounding_box()
        return box["x"] + box["width"] * fx, box["y"] + box["height"] * fy

    def tap_canvas(self, fx, fy, after=1.0):
        x, y = self._canvas_xy(fx, fy)
        self.app.evaluate("([x,y]) => window.__ring && window.__ring(x,y)", [(x - self._ox()) / SCALE, (y - self._oy()) / SCALE])
        self.wait(0.45)
        self.page.mouse.click(x, y)
        self.wait(after)

    def drag_canvas(self, pts):
        x, y = self._canvas_xy(*pts[0])
        self.page.mouse.move(x, y)
        self.page.mouse.down()
        for fx, fy in pts[1:]:
            x, y = self._canvas_xy(fx, fy)
            self.page.mouse.move(x, y, steps=12)
        self.page.mouse.up()
        self.wait(0.8)

    def top(self):
        """Scrollt die App-Ansicht nach oben (Werkzeugleiste sichtbar)."""
        self.app.evaluate("() => { window.scrollTo(0, 0); document.querySelectorAll('.view, main, #view-prepare').forEach(e => e.scrollTop = 0); }")
        self.wait(0.4)

    def _ox(self):
        return self.page.evaluate("document.getElementById('app').getBoundingClientRect().left")

    def _oy(self):
        return self.page.evaluate("document.getElementById('app').getBoundingClientRect().top")

    def type(self, sel, text, delay=90, after=0.5):
        loc = self.app.locator(sel).first
        loc.click()
        loc.fill("")
        loc.press_sequentially(text, delay=delay)
        self.wait(after)

    def close(self):
        self.ctx.close()
        return self.page.video.path() if self.page.video else None
