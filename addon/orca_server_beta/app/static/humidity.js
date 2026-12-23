// Filament-Feuchte: Feuchte-/Temperatursensoren aus Home Assistant (Filamentboxen), im Gerät-Reiter unter der Steckdose
import { $, api, toast } from './core.js';

let data = null, ents = null, draft = [];
const esc = v => String(v ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

export function initHumidity() {
  load();
  setInterval(load, 30000);
}

async function load() {
  try { data = await api('humidity'); } catch (_) { return; }
  render();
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
  body.innerHTML = `<div class="list">${boxes.map(b => {
    const [cls, txt] = level(b.humidity, d);
    return `<div class="item"><span class="grow"><b>${esc(b.name)}</b>${b.error ? `<br><small class="muted">${esc(b.error)}</small>` : `<br><small class="muted">${txt}</small>`}</span>
      <b class="${cls}">${b.humidity != null ? Math.round(b.humidity) + ' %' : '–'}</b>${b.temp != null ? `<span class="muted small">&nbsp;${b.temp.toFixed(1)} °C</span>` : ''}</div>`;
  }).join('')}</div>
    <div class="muted small">Gut: unter ${d.warn} % rF · feucht ab ${d.bad} % rF${cfg ? '' : ''}</div>
    <div class="row"><button class="ghost" data-act="hum-setup">⚙ Einrichten</button></div>`;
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
  $('#hum-box').open = true;
  load();
}

export async function humidityAction(act, btn) {
  try {
    if (act === 'hum-setup') await openSetup();
    else if (act === 'hum-close') $('#modal-hum').classList.add('hidden');
    else if (act === 'hum-save') await save();
    else if (act === 'hum-add') { readDraft(); draft.push({ name: '', humidity: '', temp: '' }); drawList(); }
    else if (act === 'hum-del') { readDraft(); draft.splice(+btn.dataset.i, 1); drawList(); }
  } catch (e) { toast(e.message, true); }
}
