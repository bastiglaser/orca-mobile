// Filament-Feuchte: Feuchte-/Temperatursensoren aus Home Assistant (Filamentboxen), im Gerät-Reiter unter der Steckdose
import { $, api, toast, emit } from './core.js';

let data = null, ents = null, draft = [];
let openBox = null;   // aufgeklappter Wochenverlauf (Nummer der Box)
const hist = {};      // Nummer → { at, d } oder { at, err }
const esc = v => String(v ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

export function initHumidity() {
  load();
  setInterval(load, 30000);
}

async function load() {
  try { data = await api('humidity'); } catch (_) { return; }
  render();
  emit('humidity-wet', (data.boxes || []).filter(b => b.humidity != null && b.humidity >= data.bad));
  if (openBox != null) loadHist(openBox);
}

// Farbe + Text nach Grenzwerten (nie nur Farbe: auch Symbol)
function level(h, d) {
  if (h == null) return ['', '–'];
  if (h >= d.bad) return ['err', '🔴 zu feucht'];
  if (h >= d.warn) return ['warn', '🟡 etwas feucht'];
  return ['ok', '🟢 trocken'];
}

function render() {
  const d = data, sheet = $('#hum-sheet');
  if (!d || !d.ha) { sheet.classList.add('hidden'); return; }
  sheet.classList.remove('hidden');
  const boxes = d.boxes || [];
  const cfg = d.cfg || d;
  const open = !!$('#hum-box').open;
  void open;
  $('#hum-sub').textContent = boxes.length ? boxes.map(b => b.humidity != null ? Math.round(b.humidity) + ' %' : '–').join(' · ') : 'nicht eingerichtet';
  const body = $('#hum-body');
  if (!boxes.length) {
    body.innerHTML = `<div class="note">Zeigt die Luftfeuchte deiner Filament- und Trockenboxen aus Home Assistant (z. B. Zigbee-Sensor in der Box).</div>
      <div class="row"><button data-act="hum-setup">⚙ Einrichten</button></div>`;
    return;
  }
  body.innerHTML = `<div class="list">${boxes.map((b, i) => {
    const [cls, txt] = level(b.humidity, d);
    return `<div class="item tap" data-act="hum-hist" data-i="${i}" role="button" tabindex="0" aria-expanded="${openBox === i}" title="Wochenverlauf ein-/ausblenden"><span class="grow"><b>${esc(b.name)}</b>${b.error ? `<br><small class="muted">${esc(b.error)}</small>` : `<br><small class="muted">${txt}</small>`}</span>
      <b class="${cls}">${b.humidity != null ? Math.round(b.humidity) + ' %' : '–'}</b>${b.temp != null ? `<span class="muted small">&nbsp;${b.temp.toFixed(1)} °C</span>` : ''}<span class="muted hum-arrow">${openBox === i ? '▾' : '▸'}</span></div>${openBox === i ? `<div class="hum-hist" id="hum-hist"></div>` : ''}`;
  }).join('')}</div>
    <div class="muted small">Gut: unter ${d.warn} % · feucht ab ${d.bad} %${openBox == null ? ' · Box antippen: Wochenverlauf' : ''}</div>
    <div class="row"><button class="ghost" data-act="hum-setup">⚙ Einrichten</button></div>`;
  if (openBox != null) drawHist();
}

// ---------------------------------------------------------------- Wochenverlauf
async function loadHist(i) {
  if (hist[i] && Date.now() - hist[i].at < 300000) return;
  hist[i] = { ...hist[i], at: Date.now() };
  try { hist[i] = { at: Date.now(), d: await api(`humidity/history/${i}`) }; } catch (e) { hist[i] = { at: 0, err: e.message }; }
  if (openBox === i) drawHist();
}

const W = 340, H = 150, L = 30, R = 6, T = 8, B = 20;   // Zeichenfläche und Ränder
const day = t => new Date(t * 1000).toLocaleDateString('de-DE', { weekday: 'short' });
const when = t => new Date(t * 1000).toLocaleString('de-DE', { weekday: 'short', day: 'numeric', month: 'numeric', hour: '2-digit', minute: '2-digit' });

function drawHist() {
  const el = $('#hum-hist'), h = hist[openBox];
  if (!el) return;
  if (h?.err) { el.innerHTML = `<div class="note warn">${esc(h.err)}</div>`; return; }
  if (!h?.d) { el.innerHTML = '<div class="muted small">Lade Verlauf aus Home Assistant …</div>'; return; }
  const p = h.d.points, known = p.filter(x => x[1] != null);
  if (known.length < 2) { el.innerHTML = '<div class="muted small">Noch kein Verlauf: Home Assistant hat für diesen Sensor noch keine Werte gespeichert.</div>'; return; }
  const { warn, bad } = data;
  const lo = Math.max(0, Math.floor((Math.min(h.d.min, warn) - 3) / 10) * 10), hi = Math.min(100, Math.ceil((Math.max(h.d.max, bad) + 3) / 10) * 10);
  const t0 = p[0][0], t1 = p[p.length - 1][0];
  const x = t => L + (t - t0) / (t1 - t0) * (W - L - R), y = v => T + (hi - v) / (hi - lo) * (H - T - B);
  let line = '', gap = true;
  for (const [t, v] of p) { if (v == null) { gap = true; continue; } line += `${gap ? 'M' : 'L'}${x(t).toFixed(1)} ${y(v).toFixed(1)}`; gap = false; }
  // Lücken ab 6 Stunden beschriften und den Höchstwert an die Kurve schreiben
  let holes = '', from = null;
  p.forEach(([t, v], i) => {
    if (v == null) { from ??= t; if (i < p.length - 1) return; }
    if (from != null && t - from >= 6 * 3600) holes += `<text x="${(x(from) + x(t)) / 2}" y="${H - B - 8}" text-anchor="middle">${t - from >= 20 * 3600 ? 'keine Daten' : '–'}</text>`;
    from = null;
  });
  const topP = known.reduce((a, b) => (b[3] > a[3] ? b : a)), tx = x(topP[0]);
  const peak = `<text class="peak" x="${Math.min(Math.max(tx, L + 14), W - 20)}" y="${y(topP[1]) - 6}" text-anchor="middle">${Math.round(topP[3])} %</text>`;
  let days = '';
  const d = new Date(t0 * 1000); d.setHours(24, 0, 0, 0);
  for (; d / 1000 <= t1; d.setDate(d.getDate() + 1)) {
    const a = x(d / 1000);
    days += `<line class="grid" x1="${a}" x2="${a}" y1="${T}" y2="${H - B}"/>`;
    if (a < W - 24) days += `<text x="${a + 3}" y="${H - 6}">${day(d / 1000)}</text>`;
  }
  const limit = (v, cls, name) => `<line class="lim ${cls}" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text x="${L + 3}" y="${y(v) - 3}">${name}</text><text x="${L - 4}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
  const last = known[known.length - 1], ago = p[Math.max(0, p.length - 25)][1];
  const cur = data.boxes[openBox]?.humidity ?? last[1];
  const diff = ago != null ? cur - ago : null;
  const trend = diff == null ? '' : Math.abs(diff) < 1 ? ' · seit gestern gleich' : ` · seit gestern von ${Math.round(ago)} auf ${Math.round(cur)} %`;
  el.innerHTML = `<div class="small" id="hum-read"></div>
    <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Luftfeuchte der letzten 7 Tage: ${h.d.min} bis ${h.d.max} Prozent">${days}
      <path class="curve" d="${line}"/>${limit(warn, 'warn', 'etwas feucht')}${limit(bad, 'bad', 'zu feucht')}${holes}${peak}<g id="hum-mark"></g></svg>`;
  const read = $('#hum-read'), mark = $('#hum-mark'), svg = el.querySelector('svg');
  const base = () => { read.textContent = `Letzte 7 Tage: ${Math.round(h.d.min)} bis ${Math.round(h.d.max)} %${trend}`; mark.innerHTML = `<circle cx="${x(last[0])}" cy="${y(last[1])}" r="4"/>`; };
  base();
  svg.onpointermove = svg.onpointerdown = e => {
    const r = svg.getBoundingClientRect(), t = t0 + ((e.clientX - r.left) / r.width * W - L) / (W - L - R) * (t1 - t0);
    const n = known.reduce((a, b) => (Math.abs(b[0] - t) < Math.abs(a[0] - t) ? b : a));
    read.textContent = `${when(n[0])}: ${n[1].toFixed(0)} %`;
    mark.innerHTML = `<line x1="${x(n[0])}" x2="${x(n[0])}" y1="${T}" y2="${H - B}"/><circle cx="${x(n[0])}" cy="${y(n[1])}" r="4"/>`;
  };
  svg.onpointerleave = e => { if (e.pointerType === 'mouse') base(); };   // am Handy bleibt der angetippte Wert stehen
}

function opts(list, cur, empty) {
  const known = list.some(x => x.id === cur);
  return `<option value="">${empty}</option>` + (cur && !known ? `<option value="${esc(cur)}" selected>${esc(cur)} (nicht gefunden)</option>` : '')
    + list.map(x => `<option value="${esc(x.id)}"${x.id === cur ? ' selected' : ''}>${esc(x.name)}${x.state != null ? ` (${esc(x.state)}${x.unit ? ' ' + esc(x.unit) : ''})` : ''}</option>`).join('');
}

function drawList() {
  $('#hum-list').innerHTML = draft.map((b, i) => `<div class="sheet" data-i="${i}">
    <label>Name<input class="hum-name" value="${esc(b.name)}" maxlength="40" placeholder="z. B. Trockenbox PLA"></label>
    <label>Feuchtesensor<select class="hum-h">${opts(ents.humidity, b.humidity, '– wählen –')}</select></label>
    <label>Temperatur (optional)<select class="hum-t">${opts(ents.temperature, b.temp, '– keine –')}</select></label>
    <div class="row end"><button class="ghost" data-act="hum-del" data-i="${i}">🗑 Entfernen</button></div></div>`).join('');
}

function readDraft() {
  draft = [...$('#hum-list').querySelectorAll('div[data-i]')].map(e => ({
    name: e.querySelector('.hum-name').value.trim(), humidity: e.querySelector('.hum-h').value, temp: e.querySelector('.hum-t').value }));
}

async function openSetup() {
  $('#modal-hum').classList.remove('hidden');
  $('#hum-list').innerHTML = '<div class="note">Lade Sensoren aus Home Assistant …</div>';
  try { ents = await api('humidity/entities'); } catch (e) { toast(e.message, true); return; }
  draft = (data?.cfg?.boxes || []).map(b => ({ ...b }));
  if (!draft.length) draft.push({ name: '', humidity: '', temp: '' });
  $('#hum-warn').value = data?.warn ?? 30;
  $('#hum-bad').value = data?.bad ?? 45;
  drawList();
}

async function save() {
  readDraft();
  const boxes = draft.filter(b => b.humidity).map(b => ({ ...b, name: b.name || ents.humidity.find(x => x.id === b.humidity)?.name || b.humidity }));
  await api('humidity/config', { method: 'PUT', json: { boxes, warn: +$('#hum-warn').value || 30, bad: +$('#hum-bad').value || 45 } });
  $('#modal-hum').classList.add('hidden');
  toast('Gespeichert');
  openBox = null;
  for (const k in hist) delete hist[k];
  $('#hum-box').open = true;
  load();
}

export async function humidityAction(act, btn) {
  try {
    if (act === 'hum-hist') {
      const i = +btn.dataset.i;
      openBox = openBox === i ? null : i;
      render();
      if (openBox != null) loadHist(i).then(() => $('#hum-hist')?.scrollIntoView({ block: 'nearest' }));
    }
    else if (act === 'hum-setup') await openSetup();
    else if (act === 'hum-close') $('#modal-hum').classList.add('hidden');
    else if (act === 'hum-save') await save();
    else if (act === 'hum-add') { readDraft(); draft.push({ name: '', humidity: '', temp: '' }); drawList(); }
    else if (act === 'hum-del') { readDraft(); draft.splice(+btn.dataset.i, 1); drawList(); }
  } catch (e) { toast(e.message, true); }
}
