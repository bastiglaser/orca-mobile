// Gerät: Status, Kamera, Steuerung und Dateien des aktiven Druckers
import { $, api, S, toast, dialog, fmtTime } from './core.js';
import { confirmPlateEmpty } from './jobs.js';
import { activePrinter } from './printersetup.js';

const TYPE_NAME = { sdcp: 'Elegoo SDCP', moonraker: 'Klipper/Moonraker', octoprint: 'OctoPrint', prusalink: 'PrusaLink', none: 'nur slicen' };

let timer = null, camOn = false, light = false;

export function initDevice() {
  const p = activePrinter();
  $('#dev-conninfo').textContent = p ? `${p.machine || p.vendor || ''} · ${TYPE_NAME[p.type] || p.type}${p.host ? ' · ' + p.host : ''}${p.source === 'ha' ? ' · aus HA-Konfiguration' : ''}`
    : 'Noch kein Drucker eingerichtet – tippe auf „＋ Drucker“.';
  if (p) $('#dev-name').textContent = p.name;
  poll();
  timer = setInterval(poll, 2000);
  initReconnect();
}

// ---------------------------------------------------------------- Kamera + Wiederverbinden
// Nach Netzwechsel (Firmen-WLAN → VPN), Handy-Standby oder Tab im Hintergrund hingen Kamera und Licht,
// bis Orca neu gestartet wurde. Jetzt: Kamera im Hintergrund aus (gibt den Platz am Drucker frei),
// beim Zurückkommen / wieder online neu verbinden und die Kamera frisch starten.
function camSet(on) {
  camOn = on;
  const img = $('#dev-cam');
  img.src = on ? `api/printer/camera?t=${Date.now()}` : '';
  $('#cam-btn').textContent = on ? '✕' : '📷 Kamera an';
  $('#cam-btn').style.cssText = on ? 'position:absolute;top:6px;right:6px;min-height:32px' : '';
  $('#cam-full').classList.toggle('hidden', !on);
  if (!on && !camPaused) camFull(false);
}

// Vollbild: Overlay über die ganze Seite. Im Browser zusätzlich echtes Vollbild und Querformat (wenn erlaubt),
// in der Android-App nur das Overlay (die App zeigt schon randlos).
function camFull(on) {
  const wrap = $('#cam-wrap');
  if (wrap.classList.contains('full') === on) return;
  wrap.classList.toggle('full', on);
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

let camRetry = 0, camPaused = false;
async function wakeUp() {
  try { await api('printer/reconnect', { method: 'POST', json: {}, signal: AbortSignal.timeout(10000) }); } catch (_) { /* egal */ }
  poll();
  if (camPaused || camOn) { camPaused = false; camRetry = 0; camSet(true); } // Kamera frisch verbinden
}

function initReconnect() {
  const img = $('#dev-cam');
  $('#cam-thumb').addEventListener('click', e => { e.stopPropagation(); $('#cam-thumb').classList.toggle('big'); });
  $('#cam-info').addEventListener('click', e => { e.stopPropagation(); $('#cam-info').classList.toggle('compact'); });
  img.addEventListener('dblclick', () => camOn && camFull(!$('#cam-wrap').classList.contains('full')));
  img.addEventListener('error', () => {
    if (!camOn || !img.getAttribute('src')) return;
    if (camRetry++ < 2) setTimeout(() => camOn && camSet(true), 2000 * camRetry); // kurz warten, neu versuchen
    else { camSet(false); toast('Kamera getrennt – zum Neustart „📷 Kamera an“ tippen', true); }
  });
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') {
      if (camOn) { camPaused = true; camSet(false); }
    } else wakeUp();
  });
  window.addEventListener('online', wakeUp);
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

async function poll() {
  let s;
  try { s = await api('printer/status', { signal: AbortSignal.timeout(8000) }); } catch (_) { return; }
  const pill = $('#printer-pill'), conn = $('#dev-conn');
  const p = activePrinter();
  const txt = s.type === 'none' ? 'nur slicen' : !s.ip ? 'Kein Drucker' : s.connected ? s.state : 'getrennt';
  const multi = (S.state.printer_list || []).length > 1;
  pill.textContent = `${p ? p.name : 'Drucker'}: ${txt}${s.progress != null && s.state_code === 13 ? ` ${s.progress} %` : ''}${multi ? ' ▾' : ''}`;
  const caps = s.caps || {};
  document.querySelectorAll('#view-device [data-cap]').forEach(el => el.classList.toggle('hidden', caps[el.dataset.cap] === false));
  $('#cam-btn').classList.toggle('hidden', caps.camera === false);
  document.querySelector('[data-act=slot-printer]')?.classList.toggle('hidden', !(caps.filaments && s.connected));
  pill.classList.toggle('on', !!s.connected);
  conn.textContent = s.connected ? 'verbunden' : (s.ip ? 'getrennt' : 'keine IP');
  conn.classList.toggle('on', !!s.connected);
  conn.title = s.error || '';
  if (p) $('#dev-name').textContent = p.name + (s.connected && s.firmware ? ` (${s.firmware})` : '');
  $('#dev-state').textContent = s.connected ? s.state : (s.error ? `Fehler: ${s.error}` : '–');
  $('#dev-file').textContent = s.filename || '';
  $('#dev-progress').style.width = `${s.progress || 0}%`;
  $('#dev-layers').textContent = s.layers ? `Schicht ${s.layer} / ${s.layers}` : '';
  const left = s.total_ticks && s.ticks != null ? s.total_ticks - s.ticks : null;
  $('#dev-time').textContent = left != null && s.state_code === 13 ? `noch ${fmtTime(left)}` : '';
  const t = (a, b) => (a == null ? '–' : `${Math.round(a)}${b ? ' / ' + Math.round(b) : ''} °C`);
  // Mehrere Köpfe (z. B. Snapmaker U1): eine Zeile je Kopf
  if (s.nozzles) $('#t-noz').innerHTML = s.nozzles.map((n, i) => `<small class="muted">${i + 1}:</small> ${t(n.temp, n.target)}`).join('<br>');
  else $('#t-noz').textContent = t(s.nozzle, s.nozzle_target);
  $('#t-bed').textContent = t(s.bed, s.bed_target);
  $('#t-box').textContent = t(s.chamber);
  light = !!s.light;
  printInfo(s, left);
  jobThumb(s);
}

// Kleines Bild des gesliceten Objekts vom laufenden Auftrag (nur wenn er aus Orca kam)
let thumbFile = null;
async function jobThumb(s) {
  const img = $('#cam-thumb');
  const active = s.connected && s.filename && [1, 2, 5, 6, 10, 13, 16, 18, 19, 20, 21].includes(s.state_code);
  const file = active ? s.filename : null;
  if (file === thumbFile) return;
  thumbFile = file;
  img.classList.add('hidden');
  if (!file) { img.removeAttribute('src'); return; }
  try {
    const r = await api('printer/job');
    if (!r.job || thumbFile !== file) return;
    img.onload = () => thumbFile === file && img.classList.remove('hidden');
    img.onerror = () => img.classList.add('hidden');
    img.src = `api/jobs/${r.job}/thumb`;
  } catch (_) { /* kein Bild */ }
}

// Alle Infos zum laufenden Druck: Zeile in der Geräteanzeige + Einblendung im Kamera-Vollbild
const esc = v => String(v ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
function printInfo(s, left) {
  const active = s.connected && s.filename && [1, 2, 5, 6, 10, 13, 16, 18, 19, 20, 21].includes(s.state_code);
  const end = active && left != null && left > 0 ? new Date(Date.now() + left * 1000).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' }) : null;
  const f = s.fans || {};
  const fans = [['Teil', f.ModelFan], ['Hilfs', f.AuxiliaryFan], ['Raum', f.BoxFan]].filter(x => x[1] != null).map(([n, v]) => `${n}\u00a0${Math.round(v)}\u00a0%`).join(' · ');
  const extra = [end && `Fertig ca. ${end} Uhr`, active && s.speed_pct != null && `Tempo ${s.speed_pct} %`, active && fans && `Lüfter ${fans}`].filter(Boolean);
  $('#dev-extra').textContent = extra.join(' · ');
  const t = (a, b) => (a == null ? '–' : `${Math.round(a)}${b ? '/' + Math.round(b) : ''} °C`);
  const box = $('#cam-info');
  if (!s.connected) { box.innerHTML = '<b>Drucker getrennt</b>'; return; }
  box.innerHTML = `<b>${esc(s.state)}${active && s.progress != null ? ` · ${s.progress} %` : ''}</b>`
    + (active ? ` <span>${esc(String(s.filename).split('/').pop())}</span>` : '')
    + (active ? `<div class="ci-bar"><i style="width:${s.progress || 0}%"></i></div>` : '')
    + '<div class="ci-more">'
    + (active && s.layers ? `Schicht ${s.layer} / ${s.layers}` : '')
    + (active && left != null ? ` · noch ${fmtTime(left)}${end ? ` · fertig ca. ${end} Uhr` : ''}` : '')
    + `<br>${s.nozzles ? 'Düsen ' + s.nozzles.map((n, i) => `${i + 1}:\u00a0${t(n.temp, n.target)}`).join(' · ') : `Düse ${t(s.nozzle, s.nozzle_target)}`} · Bett ${t(s.bed, s.bed_target)}${s.chamber != null ? ` · Raum ${t(s.chamber)}` : ''}`
    + (active && (s.speed_pct != null || fans) ? `<br>${s.speed_pct != null ? `Tempo ${s.speed_pct} %` : ''}${fans ? ` · Lüfter ${fans}` : ''}` : '')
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
      if (await dialog('Druck wirklich stoppen? Das lässt sich nicht rückgängig machen.', { okText: '■ Ja, Druck stoppen', cancelText: 'Nein, weiterdrucken', danger: true })) await api('printer/action/stop', { method: 'POST', json: {} });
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
      camSet(!camOn);
    } else if (act === 'cam-full') {
      camFull(!$('#cam-wrap').classList.contains('full'));
    } else if (act === 'dev-files') await loadFiles();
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
      el.innerHTML = `<span class="grow">${name}</span><button>▶</button><button class="ghost danger">🗑</button>`;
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
  } catch (e) { box.innerHTML = `<div class="note err">${e.message}</div>`; }
}
