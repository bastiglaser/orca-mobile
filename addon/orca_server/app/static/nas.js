// NAS / Netzwerkspeicher (HA bindet die Freigabe unter /share oder /media ein):
// Dateien laden und Ergebnisse (3MF, STL, G-Code) dort speichern
import { $, api, enc, toast, dialog, emit } from './core.js';
import * as plate from './plate.js';

const KEY = 'om-nas-dir';
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const size = b => b > 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} kB`;
const date = t => new Date(t * 1000).toLocaleDateString('de-DE');
let cur = '';
let saver = null;  // { title, run(dir) } im Speichern-Modus, sonst null (Laden)

export function openNas() { saver = null; open(); }

// Speichern: run(dir, overwrite) ruft den Server auf; bei „gibt es schon“ wird nachgefragt
export function saveToNas(title, run) { saver = { title, run }; open(); }

function open() {
  $('#nas-title').textContent = saver ? `🗄️ ${saver.title}` : '🗄️ NAS / Netzwerkspeicher';
  $('#nas-save-bar').classList.toggle('hidden', !saver);
  $('#modal-nas').classList.remove('hidden');
  show(localStorage.getItem(KEY) || '');
}

async function show(path) {
  const list = $('#nas-list');
  list.innerHTML = '<div class="muted small">Lade …</div>';
  let r;
  try { r = await api(`nas?path=${enc(path)}${saver ? '&all=1' : ''}`); } catch (e) {
    if (path) return show(path.split('/').slice(0, -1).join('/'));  // Ordner weg → eine Ebene höher
    list.innerHTML = `<div class="note err">${esc(e.message)}</div>`;
    return;
  }
  cur = r.path;
  localStorage.setItem(KEY, cur);
  $('#nas-path').textContent = cur ? '/' + cur : 'Speicherorte';
  $('#nas-up').disabled = !cur;
  $('#nas-here').disabled = $('#nas-mkdir').disabled = !cur;
  const files = r.entries.filter(e => !e.dir).length;
  list.innerHTML = r.entries.map(e => `<div class="item" data-path="${esc(e.path)}" data-dir="${e.dir ? 1 : ''}">
      <span>${e.dir ? '📁' : e.name.toLowerCase().endsWith('.gcode') ? '📄' : '🧊'}</span><span class="grow">${esc(e.name)}${e.dir ? '' : `<br><small class="muted">${size(e.size)} · ${date(e.mtime)}</small>`}</span>
      ${e.dir ? '<span class="muted">›</span>' : saver ? '' : '<button class="primary">＋</button>'}</div>`).join('')
    || `<div class="note">${!cur ? 'Kein Speicher gefunden.' : saver ? 'Ordner ist leer.' : 'Keine STL-, 3MF-, OBJ- oder G-Code-Dateien in diesem Ordner.'}</div>`;
  if (r.more) list.insertAdjacentHTML('beforeend', '<div class="note">Nur die ersten 1000 Einträge werden angezeigt.</div>');
  $('#nas-hint').classList.toggle('hidden', cur.includes('/') || (cur && files > 0));
}

async function load(path) {
  const name = path.split('/').pop();
  toast(`Lade ${name} …`);
  try {
    const res = await api('nas/load', { method: 'POST', json: { path } });
    if (res.job) {  // fertiger G-Code → Vorschau; senden/starten nur über die Knöpfe dort (mit „Platte leer?“)
      emit('show-job', res.job.id);
      if (res.machine_mismatch) await dialog(`Achtung: Dieser G-Code wurde für „${res.machine_mismatch}“ erstellt, nicht für den gewählten Drucker. Nur senden, wenn er wirklich passt.`, { okText: 'Verstanden' });
      else toast(`„${name}“ geladen – in der Vorschau prüfen und senden`);
      return;
    }
    let last;
    for (const info of res) last = await plate.addObject(info);
    if (last) { plate.select(last); toast(`„${name}“ auf die Platte gelegt`); }
  } catch (e) { toast(`${name}: ${e.message}`, true); }
}

async function saveHere() {
  const dir = cur, s = saver;
  $('#modal-nas').classList.add('hidden');
  toast('Speichere aufs NAS …');
  try {
    let r;
    try { r = await s.run(dir, false); } catch (e) {
      if (!/gibt es dort schon/.test(e.message)) throw e;
      if (!await dialog(`${e.message}. Überschreiben?`, { okText: 'Überschreiben', danger: true })) return toast('Nicht gespeichert');
      r = await s.run(dir, true);
    }
    toast(`Gespeichert: /${r.path}`);
  } catch (e) { toast(e.message, true); }
}

export function bindNas() {
  $('#nas-up').addEventListener('click', () => show(cur.split('/').slice(0, -1).join('/')));
  $('#nas-here').addEventListener('click', saveHere);
  $('#nas-mkdir').addEventListener('click', async () => {
    const name = await dialog('Name des neuen Ordners', { input: '', okText: 'Anlegen' });
    if (!name) return;
    try { show((await api('nas/mkdir', { method: 'POST', json: { dir: cur, name } })).path); } catch (e) { toast(e.message, true); }
  });
  $('#nas-list').addEventListener('click', e => {
    const it = e.target.closest('.item');
    if (!it) return;
    if (it.dataset.dir) return show(it.dataset.path);
    if (saver) return;
    $('#modal-nas').classList.add('hidden');
    load(it.dataset.path);
  });
}
