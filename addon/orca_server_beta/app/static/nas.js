// Dateien vom NAS / Netzwerkspeicher laden (HA bindet die Freigabe unter /share oder /media ein)
import { $, api, enc, toast } from './core.js';
import * as plate from './plate.js';

const KEY = 'om-nas-dir';
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const size = b => b > 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} kB`;
const date = t => new Date(t * 1000).toLocaleDateString('de-DE');
let cur = '';

export function openNas() {
  $('#modal-nas').classList.remove('hidden');
  show(localStorage.getItem(KEY) || '');
}

async function show(path) {
  const list = $('#nas-list');
  list.innerHTML = '<div class="muted small">Lade …</div>';
  let r;
  try { r = await api('nas?path=' + enc(path)); } catch (e) {
    if (path) return show(path.split('/').slice(0, -1).join('/'));  // Ordner weg → eine Ebene höher
    list.innerHTML = `<div class="note err">${esc(e.message)}</div>`;
    return;
  }
  cur = r.path;
  localStorage.setItem(KEY, cur);
  $('#nas-path').textContent = cur ? '/' + cur : 'Speicherorte';
  $('#nas-up').disabled = !cur;
  const files = r.entries.filter(e => !e.dir).length;
  list.innerHTML = r.entries.map(e => `<div class="item" data-path="${esc(e.path)}" data-dir="${e.dir ? 1 : ''}">
      <span>${e.dir ? '📁' : '🧊'}</span><span class="grow">${esc(e.name)}${e.dir ? '' : `<br><small class="muted">${size(e.size)} · ${date(e.mtime)}</small>`}</span>
      ${e.dir ? '<span class="muted">›</span>' : '<button class="primary">＋</button>'}</div>`).join('')
    || `<div class="note">${cur ? 'Keine STL-, 3MF- oder OBJ-Dateien in diesem Ordner.' : 'Kein Speicher gefunden.'}</div>`;
  if (r.more) list.insertAdjacentHTML('beforeend', '<div class="note">Nur die ersten 1000 Einträge werden angezeigt.</div>');
  $('#nas-hint').classList.toggle('hidden', cur.includes('/') || (cur && files > 0));
}

async function load(path) {
  const name = path.split('/').pop();
  toast(`Lade ${name} …`);
  try {
    const res = await api('nas/load', { method: 'POST', json: { path } });
    let last;
    for (const info of res) last = await plate.addObject(info);
    if (last) { plate.select(last); toast(`„${name}“ auf die Platte gelegt`); }
  } catch (e) { toast(`${name}: ${e.message}`, true); }
}

export function bindNas() {
  $('#nas-up').addEventListener('click', () => show(cur.split('/').slice(0, -1).join('/')));
  $('#nas-list').addEventListener('click', e => {
    const it = e.target.closest('.item');
    if (!it) return;
    if (it.dataset.dir) return show(it.dataset.path);
    $('#modal-nas').classList.add('hidden');
    load(it.dataset.path);
  });
}
