// Energie & Steckdose: Live-Leistung, Verlauf, Ein/Aus, Auto-Aus und Verbrauch je Drucker (Daten aus Home Assistant)
import { $, api, toast, dialog } from './core.js';
import { activePrinter } from './printersetup.js';

let ov = null, chartAt = 0, chartPid = null;
const esc = v => String(v ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const pid = () => activePrinter()?.id || null;
const kwhTxt = (k, c) => k == null ? '–' : `${k < 10 ? k.toFixed(2) : k.toFixed(1)} kWh${c ? ` · ${c.toFixed(2)} €` : ''}`;
const hm = t => new Date(t * 1000).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });

export function initEnergy() {
  load();
  setInterval(load, 15000);
  $('#en-box').addEventListener('toggle', () => { if ($('#en-box').open) { chartAt = 0; load(); } });
}

async function load() {
  const p = pid();
  if (!p) { $('#en-sheet').classList.add('hidden'); return; }
  $('#en-sheet').classList.remove('hidden');
  try { ov = await api('energy?pid=' + encodeURIComponent(p)); } catch (_) { return; }
  render();
  if ($('#en-box').open && ov.cfg.power && (Date.now() - chartAt > 300000 || chartPid !== p)) loadChart(p);
}

function render() {
  const o = ov, lv = o.live || {}, sub = $('#en-sub'), box = $('#en-body');
  // Schnellknopf im Geräte-Fenster: nur wenn Drucker getrennt, Steckdose eingerichtet und aus (schaltet nur Strom, startet nie einen Druck)
  const off = !!o.ha && !!o.cfg?.switch && lv.switch !== 'on' && !$('#dev-conn').classList.contains('on');
  $('#dev-poweron').classList.toggle('hidden', !off);
  const recentOpen = !!box.querySelector('#en-recent')?.open;
  if (!o.ha) {
    sub.textContent = '';
    box.innerHTML = '<div class="note">Nur verfügbar, wenn Orca als Home-Assistant-Add-on läuft.</div>';
    return;
  }
  if (!o.configured) {
    sub.textContent = 'nicht eingerichtet';
    box.innerHTML = `<div class="note">Mit einer Steckdose aus Home Assistant (Zigbee oder WLAN, am besten mit Leistungsmessung) zeigt Orca hier Verbrauch und Verlauf, schaltet den Drucker ein und nach dem Druck automatisch aus.</div>
      <div class="row"><button data-act="en-setup">⚙ Einrichten</button></div>`;
    return;
  }
  const sw = lv.switch, on = sw === 'on';
  sub.textContent = [lv.power_w != null ? `${Math.round(lv.power_w)} W` : null, sw ? (on ? 'an' : sw === 'off' ? 'aus' : sw) : null].filter(Boolean).join(' · ');
  const ao = o.auto_off || {};
  let aoTxt = '';
  if (o.cfg.auto_off && o.cfg.switch) {
    if (o.busy) aoTxt = `Auto-Aus: nach dem Druck, ${o.cfg.off_delay} min Wartezeit, Düse unter ${o.cfg.off_temp} °C`;
    else if (ao.armed && ao.skip) aoTxt = 'Auto-Aus: diesmal ausgesetzt';
    else if (ao.armed && ao.off_at) aoTxt = ao.off_at * 1000 > Date.now() ? `Auto-Aus: ca. ${hm(ao.off_at)} Uhr (wenn Düse unter ${o.cfg.off_temp} °C)` : `Auto-Aus: wartet – ${ao.err ? 'Fehler: ' + ao.err : ao.why || 'Düse unter ' + o.cfg.off_temp + ' °C'}`;
    else aoTxt = 'Auto-Aus: aktiv nach dem nächsten Druck';
  }
  const smoke = o.smoke || {};
  const smokeTxt = !o.cfg.switch ? '' : smoke.active ? '🧯 Rauchmelder-Notabschaltung aktiv' : smoke.automations?.length ? '⚠️ Rauchmelder-Notabschaltung ist in HA ausgeschaltet' : '🧯 Keine Rauchmelder-Notabschaltung (unter ⚙ Einrichten)';
  box.innerHTML = `
    ${lv.error ? `<div class="note err">${esc(lv.error)}</div>` : ''}
    <div class="stats">
      <div><span>Leistung</span><b>${lv.power_w != null ? Math.round(lv.power_w) + ' W' : '–'}</b></div>
      <div><span>Steckdose</span><b>${sw ? (on ? 'an' : sw === 'off' ? 'aus' : esc(sw)) : '–'}</b></div>
      <div><span>Ø beim Druck</span><b>${o.avg_w != null ? o.avg_w + ' W' : '–'}</b><small>${o.samples ? o.samples + ' Drucke' : 'noch keine Messung'}</small></div>
    </div>
    ${o.cfg.power ? '<div class="en-chart" id="en-chart"><div class="muted small">Leistung der letzten 24 h wird geladen …</div></div>' : ''}
    ${aoTxt ? `<div class="en-row"><span class="grow">${esc(aoTxt)}</span>${ao.armed && !o.busy ? (ao.skip ? '<button class="ghost" data-act="en-unskip">Doch ausschalten</button>' : '<button class="ghost" data-act="en-skip">Diesmal nicht</button>') : ''}</div>` : ''}
    ${smokeTxt ? `<div class="en-row muted">${smokeTxt}</div>` : ''}
    ${o.recent?.length ? `<details id="en-recent"${recentOpen ? ' open' : ''}><summary>Verbrauch der letzten Aufträge</summary><div class="list">${o.recent.map(h => `<div class="item"><span class="grow">${new Date(h.started * 1000).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' })} – ${esc(h.name)}</span><b>${kwhTxt(h.kwh, h.kwh_cost)}</b></div>`).join('')}</div></details>` : ''}
    <div class="row wrap">
      ${o.cfg.switch ? (on ? '<button data-act="en-off">⭘ Ausschalten</button>' : '<button data-act="en-on">⏻ Einschalten</button>') : ''}
      <button class="ghost" data-act="en-setup">⚙ Einrichten</button>
    </div>`;
  if (lastChart && chartPid === pid()) drawChart(lastChart);
}

// ---------------------------------------------------------------- Verlauf (eine Linie, Hover zeigt Uhrzeit + Watt)
let lastChart = null;
async function loadChart(p) {
  chartAt = Date.now(); chartPid = p;
  try { lastChart = await api(`energy/history?pid=${encodeURIComponent(p)}&hours=24`); drawChart(lastChart); } catch (e) {
    const el = $('#en-chart'); if (el) el.innerHTML = `<div class="note err">${esc(e.message)}</div>`;
  }
}

function drawChart(d) {
  const el = $('#en-chart');
  if (!el) return;
  const pts = (d.points || []).filter(x => x[1] != null);
  if (pts.length < 2) { el.innerHTML = '<div class="muted small">Noch kein Verlauf in Home Assistant</div>'; return; }
  const W = Math.max(240, Math.round(el.clientWidth || 340)), H = 120, L = 34, B = 16, T = 8;
  const t0 = d.points[0][0], t1 = d.points[d.points.length - 1][0];
  const max = Math.max(10, ...pts.map(x => x[1]));
  const top = Math.ceil(max / (max > 200 ? 100 : 10)) * (max > 200 ? 100 : 10);
  const X = t => L + (t - t0) / (t1 - t0 || 1) * (W - L - 4), Y = w => T + (1 - w / top) * (H - T - B);
  const line = pts.map((x, i) => `${i ? 'L' : 'M'}${X(x[0]).toFixed(1)},${Y(x[1]).toFixed(1)}`).join('');
  const area = `${line}L${X(pts[pts.length - 1][0]).toFixed(1)},${Y(0)}L${X(pts[0][0]).toFixed(1)},${Y(0)}Z`;
  const ticks = [0, 6, 12, 18, 24].map(h => t0 + h * 3600).filter(t => t <= t1 + 60);
  el.innerHTML = `<div class="muted small">Leistung letzte 24 h (W)${d.kwh != null ? ` · zusammen ${kwhTxt(d.kwh, ov?.price ? d.kwh * ov.price : 0)}` : ''}</div>
    <div class="en-plot"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Leistung der letzten 24 Stunden">
      <line x1="${L}" x2="${W}" y1="${Y(top)}" y2="${Y(top)}" stroke="var(--line)" stroke-dasharray="3 4"/>
      <line x1="${L}" x2="${W}" y1="${Y(0)}" y2="${Y(0)}" stroke="var(--line)"/>
      <text x="${L - 4}" y="${Y(top) + 4}" text-anchor="end" font-size="11" fill="var(--muted)">${top}</text>
      <text x="${L - 4}" y="${Y(0)}" text-anchor="end" font-size="11" fill="var(--muted)">0</text>
      ${ticks.map(t => `<text x="${X(t)}" y="${H - 2}" text-anchor="middle" font-size="11" fill="var(--muted)">${hm(t)}</text>`).join('')}
      <path d="${area}" fill="var(--accent)" opacity=".18"/>
      <path d="${line}" fill="none" stroke="var(--accent2)" stroke-width="2" stroke-linejoin="round"/>
      <line id="en-x" y1="${T}" y2="${Y(0)}" stroke="var(--muted)" class="hidden"/>
    </svg><div class="en-tip hidden"></div></div>`;
  const svg = el.querySelector('svg'), tip = el.querySelector('.en-tip'), cross = el.querySelector('#en-x');
  const move = e => {
    const r = svg.getBoundingClientRect();
    const vx = (e.clientX - r.left) / r.width * W;
    const t = t0 + (vx - L) / (W - L - 4) * (t1 - t0);
    let best = pts[0];
    for (const p of pts) if (Math.abs(p[0] - t) < Math.abs(best[0] - t)) best = p;
    cross.setAttribute('x1', X(best[0])); cross.setAttribute('x2', X(best[0])); cross.classList.remove('hidden');
    tip.textContent = `${hm(best[0])} Uhr · ${Math.round(best[1])} W`;
    tip.style.left = `${X(best[0]) / W * 100}%`; tip.classList.remove('hidden');
  };
  svg.addEventListener('pointermove', move);
  svg.addEventListener('pointerdown', move);
  svg.addEventListener('pointerleave', () => { tip.classList.add('hidden'); cross.classList.add('hidden'); });
}

// ---------------------------------------------------------------- Bedienung
async function doSwitch(on) {
  const p = pid();
  const name = activePrinter()?.name || 'Drucker';
  if (!on && !(await dialog(`${name} jetzt über die Steckdose ausschalten?`, { okText: '⭘ Ausschalten', danger: true }))) return;
  let r = await api('energy/switch', { method: 'POST', json: { pid: p, on } });
  if (r.confirm) {
    if (!(await dialog(r.confirm, { okText: 'Trotzdem ausschalten', danger: true }))) return;
    r = await api('energy/switch', { method: 'POST', json: { pid: p, on, force: true } });
  }
  toast(on ? 'Eingeschaltet – der Drucker verbindet sich gleich' : 'Ausgeschaltet');
  load();
}

function opts(sel, list, cur, empty) {
  const known = list.some(x => x.id === cur);
  sel.innerHTML = `<option value="">${empty}</option>`
    + (cur && !known ? `<option value="${esc(cur)}">${esc(cur)} (nicht gefunden)</option>` : '')
    + list.map(x => `<option value="${esc(x.id)}">${esc(x.name)}${x.state != null && x.state !== '' ? ` (${esc(x.state)}${x.unit ? ' ' + esc(x.unit) : ''})` : ''}</option>`).join('');
  sel.value = cur || '';
}

async function openSetup() {
  const c = ov?.cfg || {};
  $('#en-pname').textContent = activePrinter()?.name || '';
  $('#modal-energy').classList.remove('hidden');
  $('#en-price').value = ov?.price || '';
  $('#en-auto').checked = !!c.auto_off;
  $('#en-delay').value = c.off_delay ?? 60;
  $('#en-temp').value = c.off_temp ?? 50;
  $('#en-standby').value = c.standby_w ?? 10;
  $('#en-bp-link').href = 'https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=' + encodeURIComponent(ov?.blueprint_url || '');
  ['#en-switch', '#en-power', '#en-energy'].forEach(s => { $(s).innerHTML = '<option>Lade Geräte aus Home Assistant …</option>'; });
  try {
    const e = await api('energy/entities');
    opts($('#en-switch'), e.switches, c.switch, '– keine –');
    opts($('#en-power'), e.power, c.power, '– keine –');
    opts($('#en-energy'), e.energy, c.energy, '– keine –');
    const mine = (e.blueprints || []).filter(b => c.switch && b.switches.includes(c.switch));
    $('#en-bp').innerHTML = mine.length
      ? mine.map(b => `${b.on ? '✅' : '⚠️'} ${esc(b.name)} ${b.on ? 'ist aktiv' : 'ist in HA ausgeschaltet'}`).join('<br>')
      : (e.blueprints || []).length ? 'Es gibt Notabschaltungen, aber keine für diese Steckdose.' : 'Noch keine Notabschaltung eingerichtet. Tippe unten, wähle in HA deine Rauchmelder und diese Steckdose und speichere.';
  } catch (err) {
    toast(err.message, true);
  }
}

async function saveSetup() {
  await api('energy/config', { method: 'PUT', json: {
    pid: pid(), switch: $('#en-switch').value, power: $('#en-power').value, energy: $('#en-energy').value,
    auto_off: $('#en-auto').checked, off_delay: +$('#en-delay').value || 60, off_temp: +$('#en-temp').value || 50, standby_w: +$('#en-standby').value || 10,
    price: +String($('#en-price').value).replace(',', '.') || 0,
  } });
  $('#modal-energy').classList.add('hidden');
  if ($('#en-auto').checked && !$('#en-switch').value) toast('Für Auto-Aus bitte auch die Steckdose wählen', true);
  else toast('Gespeichert');
  chartAt = 0; lastChart = null;
  $('#en-box').open = true;
  load();
}

export async function energyAction(act) {
  try {
    if (act === 'en-setup') await openSetup();
    else if (act === 'en-close') $('#modal-energy').classList.add('hidden');
    else if (act === 'en-save') await saveSetup();
    else if (act === 'en-on') await doSwitch(true);
    else if (act === 'en-off') await doSwitch(false);
    else if (act === 'en-skip' || act === 'en-unskip') {
      await api('energy/skip', { method: 'POST', json: { pid: pid(), skip: act === 'en-skip' } });
      toast(act === 'en-skip' ? 'Drucker bleibt diesmal an' : 'Auto-Aus wieder aktiv');
      load();
    }
  } catch (e) { toast(e.message, true); }
}

// ---------------------------------------------------------------- Prognose für einen geslicten Auftrag
// Orca-Zeitangabe „1d 2h 3m 4s“ → Sekunden
export function parseOrcaTime(s) {
  let sec = 0, ok = false;
  String(s || '').replace(/(\d+)\s*([dhms])/g, (_, n, u) => { ok = true; sec += +n * { d: 86400, h: 3600, m: 60, s: 1 }[u]; });
  return ok ? sec : null;
}

export async function forecast(timeText) {
  const sec = parseOrcaTime(timeText), p = pid();
  if (!sec || !p) return null;
  try {
    const o = await api('energy?pid=' + encodeURIComponent(p));
    if (!o.avg_w) return null;
    const kwh = o.avg_w * sec / 3600 / 1000;
    return { kwh, cost: o.price ? kwh * o.price : null, avg_w: o.avg_w, samples: o.samples };
  } catch (_) { return null; }
}
