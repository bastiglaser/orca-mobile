// Gemeinsame Hilfen: API-Aufrufe, Zustand, Toast, Dialoge
/** Text für HTML: Namen aus Dateien, Profilen und vom Drucker nie ungeprüft einsetzen. */
export const esc = t => String(t ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const $ = (s, el = document) => el.querySelector(s);
export const $$ = (s, el = document) => [...el.querySelectorAll(s)];

export async function api(path, opts = {}) {
  const o = { ...opts };
  if (o.json !== undefined) {
    o.body = JSON.stringify(o.json);
    o.headers = { ...(o.headers || {}), 'Content-Type': 'application/json' };
    delete o.json;
  }
  // Zeitlimit: Bei hängender Verbindung (VPN, schlechtes Netz) blieb fetch sonst ewig offen → Slice-Abfrage/Oberfläche hing.
  // Uploads (FormData) und Druckerübertragung ohne Limit; sonst GET 20 s, Schreibzugriffe 60 s. opts.timeout (ms) überschreibt, 0 = aus.
  const tmo = o.timeout !== undefined ? o.timeout
    : (o.body instanceof FormData || path.startsWith('printer/send') || path === 'queue/confirm') ? 0
    : (!o.method || o.method === 'GET') ? 20000 : 60000;
  delete o.timeout;
  if (tmo && !o.signal) o.signal = AbortSignal.timeout(tmo);
  let r;
  try { r = await fetch('api/' + path, o); } catch (e) {
    if (e && e.name === 'TimeoutError') {
      const te = new TypeError('Zeitüberschreitung – Verbindung zu langsam (fetch)');  // TypeError: wie ein Netzfehler behandeln (Wiederholen)
      te.timeout = true;
      throw te;
    }
    throw e;
  }
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch (_) { /* ignore */ }
    if (!msg) msg = `Fehler ${r.status}`;  // statusText kann leer sein (HTTP/2, Ingress) – nie eine leere Meldung zeigen
    throw new Error(msg);
  }
  const ct = r.headers.get('content-type') || '';
  return ct.includes('json') ? r.json() : r;
}

export const enc = encodeURIComponent;

// 3D-Ansicht nur zeichnen, wenn sich etwas geändert hat (statt 60–144× pro Sekunde dasselbe Bild) → schont CPU/GPU am PC.
// frame() zeichnet ein Bild; Rückgabe: redraw() – beliebig oft aufrufbar, höchstens ein Bild je Bildschirm-Takt.
export function onDemand(canvas, controls, frame) {
  let queued = false;
  const redraw = () => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => {
      queued = false;
      if (!canvas.offsetParent) return;  // Reiter nicht sichtbar; beim Öffnen meldet sich der ResizeObserver
      controls.update();                 // Nachlauf der Drehung: meldet „change“, solange sie sich noch bewegt
      frame();
    });
  };
  controls.addEventListener('change', redraw);
  canvas.addEventListener('webglcontextrestored', redraw);
  // zurück aus dem Hintergrund: manche Browser/WebViews verwerfen das Bild
  document.addEventListener('visibilitychange', redraw);
  for (const ev of ['pageshow', 'focus', 'orca-resume']) window.addEventListener(ev, redraw);
  return redraw;
}

// Inhalt einer 3D-Gruppe entfernen und den Grafikspeicher freigeben (clear() allein gibt ihn nicht frei)
export function disposeGroup(group) {
  group.traverse(x => {
    x.geometry?.dispose();
    if (x.material) { x.material.map?.dispose(); x.material.dispose(); }
  });
  group.clear();
}

// globaler Zustand
export const S = {
  meta: null,          // Einstellungs-Metadaten aus dem Orca-Quellcode
  state: null,         // Server-Zustand (Auswahl, Drucker-IP, Platte)
  presets: { machine: [], process: [], filament: [] },
  edits: { machine: {}, process: {}, filament: {} }, // ungespeicherte Änderungen (gelten auch fürs Slicen)
  currentJob: null,
  bus: new EventTarget(),
};
export const emit = (name, detail) => S.bus.dispatchEvent(new CustomEvent(name, { detail }));
export const on = (name, fn) => S.bus.addEventListener(name, e => fn(e.detail));

export async function saveState(patch) {
  S.state = await api('state', { method: 'PUT', json: patch });
  return S.state;
}

let toastT;
export function toast(msg, err = false) {
  const t = $('#toast');
  t.textContent = msg;
  t.className = 'show' + (err ? ' err' : '');
  clearTimeout(toastT);
  toastT = setTimeout(() => (t.className = ''), err ? 5000 : 2600);
}

/** Liefert true (oder den Text), null bei Abbrechen und 'extra' beim dritten Knopf. */
export function dialog(text, { extraText = '', input = null, okText = 'OK', cancelText = 'Abbrechen', danger = false } = {}) {
  return new Promise(res => {
    const d = $('#dlg');
    $('#dlg-text').textContent = text;
    const inp = $('#dlg-input');
    inp.classList.toggle('hidden', input === null);
    inp.value = input ?? '';
    const ok = d.querySelector('button[value=ok]');
    ok.textContent = okText;
    ok.classList.toggle('danger', danger);
    d.querySelector('button[value=cancel]').textContent = cancelText;
    const third = d.querySelector('button[value=extra]');
    third.textContent = extraText; third.classList.toggle('hidden', !extraText);
    d.onclose = () => res(d.returnValue === 'extra' ? 'extra' : d.returnValue === 'ok' ? (input === null ? true : inp.value.trim()) : null);
    // Eingabetaste im Textfeld heißt „OK“, nicht der erste Knopf (Abbrechen)
    inp.onkeydown = e => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); d.close('ok'); } };
    d.returnValue = '';   // Escape/Zurück-Taste zählt nie als vorige Antwort
    d.showModal();
    if (input !== null) setTimeout(() => inp.select(), 50);
  });
}

/** Zurück-Taste und Escape schließen das offene Fenster, statt die App zu verlassen. */
export function initBack() {
  const open = () => [...document.querySelectorAll('.modal:not(.hidden), #dlg[open]')].pop();
  const shut = m => {
    if (m.id === 'dlg') return m.close();
    const b = m.querySelector('[data-act$=-close], [data-act$=-cancel], [data-x], [data-skip], .row.end .ghost');
    if (b) b.click(); else m.classList.add('hidden');
  };
  let own = false;   // das Zurück kam von uns (Fenster wurde per Knopf geschlossen)
  const sync = () => {
    const m = open(), here = !!history.state?.omWindow;
    if (m && !here && !own) history.pushState({ omWindow: true }, '');
    else if (!m && here && !own) { own = true; history.back(); }
  };
  window.addEventListener('popstate', () => {
    if (own) own = false; else { const m = open(); if (m) shut(m); }
    setTimeout(sync, 0);
  });
  document.addEventListener('keydown', e => { const m = open(); if (e.key === 'Escape' && !e.defaultPrevented && m && m.id !== 'dlg') shut(m); });
  const seen = new MutationObserver(sync);
  document.querySelectorAll('.modal, #dlg').forEach(m => seen.observe(m, { attributes: true, attributeFilter: ['class', 'open'] }));
  sync();
}

export function fmtTime(sec) {
  if (sec == null || isNaN(sec)) return '–';
  sec = Math.max(0, Math.round(sec));
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60);
  return h ? `${h} h ${m} min` : `${m} min`;
}

export function label(o, key) {
  return (o && (o.label_de || o.full_label_de || o.label)) || key;
}

/** Zugeklappte Bereiche rund um ein Element öffnen, bevor dorthin gesprungen wird. */
export function reveal(el) { for (let d = el?.closest('details'); d; d = d.parentElement?.closest('details')) d.open = true; return el; }

/** Bereiche mit data-keep bleiben auf diesem Gerät so auf- oder zugeklappt, wie man sie verlässt. */
export function keepFolds() {
  const KEY = 'om_folds';
  let st = {};
  try { st = JSON.parse(localStorage.getItem(KEY)) || {}; } catch (_) { /* ohne Speicher */ }
  $$('details[data-keep]').forEach(d => {
    if (st[d.id]) d.open = true;
    d.querySelector('summary').addEventListener('click', () => { st[d.id] = d.open ? 0 : 1; try { localStorage.setItem(KEY, JSON.stringify(st)); } catch (_) { /* egal */ } });
  });
}
