// Eigene OrcaSlicer-Profile übernehmen: Datei (Preset-Bundle/ZIP/JSON/3MF) und Orca Cloud (Beta)
import { $, api, saveState, toast, dialog } from './core.js';
import { openSettingsText } from './settingstext.js';

const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const TYPE_DE = { machine: 'Drucker', process: 'Prozess', filament: 'Filament' };
const COLORS = ['#00a896', '#f0a020', '#e8e8e8', '#202020'];

export async function openOrcaProfiles() {
  $('#oprof-result').innerHTML = '';
  openSettingsText();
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
  h += '</div><div class="list">' + imp.map(x => `<div>✔ ${TYPE_DE[x.type]}: <b>${esc(x.name)}</b>${x.inherits ? ` <span class="muted small">(basiert auf ${esc(x.inherits)})</span>` : ''}</div>`).join('')
    + sk.map(x => `<div>✘ ${TYPE_DE[x.type]}: ${esc(x.name)} – <span class="muted">${esc(x.reason)}</span></div>`).join('') + '</div>';
  const sel = r.select || {};
  if (sel.machine || sel.process || (sel.filaments || []).length) {
    h += '<button class="primary" data-oprof-select>Jetzt auswählen</button>';
  }
  $('#oprof-result').innerHTML = h;
  const b = $('#oprof-result [data-oprof-select]');
  if (b) b.onclick = () => applySelection(sel);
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
