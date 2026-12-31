// Gerät: Status, Kamera, Steuerung und Dateien des aktiven Druckers
import { $, api, S, on, emit, toast, dialog, fmtTime } from './core.js';
import { confirmPlateEmpty } from './jobs.js';
import { activePrinter } from './printersetup.js';

const TYPE_NAME = { sdcp: 'Elegoo SDCP', moonraker: 'Klipper/Moonraker', octoprint: 'OctoPrint', prusalink: 'PrusaLink', bambu: 'Bambu LAN (Test)', none: 'nur slicen' };

let timer = null, camOn = false, light = false, lastS = null;

export function initDevice() {
  $('#dry-mat')?.addEventListener('change', dryPick);
  const p = activePrinter();
  $('#dev-conninfo').textContent = p ? [p.machine || p.vendor, TYPE_NAME[p.type] || p.type, p.host, p.source === 'ha' && 'aus HA-Konfiguration'].filter(Boolean).join(' · ')
    : 'Noch kein Drucker eingerichtet – tippe auf „＋ Drucker“.';
  if (p) $('#dev-name').textContent = p.name;
  poll();
  timer = setInterval(poll, 2000);
  initReconnect();
  initJog();
}

// ---------------------------------------------------------------- Kopf bewegen (Tasten beim Kamerabild)
// Zweck: fertige PLA-Teile per Kamera beobachten und mit dem Kopf vorsichtig von der Platte schieben.
// Sicherheit: Server erlaubt nur ±0,1/1/10 mm, langsam, eine Bewegung nach der anderen, nie während eines Drucks.
let jogStep = 1, jogBusy = false;
function initJog() {
  const pad = $('#jog-pad');
  pad.querySelectorAll('[data-step]').forEach(b => b.addEventListener('click', () => {
    jogStep = Number(b.dataset.step);
    pad.querySelectorAll('[data-step]').forEach(x => x.classList.toggle('on', x === b));
  }));
  pad.querySelectorAll('[data-mv]').forEach(b => b.addEventListener('click', async () => {
    if (jogBusy) return;  // Doppeltipp: keine zweite Bewegung hinterher
    let [axis, dir] = b.dataset.mv.split(',');
    if (axis === 'Z' && lastS && lastS.caps && lastS.caps.bed_z) dir = -dir;  // Bett-Drucker (CC): Pfeil = Richtung des Betts
    jogBusy = true; b.classList.add('on');
    jogInfo(`${axis} ${dir > 0 ? '+' : '−'}${String(jogStep).replace('.', ',')} mm …`);
    try {
      const r = await api('printer/move', { method: 'POST', json: { axis, dist: Number(dir) * jogStep } });
      if (r.coord) lastS = { ...(lastS || {}), coord: r.coord };
      jogInfo();
    } catch (e) { jogInfo(e.message, true); } finally { jogBusy = false; b.classList.remove('on'); }
  }));
}
function jogInfo(text, err) {
  const el = $('#jog-info');
  const c = lastS && lastS.coord ? String(lastS.coord).split(',').map(v => Number(v).toFixed(1).replace('.', ',')) : null;
  el.textContent = text || (c ? `Position X ${c[0]} · Y ${c[1]} · Z ${c[2]}` : 'Nur ohne laufenden Druck');
  el.classList.toggle('err', !!err);
}
// Zustände, in denen ein Druck läuft (SDCP-Codes; andere Drucker melden 13/16)
const RUNNING = [1, 2, 10, 12, 13, 15, 16, 18, 19, 20, 21];
function jogState(s) {
  const caps = s.caps || {};
  const busy = !s.connected || [1, 2, 5, 6, 7, 10, 11, 12, 13, 15, 16, 17, 18, 19, 20, 21, 22].includes(s.state_code);
  $('#cam-jog').classList.toggle('hidden', !(caps.move || caps.heat));
  if (!(caps.move || caps.heat)) $('#jog-pad').classList.add('hidden');
  $('#heat-box').classList.toggle('hidden', !caps.heat);
  document.querySelectorAll('#jog-pad .jog-z1, #jog-pad .jog-z2').forEach(b => {
    const up = b.classList.contains('jog-z1') !== !!caps.bed_z;  // bed_z: ↑ = Bett hoch (Z-Wert kleiner)
    b.title = up ? 'Abstand Düse–Bett größer' : 'Abstand Düse–Bett kleiner';
    if (caps.bed_z) b.title = b.classList.contains('jog-z1') ? 'Bett hoch' : 'Bett runter';
  });
  $('#heat-ch-wrap').classList.toggle('hidden', !caps.chamber_heat);
  heatLive(s);
  $('#jog-pad').classList.toggle('busy', busy);
  if (!jogBusy && !$('#jog-info').classList.contains('err')) jogInfo(busy ? (s.connected ? 'Gesperrt: Druck läuft' : 'Drucker getrennt') : '');
}
// ---------------------------------------------------------------- Temperatur & Vorheizen (ASA/ABS)
const hint = (v, t) => (v != null ? Math.round(v) : '');
let soakNotified = null;
function heatLive(s) {
  const el = $('#heat-live');
  const pre = s.preheat;
  const t = v => (v == null ? '–' : `${Math.round(v)} °C`);
  const base = `Düse ${t(s.nozzle)}${s.nozzle_target ? '/' + Math.round(s.nozzle_target) : ''} · Bett ${t(s.bed)}${s.bed_target ? '/' + Math.round(s.bed_target) : ''}${s.chamber != null ? ' · Raum ' + t(s.chamber) : ''}`;
  let txt = base;
  if (pre) {
    const left = Math.max(0, Math.round(pre.until - Date.now() / 1000));
    const dry = pre.kind === 'dry';
    const rest = dry ? `${Math.floor(left / 3600)}:${String(Math.floor(left % 3600 / 60)).padStart(2, '0')} h` : `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')} min`;
    txt = `${dry ? '🧺' : '🔥'} ${pre.name}${dry ? '' : ' Vorheizen'}: noch ${rest} · ${base}`;
    if (pre.kind !== 'dry' && s.chamber != null && s.chamber >= pre.ready && soakNotified !== pre.until) {
      soakNotified = pre.until;
      toast(`Bauraum ${Math.round(s.chamber)} °C – warm genug, du kannst den Druck starten`);
    }
  }
  el.textContent = txt;
  const bn = $('#dry-banner');
  if (bn) {
    const dry = pre && pre.kind === 'dry';
    bn.classList.toggle('hidden', !dry);
    if (dry) {
      const left = Math.max(0, Math.round(pre.until - Date.now() / 1000));
      bn.textContent = !left ? `🧺 Trockenzeit ist um. ${s.connected ? 'Bett wird ausgeschaltet …' : 'Drucker nicht erreichbar, bitte Bett prüfen. Es geht aus, sobald er wieder antwortet.'}` : `🧺 Trocknet: Rest ${Math.floor(left / 3600)}:${String(Math.floor(left % 3600 / 60)).padStart(2, '0')} h · Bett ${t(s.bed)} / Soll ${s.bed_target ? Math.round(s.bed_target) + ' °C' : '–'}`;
    }
  }
  const soak = $('#mc-soak-live');
  if (soak) soak.textContent = pre ? txt : base;
  for (const [id, v] of [['#heat-noz', s.nozzle_target], ['#heat-bed', s.bed_target], ['#heat-ch', s.chamber_target]]) $(id).placeholder = v != null ? String(hint(v)) : '';
}
const HEAT_MAX = { nozzle: 300, bed: 110, chamber: 60 };
const HEAT_ID = { nozzle: '#heat-noz', bed: '#heat-bed', chamber: '#heat-ch' };
const HEAT_NAME = { nozzle: 'Düse', bed: 'Bett', chamber: 'Raum' };
async function heatSet() {
  const body = {};
  for (const k of Object.keys(HEAT_ID)) if ($(HEAT_ID[k]).value !== '') body[k] = Number($(HEAT_ID[k]).value);
  if (!Object.keys(body).length) return toast('Bitte eine Temperatur eingeben', true);
  const on = Object.entries(body).filter(([, v]) => v > 0).map(([k, v]) => `${HEAT_NAME[k]} ${v} °C`);
  if (on.length && !(await dialog(`Heizen: ${on.join(', ')}? Der Drucker heizt sofort auf. Ein Druck startet dadurch nie.`, { okText: '🔥 Heizen', cancelText: 'Abbrechen' }))) return;
  await api('printer/temps', { method: 'POST', json: body });
  toast('Temperatur gesetzt');
}
// ±5 °C bzw. Aus für einen Kanal; Grundlage ist die aktuelle Zieltemperatur (Max-Grenzen wie im Server)
// Popup: Zieltemperatur eintippen, Ist/Soll live
let hdKind = null;
const HD_KEYS = { nozzle: ['nozzle', 'nozzle_target'], bed: ['bed', 'bed_target'] };
function heatDlgLive(s) {
  if (!hdKind || !$('#heat-dlg').open) return;
  const [a, b] = HD_KEYS[hdKind];
  $('#hd-is').textContent = s[a] == null ? '–' : `${Math.round(s[a])} °C`;
  $('#hd-tgt').textContent = s[b] ? `${Math.round(s[b])} °C` : 'aus';
}
function heatDlgOpen(k) {
  if (!$(k === 'nozzle' ? '#t-noz-w' : '#t-bed-w').dataset.on) return;
  hdKind = k;
  $('#hd-title').textContent = `${HEAT_NAME[k]}-Temperatur`;
  $('#hd-in').max = HEAT_MAX[k];
  $('#hd-in').value = lastS?.[HD_KEYS[k][1]] ? Math.round(lastS[HD_KEYS[k][1]]) : '';
  $('#heat-dlg').showModal();
  if (lastS) heatDlgLive(lastS);
}
async function heatDlgApply(off) {
  const k = hdKind, raw = $('#hd-in').value;
  const v = off ? 0 : Number(raw);
  if (!off && (raw === '' || isNaN(v) || v < 0 || v > HEAT_MAX[k])) return toast(`${HEAT_NAME[k]}: 0 … ${HEAT_MAX[k]} °C eingeben`, true);
  const was = Number(lastS?.[HD_KEYS[k][1]] || 0);
  const inPrint = !!lastS?.connected && [1, 2, 5, 6, 10, 11, 12, 13, 15, 16, 17, 18, 19, 20, 21, 22].includes(lastS.state_code);
  if ((v > 0 && was === 0) || inPrint) {
    $('#heat-dlg').close();
    if (!(await dialog(`${HEAT_NAME[k]} ${v ? `auf ${v} °C` : 'AUSSCHALTEN'} ${inPrint ? (v ? 'ändern' : '(Druck läuft!)') + '? Läuft gerade ein Druck: Die Änderung gilt sofort, bis der Druck endet oder das Programm (z. B. beim Filamentwechsel) die Temperatur neu setzt.' : 'heizen? Der Drucker heizt sofort auf. Ein Druck startet dadurch nie.'}`, { okText: inPrint ? 'Ändern' : '🔥 Heizen', cancelText: 'Abbrechen' }))) return;
  }
  try {
    await api('printer/temps', { method: 'POST', json: { [k]: v, live: true } });
    toast(v ? `${HEAT_NAME[k]} Ziel ${v} °C` : `${HEAT_NAME[k]} aus`);
    if ($('#heat-dlg').open) $('#heat-dlg').close();
    poll();
  } catch (e) { toast(e.message || 'Fehler', true); }
}
async function heatAdj(k, d) {
  const tgt = Number(lastS?.[{ nozzle: 'nozzle_target', bed: 'bed_target', chamber: 'chamber_target' }[k]] || 0);
  const v = d === 0 ? 0 : Math.max(0, Math.min(HEAT_MAX[k], Math.round((tgt || Number($(HEAT_ID[k]).value) || 0) + d)));
  if (v > 0 && tgt === 0 && !(await dialog(`${HEAT_NAME[k]} auf ${v} °C heizen? Der Drucker heizt sofort auf. Ein Druck startet dadurch nie.`, { okText: '🔥 Heizen', cancelText: 'Abbrechen' }))) return;
  await api('printer/temps', { method: 'POST', json: { [k]: v } });
  $(HEAT_ID[k]).value = '';
  toast(v ? `${HEAT_NAME[k]} Ziel ${v} °C` : `${HEAT_NAME[k]} aus`);
  poll();
}
export async function heatSoak(minutes) {
  const r = await api('printer/preheat', { method: 'POST', json: { preset: 'asa_abs', minutes } });
  toast(`Vorheizen ${r.name}: Bett ${r.bed} °C für ${r.minutes} min`);
  poll();
}
const DRY_PRE = { pla: [50, 5], petg: [65, 6], tpu: [55, 6], abs_asa: [80, 5], pa: [80, 8], pc: [80, 6] };
export function dryPick() {
  const p = DRY_PRE[$('#dry-mat').value];
  if (p) { $('#dry-bed').value = p[0]; $('#dry-h').value = p[1]; }
}
async function dryGo() {
  const bed = Number($('#dry-bed').value), hours = Number($('#dry-h').value);
  const label = $('#dry-mat').selectedOptions[0].textContent;
  if (!(await dialog(`${label} trocknen: Bett ${bed} °C für ${hours} h? Der Drucker heizt sofort das Bett, die Spule muss unter einem Deckel auf dem Bett liegen. Nach Ablauf geht das Bett aus und du wirst benachrichtigt. Ein Druck startet dadurch nie.`, { okText: '🧺 Trocknen starten', cancelText: 'Abbrechen' }))) return;
  const er = $('#dry-err');
  er.classList.add('hidden');
  try {
    const r = await api('printer/dry', { method: 'POST', json: { bed, hours, label } });
    toast(`✔ Trocknen gestartet: Bett ${r.bed} °C für ${hours} h`);
  } catch (e) {
    er.textContent = `❌ Trocknen nicht gestartet: ${e.message || 'Fehler'}`;
    er.classList.remove('hidden');
    toast('Trocknen nicht gestartet', true);
  }
  poll();
}
async function jogHome() {
  // Bewusst nur X/Y: eine Z-Referenzfahrt fährt die Düse in der Bettmitte aufs Bett – dort liegen ja noch Teile
  if (!(await dialog('Referenzfahrt X/Y? Der Kopf fährt an den Rand, die Höhe (Z) bleibt. Nötig, wenn der Drucker nach dem Druck die Motoren ausgeschaltet hat.',
    { okText: '🏠 X/Y fahren', cancelText: 'Abbrechen' }))) return;
  jogBusy = true; jogInfo('Referenzfahrt X/Y …');
  try { await api('printer/home', { method: 'POST', json: { axes: 'XY' } }); jogInfo(); } catch (e) { jogInfo(e.message, true); } finally { jogBusy = false; }
}

// Z-Referenzfahrt: Manche Drucker (Centauri Carbon) bewegen erst nach vollständiger Referenzfahrt. Dabei fährt die Höhe
// (Bett/Düse) an – nur nach ausdrücklicher Bestätigung, weil dabei die Düse aufs Bett oder auf ein Teil treffen könnte.
async function jogHomeZ() {
  if (!(await dialog('Z-Referenzfahrt: Der Drucker fährt die Höhe an. Wo dabei die Düse hinfährt (hier an der Ecke oder in der Bettmitte), hängt vom Drucker ab – liegen noch Teile auf der Platte, kann sie aufsetzen. Erst X/Y referenzieren (🏠) und Platte frei räumen. Fortfahren?',
    { okText: '🏠 Z fahren', cancelText: 'Abbrechen', danger: true }))) return;
  jogBusy = true; jogInfo('Referenzfahrt Z …');
  try { await api('printer/home', { method: 'POST', json: { axes: 'Z' } }); jogInfo(); } catch (e) { jogInfo(e.message, true); } finally { jogBusy = false; }
}

// ---------------------------------------------------------------- Kamera + Wiederverbinden
// Nach Netzwechsel (Firmen-WLAN → VPN), Handy-Standby oder Tab im Hintergrund hingen Kamera und Licht,
// bis Orca neu gestartet wurde. Jetzt: Kamera im Hintergrund aus (gibt den Platz am Drucker frei),
// beim Zurückkommen / wieder online neu verbinden und die Kamera frisch starten.
// Live-Bild: Die Oberfläche holt sich immer das NEUESTE Bild (camPull). Bei langsamer Verbindung (VPN, Nabu Casa) fallen
// Bilder weg, statt dass das Video immer weiter hinterherhinkt; reicht das nicht, schickt der Server kleinere Bilder.
// Rückfall, wenn das nicht geht (z. B. Kamera ohne JPEG): der Dauerstrom api/printer/camera direkt im <img>.
// Nach dem Zurückholen der App hängen Anfragen gern auf einer toten Verbindung oder das VPN ist noch nicht da. Darum: erste
// Anfragen früh abbrechen und neu stellen, bei fehlendem Netz CAM_PATIENCE lang weiterversuchen.
const CAM_WAIT = [5000, 10000, 30000], CAM_PATIENCE = 60000;
let camSnap = false, camRun = 0, camAbort = null, camStale;
async function camPull() {
  const run = ++camRun, img = $('#dev-cam'), viewer = Math.random().toString(36).slice(2);
  camSnap = true;
  camAbort = new AbortController();
  const stop = camAbort.signal, on = () => camOn && run === camRun;
  let shown = 0, fails = 0, lastOk = Date.now(), q = 0, ms = 0, changed = 0, hold = 15000;
  const worker = async second => {
    while (on()) {
      // zweite Anfrage überbrückt die Laufzeit; bei langsamer Übertragung würde sie nur Bandbreite wegnehmen
      if (second && (!shown || ms > 120 || fails)) { await new Promise(r => setTimeout(r, 300)); continue; }
      const ac = new AbortController(), end = () => ac.abort(), tm = setTimeout(end, CAM_WAIT[Math.min(fails, 2)]);
      stop.addEventListener('abort', end);
      try {
        const r = await fetch(`api/printer/camera/frame?v=${viewer}&q=${q}`, { cache: 'no-store', signal: ac.signal });
        if (!r.ok) {
          let msg = '';
          try { msg = (await r.json()).detail || ''; } catch (_) { /* kein JSON */ }
          throw Object.assign(new Error(msg || `HTTP ${r.status}`), { status: r.status });
        }
        const t = performance.now(), blob = await r.blob(), n = +r.headers.get('X-Frame') || shown + 1;
        if (!on()) return;
        fails = 0; camRetry = 0; lastOk = Date.now();
        // Übertragungszeit je Bild (gleitend) → Bildgröße anpassen, nicht ständig hin und her
        ms = ms * 0.8 + (performance.now() - t) * 0.2;
        const now = Date.now();
        if (ms > 110 && q < 2) { q++; ms = 60; if (changed) hold = Math.min(hold * 2, 120000); changed = now; }
        else if (ms < 25 && q > 0 && now - changed > hold) { q--; changed = now; }
        if (n <= shown && n > shown - 20) continue;  // überholt
        shown = n;
        const old = img.getAttribute('src') || '';
        img.src = URL.createObjectURL(blob);
        if (old.startsWith('blob:')) URL.revokeObjectURL(old);
        img.classList.remove('stale');
        clearTimeout(camStale);
        camStale = setTimeout(() => img.classList.add('stale'), 4000);  // steht das Bild, sieht man es (abgedunkelt)
        await img.decode().catch(() => {});
      } catch (e) {
        if (!on()) return;
        if (second) { await new Promise(r => setTimeout(r, 1000)); continue; }
        if (e.status === 415 || e.status === 404) return camStream();
        if (++fails > 2 && (e.status || Date.now() - lastOk > CAM_PATIENCE)) {
          const why = e.status ? e.message : await camProbe();
          if (!on()) return;
          camLost();
          return toast(`Kamera getrennt${why ? ': ' + why : ''} – zum Neustart „📷 Kamera an“ tippen`, true);
        }
        // hing die Anfrage (Abbruch durch CAM_WAIT), ist schon genug gewartet
        await new Promise(r => setTimeout(r, e.name === 'AbortError' ? 200 : Math.min(2000 * fails, 4000)));
      } finally { clearTimeout(tm); stop.removeEventListener('abort', end); }
    }
  };
  worker(false);
  worker(true);
}
function camStop() {
  camRun++;
  camAbort?.abort();
  camSnap = false;
  clearTimeout(camStale);
  $('#dev-cam').classList.remove('stale');
}
// Von selbst abgebrochen (nicht vom Nutzer ausgeschaltet): beim Zurückkommen / wieder online von allein neu starten
function camLost() {
  camSet(false);
  camPaused = true;
}
// Nach längerer Pause lädt die Android-App die Seite neu: lief die Kamera vorher, beim Öffnen von „Gerät“ wieder starten
export function camRestore() {
  let was = '';
  try { was = sessionStorage.getItem('om-cam'); } catch (_) { /* ohne Speicher */ }
  if (was && !camOn && !camPaused) camSet(true);
}
function camStream() {
  camStop();
  $('#dev-cam').src = `api/printer/camera?t=${Date.now()}`;
}
function camSet(on) {
  camStop();
  camOn = on;
  const img = $('#dev-cam');
  // Kein src='' zwischendurch: das löst ein error-Ereignis aus, das als Kamerafehler zählt (→ „Kamera getrennt“ im Browser).
  // Beim Neuverbinden bleibt das letzte Bild stehen, bis das neue da ist.
  if (on) camPull();
  else {
    const old = img.getAttribute('src') || '';
    img.removeAttribute('src');
    if (old.startsWith('blob:')) URL.revokeObjectURL(old);
  }
  $('#cam-btn').textContent = on ? '✕' : '📷 Kamera an';
  $('#cam-btn').style.cssText = on ? 'position:absolute;top:6px;right:6px;min-height:32px' : '';
  $('#cam-full').classList.toggle('hidden', !on);
  img.style.touchAction = on ? 'none' : '';
  if (!on) zoomReset();
  if (!on && !camPaused) camFull(false);
}

// Vollbild: Overlay über die ganze Seite. Im Browser zusätzlich echtes Vollbild und Querformat (wenn erlaubt),
// in der Android-App nur das Overlay (die App zeigt schon randlos).
function camFull(on) {
  const wrap = $('#cam-wrap');
  if (wrap.classList.contains('full') === on) return;
  wrap.classList.toggle('full', on);
  // Bewegungstasten: im Vollbild als Einblendung über dem Bild, sonst unter dem Bild
  if (on) wrap.append($('#jog-pad')); else wrap.after($('#jog-pad'));
  requestAnimationFrame(() => zoomApply($('#dev-cam')));
  $('#cam-full').textContent = on ? '✕' : '⛶';
  $('#cam-full').title = on ? 'Vollbild beenden' : 'Vollbild';
  if (window.OrcaApp) return;
  if (on) {
    wrap.requestFullscreen?.().then(() => screen.orientation?.lock?.('landscape')).catch(() => {});
  } else if (document.fullscreenElement) {
    screen.orientation?.unlock?.();
    document.exitFullscreen().catch(() => {});
  }
}
document.addEventListener('fullscreenchange', () => { if (!document.fullscreenElement) camFull(false); });
document.addEventListener('keydown', e => { if (e.key === 'Escape') camFull(false); });

// ---------------------------------------------------------------- Zoom (zwei Finger, Mausrad)
const zoom = { s: 1, x: 0, y: 0 };
const ZMAX = 6;
function zoomApply(img) {
  // nicht aus dem Bild herausschieben: Versatz auf den Rand begrenzen
  const w = img.clientWidth, h = img.clientHeight;
  const mx = (w * (zoom.s - 1)) / 2, my = (h * (zoom.s - 1)) / 2;
  zoom.x = Math.max(-mx, Math.min(mx, zoom.x));
  zoom.y = Math.max(-my, Math.min(my, zoom.y));
  img.style.transform = zoom.s > 1 ? `translate(${zoom.x}px, ${zoom.y}px) scale(${zoom.s})` : '';
  $('#cam-zoom').textContent = zoom.s > 1 ? `🔍 ${zoom.s.toFixed(1)}× · ↺` : '';
  $('#cam-zoom').classList.toggle('hidden', zoom.s <= 1);
}
function zoomReset() { zoom.s = 1; zoom.x = 0; zoom.y = 0; zoomApply($('#dev-cam')); }
// Zoom um einen Punkt (px relativ zur Bildmitte), der Punkt bleibt unter dem Finger
function zoomAt(img, ns, cx, cy) {
  ns = Math.max(1, Math.min(ZMAX, ns));
  const k = ns / zoom.s;
  zoom.x = cx - (cx - zoom.x) * k;
  zoom.y = cy - (cy - zoom.y) * k;
  zoom.s = ns;
  if (ns === 1) { zoom.x = 0; zoom.y = 0; }
  zoomApply(img);
}
function initZoom(img) {
  const pts = new Map();
  let start = null;
  const center = () => {
    const r = $('#cam-wrap').getBoundingClientRect(), p = [...pts.values()];
    const x = p.reduce((a, q) => a + q.x, 0) / p.length, y = p.reduce((a, q) => a + q.y, 0) / p.length;
    return { x: x - (r.left + r.width / 2), y: y - (r.top + r.height / 2), ax: x, ay: y };
  };
  const dist = () => { const [a, b] = [...pts.values()]; return Math.hypot(a.x - b.x, a.y - b.y); };
  img.addEventListener('pointerdown', e => {
    if (!camOn) return;
    pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
    img.setPointerCapture?.(e.pointerId);
    start = { s: zoom.s, x: zoom.x, y: zoom.y, d: pts.size === 2 ? dist() : 0, c: center() };
  });
  img.addEventListener('pointermove', e => {
    if (!pts.has(e.pointerId) || !start) return;
    pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const c = center();
    if (pts.size === 2 && start.d) {
      // zuerst auf Ausgangslage, dann um den Startmittelpunkt zoomen und mit den Fingern mitschieben
      zoom.s = start.s; zoom.x = start.x; zoom.y = start.y;
      zoomAt(img, start.s * dist() / start.d, start.c.x, start.c.y);
      zoom.x += c.ax - start.c.ax; zoom.y += c.ay - start.c.ay;
      zoomApply(img);
    } else if (pts.size === 1 && zoom.s > 1) {
      zoom.x = start.x + (c.ax - start.c.ax); zoom.y = start.y + (c.ay - start.c.ay);
      zoomApply(img);
    }
  });
  const up = e => {
    pts.delete(e.pointerId);
    start = pts.size ? { s: zoom.s, x: zoom.x, y: zoom.y, d: pts.size === 2 ? dist() : 0, c: center() } : null;
  };
  img.addEventListener('pointerup', up);
  img.addEventListener('pointercancel', up);
  img.addEventListener('wheel', e => {
    if (!camOn) return;
    e.preventDefault();
    const r = $('#cam-wrap').getBoundingClientRect();
    zoomAt(img, zoom.s * (e.deltaY < 0 ? 1.2 : 1 / 1.2), e.clientX - (r.left + r.width / 2), e.clientY - (r.top + r.height / 2));
  }, { passive: false });
  $('#cam-zoom').addEventListener('click', e => { e.stopPropagation(); zoomReset(); });
  window.addEventListener('resize', () => zoomApply(img));
}

// Ein <img> meldet nur „Fehler“ ohne Grund. Bei „getrennt“ ohne Servermeldung die Kameraanfrage einmal selbst stellen
// (nur Kopfzeilen lesen, dann abbrechen) und den echten Grund anzeigen, z. B. HTTP 401/404 vom HA-Zugang oder falscher Inhaltstyp.
async function camProbe() {
  const ac = new AbortController();
  try {
    const r = await fetch(`api/printer/camera?t=${Date.now()}`, { signal: ac.signal, cache: 'no-store' });
    const ct = r.headers.get('content-type') || '';
    let detail = '';
    if (!r.ok) { try { detail = (await r.json()).detail || ''; } catch (_) { /* kein JSON */ } }
    ac.abort();
    if (!r.ok) return `HTTP ${r.status}${detail ? ' – ' + detail : ''}`;
    if (!/image|multipart/i.test(ct)) return `unerwarteter Inhalt (${ct || 'ohne Typ'}) – Zugang/Proxy prüfen`;
    return 'Bildstrom kam an, der Browser kann ihn nicht anzeigen (Typ ' + ct + ')';
  } catch (e) { ac.abort(); return `Netzwerkfehler (${e.message || e})`; }
}

let camRetry = 0, camPaused = false;
let lastWake = 0;
async function wakeUp() {
  // Mehrere Auslöser (sichtbar, Fokus, App-Resume) feuern oft zugleich → nur einmal pro 1,5 s
  if (Date.now() - lastWake < 1500) return;
  lastWake = Date.now();
  // Kamera sofort frisch verbinden, nicht erst auf den Drucker warten (die Anfrage kann bis zu 10 s hängen)
  if (camPaused || camOn) { camPaused = false; camRetry = 0; camSet(true); }
  try { await api('printer/reconnect', { method: 'POST', json: {}, signal: AbortSignal.timeout(10000) }); } catch (_) { /* egal */ }
  poll();
}

function initReconnect() {
  const img = $('#dev-cam');
  $('#dm-raw-q').addEventListener('input', renderRaw);
  $('#cam-thumb').addEventListener('click', e => { e.stopPropagation(); $('#cam-thumb').classList.toggle('big'); });
  $('#cam-info').addEventListener('click', e => { e.stopPropagation(); $('#cam-info').classList.toggle('compact'); });
  // Doppeltipp: erst Zoom zurücksetzen, sonst Vollbild an/aus
  img.addEventListener('dblclick', () => {
    if (!camOn) return;
    if (zoom.s > 1) zoomReset(); else camFull(!$('#cam-wrap').classList.contains('full'));
  });
  initZoom(img);
  img.addEventListener('error', () => {
    if (!camOn || camSnap || !img.getAttribute('src')) return;
    // nur noch im Rückfall (Dauerstrom)
    if (camRetry++ < 2) setTimeout(() => camOn && !camSnap && camStream(), 2000 * camRetry); // kurz warten, neu versuchen
    else {
      camLost();
      // Grund vom Server holen (z. B. „alle Kamera-Plätze belegt“), ein Bild kann keinen Text zeigen
      api('printer/camera/error').then(r => r.error, () => '')
        .then(why => why || camProbe()) // kein Serverfehler → Anfrage selbst prüfen (HTTP-Status, Inhaltstyp)
        .then(why => toast(`Kamera getrennt${why ? ': ' + why : ''} – zum Neustart „📷 Kamera an“ tippen`, true));
    }
  });
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') {
      if (camOn) { camPaused = true; camSet(false); }
      lastWake = 0;  // „hidden“ kann verspätet erst beim Zurückkommen eintreffen: das folgende „visible“ muss zählen
    } else wakeUp();
  });
  window.addEventListener('online', wakeUp);
  // Android-App: Die WebView meldet beim Wechsel in den Hintergrund oft weder „hidden“ noch einen Timer-Ausfall <15 s.
  // Der MJPEG-Strom ist dann tot, das Bild bleibt schwarz (v. a. im Vollbild). Die App sendet beim Zurückkommen „orca-resume“.
  window.addEventListener('orca-resume', () => { if (camOn || camPaused) lastWake = 0; wakeUp(); });
  // Rückfall, falls das Handy beim Display-Aus kein „Seite verdeckt“ meldet (manche Android-WebViews):
  // Im Standby laufen keine Timer. Fehlen plötzlich > 15 s, war das Gerät weg → neu verbinden.
  let lastTick = Date.now();
  setInterval(() => {
    const now = Date.now();
    if (now - lastTick > 15000 && document.visibilityState === 'visible') wakeUp();
    lastTick = now;
  }, 3000);
  window.addEventListener('pageshow', e => { if (e.persisted) wakeUp(); });
}

// Befehl ist unterwegs: sofort „Startet …“/„Wird gestoppt …“ zeigen, bis der Drucker es selbst meldet (höchstens kurz)
let pend = null;
function setPend(text, done, ms) { pend = { text, done, until: Date.now() + ms }; poll(); }
// Rückfrage zur ersten Schicht ist zu sehen: Bild dazu einmal selbst einschalten (danach gilt, was der Nutzer tippt)
let camFor = null;
on('first-layer', at => {
  if (camFor === at) return;
  camFor = at;
  if (!camOn && !camPaused && $('#cam-btn').offsetParent) camSet(true);
});
// Nach dem Druck: Zeitraffer des letzten Auftrags anbieten, sobald der Drucker ihn fertig hat (dauert einige Minuten)
let tlAt = 0, tlTry = 0;
on('queue-state', async q => {
  const a = $('#dev-tl');
  if (!q.awaiting_clear) { a.classList.add('hidden'); tlTry = 0; return; }
  if (!a.classList.contains('hidden') || tlTry >= 20 || Date.now() - tlAt < 15000 || !(lastS?.caps || {}).discover) return;   // discover: nur Elegoo, nur der liefert Zeitraffer
  if (!$('#view-device').classList.contains('active')) return;
  tlAt = Date.now(); tlTry++;
  try {
    const last = (await api('printer/history'))[0];
    if (!last || last.timelapse === '') tlTry = 20;   // ohne Zeitraffer gedruckt: nicht weiter fragen
    if (!last?.has_video) return;
    a.href = `api/printer/history/${encodeURIComponent(last.id)}/video`;
    a.classList.remove('hidden');
  } catch (_) { /* Drucker gerade nicht da */ }
});
on('print-started', () => setPend('Startet …', s => ![0, 8, 9].includes(s.state_code), 30000));

let pollBusy = false, mgrSeen = false;
async function poll() {
  if (pollBusy) return;  // bei langsamer Verbindung keine Anfragen stapeln
  pollBusy = true;
  let s;
  try { s = await api('printer/status', { timeout: 8000 }); } catch (_) { return; } finally { pollBusy = false; }
  if (pend && (Date.now() > pend.until || !s.connected || pend.done(s))) pend = null;
  if (pend) s.state = pend.text;
  $('[data-act=dev-stop]').disabled = $('[data-act=dev-pause]').disabled = !!pend?.stop;
  const pill = $('#printer-pill'), conn = $('#dev-conn');
  const p = activePrinter();
  const txt = s.type === 'none' ? 'nur slicen' : !s.ip ? 'Kein Drucker' : s.connected ? s.state : 'getrennt';
  const multi = (S.state.printer_list || []).length > 1;
  pill.textContent = `${p ? p.name : 'Drucker'}: ${txt}${s.progress != null && s.state_code === 13 ? ` ${s.progress} %` : ''}${multi ? ' ▾' : ''}`;
  const caps = s.caps || {};
  document.querySelectorAll('#view-device [data-cap]').forEach(el => el.classList.toggle('hidden', caps[el.dataset.cap] === false));
  document.querySelectorAll('#modal-devmore [data-cap]').forEach(el => el.classList.toggle('hidden', !caps[el.dataset.cap]));
  lastS = s;
  emit('printer-status', s);
  jogState(s);
  if (!$('#modal-devmore').classList.contains('hidden')) renderMore(s);
  $('#cam-btn').classList.toggle('hidden', caps.camera === false);
  S.printerFilaments = !!(caps.filaments && s.connected);  // Vorab-Check vergleicht dann das eingelegte Filament
  document.querySelector('[data-act=slot-printer]')?.classList.toggle('hidden', !(caps.filaments && s.connected));
  pill.classList.toggle('on', !!s.connected);
  if (!s.connected && !mgrSeen) $('#dev-mgr').open = true;   // ohne Verbindung sind das die Knöpfe, die man braucht
  mgrSeen = true;
  conn.textContent = s.connected ? 'verbunden' : (s.ip ? 'getrennt' : 'keine IP');
  conn.classList.toggle('on', !!s.connected);
  conn.title = s.error || '';
  const sign = $('#dev-sign');
  if (sign) {
    if (s.sign) {
      sign.textContent = (s.sign_ok ? '🔐 Signatur: ' : '⚠️ Signatur: ') + s.sign;
      sign.classList.remove('hidden');
      sign.classList.toggle('err', s.sign_ok === false);
      sign.classList.toggle('ok', s.sign_ok === true);
    } else {
      sign.textContent = '';
      sign.classList.add('hidden');
    }
  }
  if (p) $('#dev-name').textContent = p.name + (s.connected && s.firmware ? ` (${s.firmware})` : '');
  $('#dev-state').textContent = s.connected ? s.state + (s.hint ? ` – ${s.hint}` : '') : (s.error ? `Fehler: ${s.error}` : '–');
  $('#dev-state').classList.toggle('err', !!(s.connected && s.hint));
  // Nach Stopp/Ende behält z. B. der CC Schicht und Datei des alten Auftrags → nur zeigen, solange er läuft
  // (bei Gestoppt/Fertig mit Vermerk, bei „Bereit“ gar nicht)
  const run = s.connected && RUNNING.includes(s.state_code), paused = s.connected && [5, 6].includes(s.state_code);
  const ended = s.connected && [8, 9].includes(s.state_code);
  const live = run || paused || s.state_code === 7;
  $('#dev-file').textContent = live || ended ? (s.filename || '') : '';
  $('#dev-progress').style.width = `${live || ended ? (s.progress || 0) : 0}%`;
  $('#dev-layers').textContent = s.layers && (live || ended) ? `Schicht ${s.layer} / ${s.layers}${ended ? (s.state_code === 8 ? ' (abgebrochen)' : '') : ''}` : '';
  // Knöpfe passend zum Zustand: Pause nur beim Drucken, Weiter nur wenn pausiert, Stopp solange etwas läuft
  // oder der Drucker selbst noch „Druckt“ meldet (dann kann man den Stopp erneut senden)
  $('[data-act=dev-pause]').classList.toggle('hidden', !run);
  $('[data-act=dev-resume]').classList.toggle('hidden', !paused);
  $('[data-act=dev-stop]').classList.toggle('hidden', !(live || (s.connected && s.machine_busy)));
  const left = s.total_ticks && s.ticks != null ? s.total_ticks - s.ticks : null;
  $('#dev-time').textContent = left != null && s.state_code === 13 && !pend ? `noch ${fmtTime(left)}` : '';
  const t = (a, b) => (a == null ? '–' : `${Math.round(a)}${b ? ' / ' + Math.round(b) : ''} °C`);
  // Mehrere Köpfe (z. B. Snapmaker U1): eine Zeile je Kopf
  if (s.nozzles) $('#t-noz').innerHTML = s.nozzles.map((n, i) => `<small class="muted">${i + 1}:</small> ${t(n.temp, n.target)}`).join('<br>');
  else $('#t-noz').textContent = t(s.nozzle, s.nozzle_target);
  $('#t-bed').textContent = t(s.bed, s.bed_target);
  $('#t-box').textContent = t(s.chamber);
  for (const [id, k] of [['#t-noz-w', 'nozzle'], ['#t-bed-w', 'bed']]) { const on = !!(s.caps || {}).heat && s.connected && !(k === 'nozzle' && s.nozzles); $(id).classList.toggle('tappable', on); $(id).dataset.on = on ? '1' : ''; }
  heatDlgLive(s);
  light = !!s.light;
  printInfo(s, left);
  jobThumb(s);
}

// Kleines Bild des gesliceten Objekts vom laufenden Auftrag (aus Orca – sonst das Vorschaubild vom Drucker).
// Beim Start (auch aus der Warteschlange) meldet der Drucker den Dateinamen oft erst später →
// Schlüssel ist „aktiv + Dateiname“, und ohne Bild wird alle 10 s neu nachgefragt.
let thumbKey = null, thumbJob = null, thumbTry = 0, thumbBusy = false;
async function jobThumb(s) {
  const img = $('#cam-thumb');
  const active = s.connected && [1, 2, 5, 6, 10, 11, 12, 13, 15, 16, 17, 18, 19, 20, 21, 22].includes(s.state_code);
  const key = active ? `${s.filename || ''}` : null;
  if (key !== thumbKey) { thumbKey = key; thumbTry = 0; }
  if (key === null) { thumbJob = null; img.classList.add('hidden'); img.removeAttribute('src'); return; }
  if (thumbBusy || Date.now() - thumbTry < 10000) return;
  if (thumbJob && !img.classList.contains('hidden') && thumbTry) return;  // Bild steht schon
  thumbBusy = true; thumbTry = Date.now();
  try {
    const r = await api('printer/job');
    if (thumbKey !== key) return;
    // Kein Orca-Auftrag (am Drucker-Display gestartet) → Bild, das der Drucker selbst liefert
    const id = r.job || (r.printer_thumb ? `p:${r.printer_thumb}` : null);
    if (!id) { thumbJob = null; img.classList.add('hidden'); return; }
    if (id === thumbJob && !img.classList.contains('hidden')) return;
    thumbJob = id;
    img.onload = () => thumbJob === id && img.classList.remove('hidden');
    img.onerror = () => { img.classList.add('hidden'); thumbJob = null; };
    img.src = r.job ? `api/jobs/${r.job}/thumb` : `api/printer/thumb?t=${encodeURIComponent(r.printer_thumb)}`;
  } catch (_) { /* kein Bild – nächster Versuch in 10 s */ } finally { thumbBusy = false; }
}

// Alle Infos zum laufenden Druck: Zeile in der Geräteanzeige + Einblendung im Kamera-Vollbild
const esc = v => String(v ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
// Pause des laufenden Auftrags mit Grund (nur Elegoo). Bleibt nach dem Weiterdrucken stehen, sonst verpasst man sie.
function pauseText(s) {
  const p = s.pause;
  if (!p) return '';
  const extra = [p.after ? `davor: ${p.after}` : '', p.errno ? `Fehler-Nr. ${p.errno}` : ''].filter(Boolean).join(', ');
  const why = (p.reason || `Drucker nennt keinen Grund${extra ? ` (${extra})` : ''}`) + (p.auto_resumed ? ' – „Weiter“ automatisch gesendet' : '');
  if ([5, 6].includes(s.state_code)) return `⏸ Grund: ${why}${p.count > 1 ? ` (${p.count}. Pause)` : ''}`;
  const at = new Date(p.at * 1000).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
  return `⏸ ${p.count}× pausiert, zuletzt ${at} Uhr${p.layer != null ? ` bei Schicht ${p.layer}` : ''}: ${why}`;
}

function printInfo(s, left) {
  const active = s.connected && s.filename && [5, 6, ...RUNNING].includes(s.state_code);
  const pause = active ? pauseText(s) : '';
  const end = active && left != null && left > 0 ? new Date(Date.now() + left * 1000).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' }) : null;
  const f = s.fans || {};
  const fans = [['Bauteil', f.ModelFan], ['Zusatz', f.AuxiliaryFan], ['Gehäuse', f.BoxFan]].filter(x => x[1] != null).map(([n, v]) => `${n}\u00a0${Math.round(v)}\u00a0%`).join(' · ');
  // Tempo und Lüfter stehen im Kamerabild (Vollbild) und unter „Drucker-Details“; hier nur, wenn das Tempo verstellt ist
  const extra = [end && `Fertig gegen ${end} Uhr`, active && s.speed_pct != null && Math.round(s.speed_pct) !== 100 && `Tempo ${s.speed_pct} %`, pause].filter(Boolean);
  $('#dev-extra').textContent = extra.join(' · ');
  const t = (a, b) => (a == null ? '–' : `${Math.round(a)}${b ? '/' + Math.round(b) : ''} °C`);
  const box = $('#cam-info');
  if (!s.connected) { box.innerHTML = '<b>Drucker getrennt</b>'; return; }
  box.innerHTML = `<b>${esc(s.state)}${active && s.progress != null ? ` · ${esc(s.progress)} %` : ''}</b>`
    + (active ? ` <span>${esc(String(s.filename).split('/').pop())}</span>` : '')
    + (active ? `<div class="ci-bar"><i style="width:${+s.progress || 0}%"></i></div>` : '')
    + '<div class="ci-more">'
    + (active && s.layers ? `Schicht ${esc(s.layer)} / ${esc(s.layers)}` : '')
    + (active && left != null ? ` · noch ${fmtTime(left)}${end ? ` · fertig ca. ${end} Uhr` : ''}` : '')
    + `<br>${s.nozzles ? 'Düsen ' + s.nozzles.map((n, i) => `${i + 1}:\u00a0${t(n.temp, n.target)}`).join(' · ') : `Düse ${t(s.nozzle, s.nozzle_target)}`} · Bett ${t(s.bed, s.bed_target)}${s.chamber != null ? ` · Raum ${t(s.chamber)}` : ''}`
    + (active && (s.speed_pct != null || fans) ? `<br>${s.speed_pct != null ? `Tempo ${esc(s.speed_pct)} %` : ''}${fans ? ` · Lüfter ${fans}` : ''}` : '')
    + (pause ? `<br>${esc(pause)}` : '')
    + '</div>';
}

export async function deviceAction(act) {
  try {
    if (false) {
    } else if (act === 'dev-pause') {
      // Schutz vor versehentlichem Tippen (z. B. beim Licht-Knopf daneben)
      if (await dialog('Druck pausieren?', { okText: '⏸ Ja, pausieren', cancelText: 'Nein, weiterdrucken' })) await api('printer/action/pause', { method: 'POST', json: {} });
    }
    else if (act === 'dev-resume') await api('printer/action/resume', { method: 'POST', json: {} });
    else if (act === 'dev-stop') {
      if (await dialog('Druck wirklich stoppen? Das lässt sich nicht rückgängig machen.', { okText: '■ Ja, Druck stoppen', cancelText: 'Nein, weiterdrucken', danger: true })) {
        $('#dev-state').textContent = 'Wird gestoppt …';
        for (const id of ['#first-layer', '#dev-badge']) $(id).classList.add('hidden');
        setPend('Wird gestoppt …', s => [0, 7, 8, 9].includes(s.state_code), 15000);
        pend.stop = true;
        try { await api('printer/action/stop', { method: 'POST', json: {} }); } catch (e) { pend = null; throw e; }
        if ($('#send-status').textContent.startsWith('Druck gestartet')) $('#send-status').textContent = '';
        api('queue/first-layer-seen', { method: 'POST', json: {} }).catch(() => {});
      }
    } else if (act === 'dev-light') await api('printer/action/light', { method: 'POST', json: { on: !light } });
    else if (act === 'dev-apply') {
      const body = {};
      const n = id => { const v = $(id).value; return v === '' ? null : Number(v); };
      body.PrintSpeedPct = Number($('#dev-speed').value);
      if (n('#dev-tnoz') != null) body.TargetTempNozzle = n('#dev-tnoz');
      if (n('#dev-tbed') != null) body.TargetTempHotbed = n('#dev-tbed');
      const fans = {};
      if (n('#dev-fan-model') != null) fans.ModelFan = n('#dev-fan-model');
      if (n('#dev-fan-aux') != null) fans.AuxiliaryFan = n('#dev-fan-aux');
      if (n('#dev-fan-box') != null) fans.BoxFan = n('#dev-fan-box');
      if (Object.keys(fans).length) body.TargetFanSpeed = fans;
      await api('printer/action/control', { method: 'POST', json: body });
      toast('Gesendet');
    } else if (act === 'cam') {
      camRetry = 0;
      camPaused = false;
      camSet(!camOn);
      try { sessionStorage.setItem('om-cam', camOn ? '1' : ''); } catch (_) { /* ohne Speicher */ }
    } else if (act === 'cam-full') {
      camFull(!$('#cam-wrap').classList.contains('full'));
    } else if (act === 'jog') {
      const pad = $('#jog-pad');
      pad.classList.toggle('hidden');
      $('#jog-info').classList.remove('err');
      if (!pad.classList.contains('hidden') && lastS) jogState(lastS);
      return;
    } else if (act === 'jog-home') {
      await jogHome();
      return;
    } else if (act === 'jog-homez') {
      await jogHomeZ();
      return;
    } else if (act === 'heat-set') {
      await heatSet();
    } else if (act.startsWith('heat-dlg:')) {
      heatDlgOpen(act.split(':')[1]);
      return;
    } else if (act === 'heat-dlg-set' || act === 'heat-dlg-off') {
      await heatDlgApply(act === 'heat-dlg-off');
      return;
    } else if (act.startsWith('heat-adj:')) {
      const [, k, d] = act.split(':');
      await heatAdj(k, Number(d));
    } else if (act === 'heat-off') {
      await api('printer/preheat/off', { method: 'POST', json: {} });
      toast('Heizung aus');
    } else if (act === 'dry-go') {
      await dryGo();
    } else if (act === 'heat-soak') {
      await heatSoak(Number($('#heat-min').value));
    } else if (act === 'dev-files') await loadFiles();
    else if (act === 'dev-more') openMore();
    else if (act === 'dm-close') $('#modal-devmore').classList.add('hidden');
    else if (act === 'dev-tl-on' || act === 'dev-tl-off') {
      await api('printer/action/timelapse', { method: 'POST', json: { on: act === 'dev-tl-on' } });
      toast(act === 'dev-tl-on' ? 'Zeitraffer an' : 'Zeitraffer aus');
    } else if (act === 'dev-skip-preheat') {
      if (await dialog('Vorheizen überspringen? Der Druck startet dann ohne auf die volle Temperatur zu warten.', { okText: '⏭ Ja, überspringen', cancelText: 'Nein' }))
        await api('printer/action/skip_preheat', { method: 'POST', json: {} });
    } else if (act === 'dev-feed-stop') {
      if (await dialog('Filamentvorschub stoppen? (z. B. beim Filament-Laden oder -Wechseln)', { okText: '⏹ Ja, stoppen', cancelText: 'Nein', danger: true }))
        await api('printer/action/feed_stop', { method: 'POST', json: {} });
    } else if (act === 'dev-rename') {
      const n = await dialog('Neuer Name des Druckers (so heißt er auch am Display):', { input: (lastS && lastS.name) || '', okText: 'Umbenennen' });
      if (n) { await api('printer/action/rename', { method: 'POST', json: { name: n } }); toast('Umbenannt'); }
    }
    setTimeout(poll, 400);
  } catch (e) { toast(e.message, true); }
}

export async function loadFiles() {
  const box = $('#dev-files');
  const p = activePrinter();
  if (!p || p.type === 'none') { box.innerHTML = '<div class="muted">Kein Drucker verbunden – Dateien gibt es nur bei einem eingerichteten Drucker.</div>'; return; }
  box.innerHTML = '<div class="muted">Lade …</div>';
  try {
    const files = await api('printer/files');
    box.innerHTML = files.length ? '' : '<div class="muted">Keine Dateien</div>';
    for (const f of files.filter(f => f.type !== 0)) {
      const name = String(f.name).split('/').pop();
      const el = document.createElement('div');
      el.className = 'item';
      el.innerHTML = `<span class="grow">${esc(name)}</span><button>▶</button><button class="ghost danger">🗑</button>`;
      const [bp, bd] = el.querySelectorAll('button');
      bp.onclick = async () => {
        if (!(await confirmPlateEmpty(`„${name}“ drucken – ist die Platte leer?`))) return;
        try { await api('printer/files/print', { method: 'POST', json: { name, plate_checked: true } }); toast('Druck gestartet'); } catch (e) { toast(e.message, true); }
      };
      bd.onclick = async () => {
        if (!(await dialog(`„${name}“ vom Drucker löschen?`, { okText: 'Löschen' }))) return;
        try { await api('printer/files/delete', { method: 'POST', json: { names: [f.name] } }); loadFiles(); } catch (e) { toast(e.message, true); }
      };
      box.append(el);
    }
  } catch (e) { box.innerHTML = `<div class="note err">${esc(e.message)}</div>`; }
}

// ---------------------------------------------------------------- Drucker-Details (Fenster)
const esc2 = v => String(v ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const kv = rows => rows.filter(r => r[1] != null && r[1] !== '' && r[1] !== '–').map(([k, v]) => `<span>${esc2(k)}</span><b>${esc2(v)}</b>`).join('');

function openMore() {
  $('#modal-devmore').classList.remove('hidden');
  if (lastS) renderMore(lastS);
  loadDetails();
  loadHistory();
}

function renderMore(s) {
  const t = (a, b) => (a == null ? null : `${Math.round(a)}${b ? ' / ' + Math.round(b) : ''} °C`);
  const f = s.fans || {};
  const left = s.total_ticks && s.ticks != null ? s.total_ticks - s.ticks : null;
  const end = left > 0 && s.state_code === 13 ? new Date(Date.now() + left * 1000).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' }) + ' Uhr' : null;
  $('#dm-status').innerHTML = kv([
    ['Verbindung', s.connected ? 'verbunden' : (s.error || 'getrennt')],
    ['Zustand', s.state], ['Gerät', s.machine_state], ['Datei', s.filename],
    ['Fortschritt', s.progress != null ? `${s.progress} %` : null], ['Schicht', s.layers ? `${s.layer} / ${s.layers}` : null],
    ['Restzeit', left != null ? fmtTime(left) : null], ['Fertig ca.', end],
    ['Düse', t(s.nozzle, s.nozzle_target)], ['Bett', t(s.bed, s.bed_target)], ['Bauraum', t(s.chamber, s.chamber_target)],
    ['Bauteillüfter', f.ModelFan != null ? `${f.ModelFan} %` : null], ['Hilfslüfter', f.AuxiliaryFan != null ? `${f.AuxiliaryFan} %` : null],
    ['Bauraumlüfter', f.BoxFan != null ? `${f.BoxFan} %` : null], ['Tempo', s.speed_pct != null ? `${s.speed_pct} %` : null],
    ['Licht', s.light == null ? null : (s.light ? 'an' : 'aus')], ['Z-Offset', s.z_offset != null ? `${s.z_offset} mm` : null],
    ['Kopfposition', s.coord], ['Fehlercode', s.error_code ? s.error_code : null],
  ]);
}

// Abschnitte und Rohdaten kommen je Druckertyp vom Server – neue Werte erscheinen ohne Änderung hier
let dmRaw = [];
async function loadDetails() {
  const box = $('#dm-extra');
  box.innerHTML = '<div class="muted">Lade Drucker-Infos …</div>';
  try {
    const d = await api('printer/details');
    const open = new Set([...box.querySelectorAll('details[open] summary')].map(x => x.textContent));
    box.innerHTML = (d.sections || []).map(sec => `<details${open.has(sec.title) ? ' open' : ''}><summary>${esc2(sec.title)}</summary><div class="kv">${kv(sec.rows)}</div></details>`).join('');
    dmRaw = [];
    const walk = (v, path) => {
      if (v && typeof v === 'object' && !(Array.isArray(v) && v.every(x => x == null || typeof x !== 'object'))) {
        Object.entries(v).slice(0, 300).forEach(([k, x]) => walk(x, path ? `${path}.${k}` : k));
      } else dmRaw.push([path, Array.isArray(v) ? v.join(', ') : (v === null ? '–' : String(v))]);
    };
    walk(d.raw || {}, '');
    renderRaw();
  } catch (e) { box.innerHTML = `<div class="note err">${esc2(e.message)}</div>`; }
}

function renderRaw() {
  const q = ($('#dm-raw-q').value || '').toLowerCase();
  const rows = dmRaw.filter(([k, v]) => !q || k.toLowerCase().includes(q) || v.toLowerCase().includes(q));
  $('#dm-raw').innerHTML = rows.slice(0, 500).map(([k, v]) => `<span>${esc2(k)}</span><b>${esc2(v)}</b>`).join('')
    + (rows.length > 500 ? `<span class="muted">… ${rows.length - 500} weitere, bitte suchen</span><b></b>` : '')
    + (!rows.length ? '<span class="muted">Nichts gefunden</span><b></b>' : '');
}

async function loadHistory() {
  const box = $('#dm-hist');
  if ($('#dm-hist-box').classList.contains('hidden')) return;
  box.innerHTML = '<div class="muted">Lade …</div>';
  try {
    const h = await api('printer/history');
    if (!h.length) { box.innerHTML = '<div class="muted">Kein Verlauf am Drucker</div>'; return; }
    const fmt = ts => ts ? new Date(ts * 1000).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '';
    box.innerHTML = h.map(i => {
      const dur = i.begin && i.end && i.end > i.begin ? fmtTime(i.end - i.begin) : '';
      const bad = i.status_code === 2 || i.status_code === 3;
      return `<div class="item">${i.has_thumb ? `<img loading="lazy" src="api/printer/history/${encodeURIComponent(i.id)}/thumb" alt="">` : ''}
        <div class="grow"><b>${esc2(i.name)}</b><br><span class="muted">${fmt(i.begin)}${dur ? ' · ' + dur : ''}${i.layers ? ' · ' + esc(i.layers) + ' Schichten' : ''}${i.extra ? ' · ' + esc2(i.extra) : ''}</span><br>
        <span class="${bad ? 'err' : ''}">${esc2(i.status)}${i.reason ? ': ' + esc2(i.reason) : ''}</span>
        ${i.timelapse && !i.has_video ? `<span class="muted"> · Zeitraffer ${esc2(i.timelapse)}</span>` : ''}</div>
        ${i.has_video ? `<a class="button" href="api/printer/history/${encodeURIComponent(i.id)}/video" download title="Zeitraffer-Video laden">🎬</a>` : ''}</div>`;
    }).join('');
  } catch (e) { box.innerHTML = `<div class="note err">${esc2(e.message)}</div>`; }
}
