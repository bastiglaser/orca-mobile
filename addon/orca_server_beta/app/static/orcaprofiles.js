// Eigene OrcaSlicer-Profile übernehmen: Datei (Preset-Bundle/ZIP/JSON/3MF) und Orca Cloud (Beta)
import { $, api, emit, saveState, toast, dialog } from './core.js';
import { openSettingsText } from './settingstext.js';

const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const TYPE_DE = { machine: 'Drucker', process: 'Prozess', filament: 'Filament' };
const COLORS = ['#00a896', '#f0a020', '#e8e8e8', '#202020'];

export async function openOrcaProfiles() {
  $('#oprof-result').innerHTML = '';
  openSettingsText();
  $('#own-box').open = false;
  $('#modal-oprof').classList.remove('hidden');
  await refreshCloud();
}

async function refreshCloud() {
  let st = { logged_in: false };
  try { st = await api('cloud/status'); } catch (_) { /* Server alt/offline */ }
  $('#cl-login').classList.toggle('hidden', st.logged_in);
  $('#cl-in').classList.toggle('hidden', !st.logged_in);
  $('#cl-paste').classList.toggle('hidden', !st.pending_oauth || st.logged_in);
  const t = x => x ? new Date(x * 1000).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' }) : '–';
  $('#cl-sub').textContent = st.logged_in ? `Angemeldet als ${st.name || st.email}` : 'Profile mit deinem Orca-Konto abgleichen';
  $('#cl-who').innerHTML = st.logged_in ? `Angemeldet: <b>${esc(st.email || st.name)}</b><br><span class="muted">Zuletzt geholt: ${t(st.last_pull)} · hochgeladen: ${t(st.last_push)}</span>` : '';
}

function showResult(r, title) {
  const imp = r.imported || [], sk = (r.skipped || []).filter(x => !/Systemprofil/.test(x.reason));
  let h = `<div class="note ${imp.length ? 'ok' : 'warn'}"><b>${esc(title)}: ${imp.length} Profil(e) übernommen</b>`;
  if (r.vendors_added && r.vendors_added.length) h += `<div class="small">Hersteller dazugeladen: ${esc(r.vendors_added.join(', '))}</div>`;
  h += '</div>';
  const hid = r.hidden || [];
  if (hid.length) {
    h += `<div class="note warn" id="oprof-hidden"><b>${hid.length === 1 ? '1 Profil erscheint' : `${hid.length} Profile erscheinen`} bei keinem deiner Drucker</b>\n`
      + `${esc(hid.slice(0, 5).map(x => x.name).join(', '))}${hid.length > 5 ? ` und ${hid.length - 5} weitere` : ''}\n`
      + 'In der Datei steht kein passender Drucker. Passt das Profil zu deinem Drucker, ordne es ihm zu.</div>'
      + '<button data-oprof-assign>Drucker zuordnen</button>';
  }
  h += '<div class="list">' + imp.map(x => `<div>✔ ${TYPE_DE[x.type]}: <b>${esc(x.name)}</b>${x.inherits ? ` <span class="muted small">(basiert auf ${esc(x.inherits)})</span>` : ''}</div>`).join('')
    + sk.map(x => `<div>✘ ${TYPE_DE[x.type]}: ${esc(x.name)} – <span class="muted">${esc(x.reason)}</span></div>`).join('') + '</div>';
  const sel = r.select || {};
  if (sel.machine || sel.process || (sel.filaments || []).length) {
    h += '<button class="primary" data-oprof-select>Jetzt auswählen</button>';
  }
  $('#oprof-result').innerHTML = h;
  const b = $('#oprof-result [data-oprof-select]');
  if (b) b.onclick = () => applySelection(sel);
  const as = $('#oprof-result [data-oprof-assign]');
  if (as) as.onclick = async () => {
    try { if (await assign(hid, r.machines || [])) { as.remove(); $('#oprof-hidden').remove(); } } catch (e) { toast(e.message, true); }
  };
  if (imp.length) emit('profiles-changed');
  if ($('#own-box').open) loadOwn();
}

// ---------------------------------------------------------------- Eigene Profile aufräumen (Issue 165)
let own = [], ownMachines = [];
const marked = new Set();   // „Typ|Name“
const key = p => `${p.type}|${p.name}`;
const ownHits = () => {
  const q = $('#own-q').value.trim().toLowerCase().split(/\s+/);
  return own.filter(p => q.every(w => `${p.name} ${p.vendor} ${TYPE_DE[p.type]}`.toLowerCase().includes(w)));
};

async function loadOwn() {
  try { ({ profiles: own, machines: ownMachines } = await api('profiles/own')); } catch (e) { return toast(e.message, true); }
  const all = new Set(own.map(key));
  marked.forEach(k => all.has(k) || marked.delete(k));
  renderOwn();
}

function renderOwn() {
  const hits = ownHits();
  $('#own-list').innerHTML = hits.map(p => `<label><input type="checkbox" data-k="${esc(key(p))}"${marked.has(key(p)) ? ' checked' : ''}><span>${esc(p.name)}`
    + `<small>${TYPE_DE[p.type]}${p.vendor ? ` · ${esc(p.vendor)}` : ''}${p.hidden ? ' · <span class="warn">bei keinem Drucker sichtbar</span>' : ''}</small></span></label>`).join('')
    || `<div class="small muted">${own.length ? 'Kein Treffer' : 'Noch keine eigenen Profile'}</div>`;
  updateOwn();
}

function updateOwn() {
  const hits = ownHits(), sel = own.filter(p => marked.has(key(p))), on = hits.filter(p => marked.has(key(p))).length;
  $('#own-all-row').classList.toggle('hidden', !hits.length);
  $('#own-all').checked = !!hits.length && on === hits.length;
  $('#own-all').indeterminate = on > 0 && on < hits.length;
  $('#own-count').textContent = `Alle ${hits.length} ${$('#own-q').value.trim() ? 'Treffer' : 'Profile'}`;
  const del = $('[data-act=oprof-own-del]'), as = $('[data-act=oprof-own-assign]');
  del.disabled = !sel.length;
  del.textContent = sel.length ? `${sel.length} löschen` : 'Löschen';
  as.disabled = !sel.length || sel.some(p => p.type === 'machine');   // ein Druckerprofil gehört zu keinem Drucker
}

async function deleteOwn() {
  const sel = own.filter(p => marked.has(key(p)));
  const names = sel.slice(0, 8).map(p => `• ${p.name}`).join('\n') + (sel.length > 8 ? `\n… und ${sel.length - 8} weitere` : '');
  if (!(await dialog(`${sel.length === 1 ? 'Dieses eigene Profil' : `Diese ${sel.length} eigenen Profile`} löschen?\n${names}\n\nDas lässt sich nicht rückgängig machen.`, { okText: 'Löschen', danger: true }))) return;
  const r = await api('profiles/own/delete', { method: 'POST', json: { items: sel.map(({ type, name }) => ({ type, name })) } });
  marked.clear();
  emit('profiles-changed');
  await loadOwn();
  if (r.kept.length) dialog(`${r.deleted.length} gelöscht, ${r.kept.length} behalten:\n${r.kept.map(k => `• ${k.name}: ${k.reason}`).join('\n')}`);
  else toast(`${r.deleted.length} Profil(e) gelöscht`);
}

/** Profile einem eingerichteten Drucker zuordnen; bei mehreren fragt ein Auswahlfeld. Gibt true zurück, wenn zugeordnet. */
async function assign(items, machines) {
  if (!machines.length) { toast('Es ist noch kein Drucker eingerichtet.', true); return false; }
  const machine = await pickMachine(items.length, machines);
  if (!machine) return false;
  await api('profiles/own/assign', { method: 'POST', json: { items: items.map(({ type, name }) => ({ type, name })), machine } });
  toast(`${items.length} Profil(e) erscheinen jetzt bei „${machine}“`);
  emit('profiles-changed');
  if ($('#own-box').open) await loadOwn();
  return true;
}

async function pickMachine(n, machines) {
  const what = n === 1 ? 'Dieses Profil' : `Diese ${n} Profile`;
  if (machines.length === 1) return (await dialog(`${what} bei „${machines[0]}“ anzeigen?`, { okText: 'Zuordnen' })) ? machines[0] : null;
  const sel = document.createElement('select');
  sel.innerHTML = machines.map(m => `<option>${esc(m)}</option>`).join('');
  const p = dialog(`${what} bei welchem Drucker anzeigen?`, { okText: 'Zuordnen' });
  $('#dlg-text').append(sel);   // der nächste Dialog setzt den Text neu und entfernt das Feld
  return (await p) ? sel.value : null;
}

async function applySelection(sel) {
  const patch = {};
  if (sel.machine) Object.assign(patch, { machine: sel.machine, process: '', filament: '', slots: [] });
  if (sel.process) patch.process = sel.process;
  const f = sel.filaments || [];
  if (f.length) {
    patch.filament = f[0];
    patch.slots = f.length > 1 ? f.slice(0, 4).map((n, i) => ({ name: n, color: COLORS[i % 4] })) : [];
  }
  await saveState(patch);
  toast('Profile ausgewählt – lade neu …');
  setTimeout(() => location.reload(), 500);
}

async function upload(file) {
  const fd = new FormData();
  fd.append('file', file, file.name);
  const r = await fetch('api/profiles/import', { method: 'POST', body: fd });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.detail || r.statusText);
  return d;
}

export function bindOrcaProfiles() {
  $('#own-box').addEventListener('toggle', () => { if ($('#own-box').open) { marked.clear(); $('#own-q').value = ''; loadOwn(); } });
  $('#own-q').addEventListener('input', renderOwn);
  $('#own-list').addEventListener('change', e => { marked[e.target.checked ? 'add' : 'delete'](e.target.dataset.k); updateOwn(); });
  $('#own-all').addEventListener('change', e => { ownHits().forEach(p => marked[e.target.checked ? 'add' : 'delete'](key(p))); renderOwn(); });
  $('#oprof-input').addEventListener('change', async e => {
    const f = e.target.files[0];
    e.target.value = '';
    if (!f) return;
    toast('Lese Profile …');
    try { showResult(await upload(f), f.name); } catch (err) { toast(err.message, true); }
  });
}

export async function orcaProfilesAction(a, btn) {
  try {
    if (a === 'oprof') return openOrcaProfiles();
    if (a === 'oprof-close') return $('#modal-oprof').classList.add('hidden');
    if (a === 'oprof-own-del') return await deleteOwn();
    if (a === 'oprof-own-assign') return await assign(own.filter(p => marked.has(key(p))), ownMachines);
    if (a === 'oprof-file') return $('#oprof-input').click();
    if (a === 'oprof-export') {
      const r = await api('profiles/export');
      const el = document.createElement('a');
      el.href = r.url; el.download = 'Orca-Mobile-Profile.zip';
      document.body.append(el); el.click(); el.remove();
      return toast(`${r.count} Profil(e) als ZIP – wird heruntergeladen`);
    }
    if (a === 'cl-login') {
      btn.disabled = true;
      try { await api('cloud/login', { method: 'POST', json: { email: $('#cl-email').value, password: $('#cl-pass').value } }); }
      finally { btn.disabled = false; }
      $('#cl-pass').value = '';
      toast('Bei Orca Cloud angemeldet');
      await refreshCloud();
      return orcaProfilesAction('cl-pull', $('[data-act=cl-pull]'));
    }
    if (a === 'cl-oauth') {
      const r = await api('cloud/oauth/start', { method: 'POST', json: { provider: btn.dataset.p } });
      $('#cl-paste').classList.remove('hidden');
      window.open(r.url, '_blank');
      return;
    }
    if (a === 'cl-finish') {
      await api('cloud/oauth/finish', { method: 'POST', json: { url: $('#cl-url').value } });
      $('#cl-url').value = '';
      toast('Bei Orca Cloud angemeldet');
      await refreshCloud();
      return orcaProfilesAction('cl-pull', $('[data-act=cl-pull]'));
    }
    if (a === 'cl-pull') {
      btn.disabled = true;
      toast('Hole Profile aus Orca Cloud …');
      try { showResult(await api('cloud/pull', { method: 'POST', json: {} }), 'Orca Cloud'); } finally { btn.disabled = false; }
      return refreshCloud();
    }
    if (a === 'cl-push') {
      if (!(await dialog('Neue oder hier geänderte eigene Profile zu Orca Cloud hochladen? (Es wird nichts gelöscht.)', { okText: 'Hochladen' }))) return;
      btn.disabled = true;
      let r;
      try { r = await api('cloud/push', { method: 'POST', json: {} }); } finally { btn.disabled = false; }
      $('#oprof-result').innerHTML = `<div class="note ${r.conflicts.length || r.failed.length ? 'warn' : 'ok'}"><b>${r.note || `${r.pushed.length} Profil(e) hochgeladen`}</b>`
        + r.pushed.map(n => `<div class="small">✔ ${esc(n)}</div>`).join('')
        + [...r.conflicts, ...r.failed].map(x => `<div class="small">✘ ${esc(x.name)} – ${esc(x.reason)}</div>`).join('') + '</div>';
      return refreshCloud();
    }
    if (a === 'cl-logout') {
      await api('cloud/logout', { method: 'POST', json: {} });
      toast('Abgemeldet – die übernommenen Profile bleiben erhalten');
      return refreshCloud();
    }
  } catch (e) { toast(e.message, true); }
}
