// Spulen: was ist noch drauf, was ist eingelegt? Der Verbrauch wird nach jedem Druck vom Server abgezogen.
import { $, api, S, toast, dialog, emit } from './core.js';

export const LOW = 50;   // ab hier „fast leer“ (g)
let list = [], editId = null;
const esc = v => String(v ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const here = () => S.state.active_printer || (S.state.printer_list || [])[0]?.id || null;
const g = v => `${Math.round(v)} g`;

export async function loadSpools() {
  try { list = (await api('spools')).spools; } catch (_) { return; }
  render();
  emit('spools');
}
/** Im aktiven Drucker eingelegte Spulen: Fach → Spule */
export const loadedSpools = () => Object.fromEntries(list.filter(x => x.in && x.in.printer === here()).map(x => [x.in.slot, x]));

// Material und Farbe aus dem Namen vorschlagen („PETG rot“), bis man sie selbst setzt
const TYPES = ['PLA', 'PETG', 'ABS', 'ASA', 'TPU', 'PC', 'PA'];
const COLORS = { schwarz: '#202020', weiß: '#f5f5f5', weiss: '#f5f5f5', grau: '#808080', silber: '#b8bcc0', rot: '#d32f2f', orange: '#f57c00', gelb: '#fbc02d', grün: '#388e3c', gruen: '#388e3c', blau: '#1976d2', türkis: '#00a896', lila: '#7b1fa2', violett: '#7b1fa2', rosa: '#f06292', pink: '#e91e63', braun: '#795548', beige: '#d7c4a3', gold: '#c9a227',
  black: '#202020', white: '#f5f5f5', grey: '#808080', gray: '#808080', red: '#d32f2f', yellow: '#fbc02d', green: '#388e3c', blue: '#1976d2' };
let own = {};
function guess() {
  const words = $('#sp-name').value.toLowerCase().split(/[^a-zäöüß0-9]+/);
  const type = TYPES.find(t => words.includes(t.toLowerCase())), color = words.map(w => COLORS[w] || COLORS[w.replace(/^(hell|dunkel)/, '')]).find(Boolean);
  if (type && !own.type) $('#sp-type').value = type;
  if (color && !own.color) $('#sp-color').value = color;
}

export function initSpools() {
  loadSpools();
  $('#sp-name').addEventListener('input', guess);
  for (const k of ['type', 'color']) $(`#sp-${k}`).addEventListener('input', () => { own[k] = true; });
}

function place(x) {
  if (!x.in) return '';
  const p = (S.state.printer_list || []).find(y => y.id === x.in.printer);
  const many = (S.state.printer_list || []).length > 1;
  return `eingelegt${many ? ` in ${p ? p.name : 'anderem Drucker'}` : ''}${x.in.slot || list.some(y => y.in && y.in.printer === x.in.printer && y.in.slot) ? ` · Filament ${x.in.slot + 1}` : ''}`;
}

function render() {
  const sheet = $('#spool-sheet');
  const on = Object.values(loadedSpools());
  $('#spool-sub').textContent = on.length ? on.map(x => `${x.name}: ${g(x.left)}`).join(' · ') : list.length ? `${list.length} · keine eingelegt` : 'Wie viel ist noch drauf?';
  const sorted = [...list].sort((a, b) => !!b.in - !!a.in || (a.in?.slot || 0) - (b.in?.slot || 0) || a.name.localeCompare(b.name));
  sheet.querySelector('#spool-body').innerHTML = (list.length ? `<div class="list">${sorted.map(x => {
    const low = x.left < LOW;
    const sub = [x.type !== x.name.toUpperCase() ? x.type : '', place(x), low ? (x.left > 0 ? '⚠ fast leer' : '⚠ leer') : ''].filter(Boolean).join(' · ');
    return `<div class="item tap" data-act="sp-edit" data-id="${x.id}" role="button" tabindex="0"><span class="sp-dot" style="background:${x.color}"></span>
      <span class="grow"><b class="wrap-name">${esc(x.name)}</b>${sub ? `<br><small class="${low ? 'sp-low' : 'muted'}">${esc(sub)}</small>` : ''}
      <span class="sp-bar"><i style="width:${Math.min(100, x.left / x.full * 100)}%${low ? ';background:var(--warn)' : ''}"></i></span></span><b>${g(x.left)}</b></div>`;
  }).join('')}</div><div class="muted small">Antippen zum Ändern. Der Verbrauch wird nach jedem Druck von der eingelegten Spule abgezogen.</div>`
    : '<div class="note">Leg deine Spulen einmal an. Orca zieht dann nach jedem Druck den Verbrauch ab und warnt vor dem Start, wenn das Filament nicht reicht.</div>')
    + '<div class="row"><button data-act="sp-new">＋ Spule anlegen</button></div>';
}

async function open(id) {
  editId = id;
  const x = list.find(y => y.id === id);
  own = x ? { type: true, color: true } : {};
  $('#sp-title').textContent = x ? 'Spule ändern' : 'Neue Spule';
  $('#sp-name').value = x?.name || '';
  const slots = S.state.slots?.length ? S.state.slots : [{ color: '#00a896' }];
  $('#sp-type').value = x?.type || '';
  $('#sp-color').value = x?.color || slots[0].color || '#00a896';
  $('#sp-left').value = x ? Math.round(x.left) : 1000;
  $('#sp-del').classList.toggle('hidden', !x);
  // Bis 4 Fächer anbieten, wenn der Drucker mehrere Filamente kann oder gerade nutzt; sonst nur „eingelegt“
  const n = Math.max(slots.length, ...list.filter(y => y.in).map(y => y.in.slot + 1), S.printerFilaments ? 4 : 1);
  const other = x?.in && x.in.printer !== here();
  $('#sp-in').innerHTML = `<option value="">Nein, liegt im Regal</option>`
    + (other ? `<option value="keep" selected>${esc(place(x))}</option>` : '')
    + (here() ? Array.from({ length: n }, (_, i) => {
      const cur = list.find(y => y.id !== id && y.in && y.in.printer === here() && y.in.slot === i);
      return `<option value="${i}">${n > 1 ? `Ja, als Filament ${i + 1}` : 'Ja'}${cur ? ` (statt ${esc(cur.name)})` : ''}</option>`;
    }).join('') : '');
  if (!other) $('#sp-in').value = x ? (x.in ? String(x.in.slot) : '') : (here() && !loadedSpools()[0] ? '0' : '');
  $('#modal-spool').classList.remove('hidden');
}

async function save() {
  const where = $('#sp-in').value, left = parseFloat($('#sp-left').value);
  if (!$('#sp-name').value.trim() && !$('#sp-type').value.trim()) return toast('Bitte einen Namen eintragen, z. B. „PLA schwarz“', true);
  if (!(left >= 0)) return toast('Bitte eintragen, wie viel Gramm noch drauf sind', true);
  const body = { name: $('#sp-name').value, type: $('#sp-type').value, color: $('#sp-color').value, left };
  if (where !== 'keep') body.in = where === '' ? null : { printer: here(), slot: +where };
  await api(editId ? `spools/${editId}` : 'spools', { method: editId ? 'PUT' : 'POST', json: body });
  $('#modal-spool').classList.add('hidden');
  toast('Gespeichert');
  $('#spool-box').open = true;
  if (body.in) emit('spool-color', { slot: body.in.slot, color: body.color });   // Farbe der eingelegten Spule auch im Modell zeigen
  await loadSpools();
}

export async function spoolAction(act, btn) {
  try {
    if (act === 'sp-new') await open(null);
    else if (act === 'sp-edit') await open(btn.dataset.id);
    else if (act === 'sp-close') $('#modal-spool').classList.add('hidden');
    else if (act === 'sp-save') await save();
    else if (act === 'sp-full') $('#sp-left').value = 1000;
    else if (act === 'sp-del') {
      if (!(await dialog(`Spule „${$('#sp-name').value}“ aus der Liste entfernen?`, { okText: 'Entfernen', danger: true }))) return;
      await api(`spools/${editId}`, { method: 'DELETE' });
      $('#modal-spool').classList.add('hidden');
      await loadSpools();
    }
  } catch (e) { toast(e.message, true); }
}

/** Reicht das Filament? Für den Prüfdialog vor dem Druck. known = Fächer, deren Rest der Drucker selbst meldet. */
let short = null;
/** Spule, die beim letzten Vergleich nicht gereicht hat (für den Knopf „Rest berichtigen“) */
export const shortSpool = () => short;
export function spoolHints(grams, known = []) {
  const on = loadedSpools(), out = [];
  short = null;
  grams.forEach((need, i) => {
    const x = on[i];
    if (!x || !(need > 0) || known.includes(i)) return;
    if (need <= x.left) return;
    short ||= x.id;
    out.push(`Filament reicht nicht: Auf „${x.name}“ sind noch ${g(x.left)}, der Druck braucht ${need.toFixed(1).replace('.0', '').replace('.', ',')} g. Volle Spule einlegen oder den Rest berichtigen.`);
  });
  return out;
}
