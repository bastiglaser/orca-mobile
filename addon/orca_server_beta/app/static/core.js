// Gemeinsame Hilfen: API-Aufrufe, Zustand, Toast, Dialoge
export const $ = (s, el = document) => el.querySelector(s);
export const $$ = (s, el = document) => [...el.querySelectorAll(s)];

export async function api(path, opts = {}) {
  const o = { ...opts };
  if (o.json !== undefined) {
    o.body = JSON.stringify(o.json);
    o.headers = { ...(o.headers || {}), 'Content-Type': 'application/json' };
    delete o.json;
  }
  const r = await fetch('api/' + path, o);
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

export function dialog(text, { input = null, okText = 'OK', cancelText = 'Abbrechen', danger = false } = {}) {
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
    d.onclose = () => res(d.returnValue === 'ok' ? (input === null ? true : inp.value.trim()) : null);
    d.showModal();
    if (input !== null) setTimeout(() => inp.select(), 50);
  });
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
