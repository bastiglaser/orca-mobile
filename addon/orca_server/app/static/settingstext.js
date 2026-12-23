// Slice-Einstellungen als Text: exportieren (Kopieren/Datei, z. B. für Claude oder Gemini) und wieder einlesen.
// Übernommen wird nur als ungespeicherte Änderung – Systemprofile bleiben unangetastet, „Speichern“ legt ein eigenes Profil an.
import { $, api, S, toast, emit } from './core.js';
import { setObjectSetting } from './plate.js';

const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const TYPE_DE = { machine: 'Drucker', process: 'Prozess', filament: 'Filament', part: 'Teil' };
let getSel = null;      // liefert die aktuelle Auswahl wie beim Slicen (aus app.js)
let afterApply = null;  // Einstellungen neu zeichnen
let lastText = '';
let pending = null;     // geprüfte Unterschiede, warten auf „Übernehmen“

export function initSettingsText(selFn, refreshFn) {
  getSel = selFn; afterApply = refreshFn;
  const pu = $('#stx-purpose');
  try { pu.value = localStorage.getItem('orca_stx_purpose') || ''; } catch (_) { /* egal */ }
  pu.addEventListener('input', () => { try { localStorage.setItem('orca_stx_purpose', pu.value); } catch (_) { /* egal */ } });
  $('#stx-file').addEventListener('change', async e => {
    const f = e.target.files[0];
    e.target.value = '';
    if (!f) return;
    if (f.size > 2_000_000) return toast('Datei zu groß für Einstellungen', true);
    $('#stx-in').value = await f.text();
    settingsTextAction('stx-check');
  });
}

async function copy(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch (_) { /* WebView ohne https */ }
  const ta = document.createElement('textarea');
  ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
  document.body.append(ta); ta.select();
  let ok = false;
  try { ok = document.execCommand('copy'); } catch (_) { ok = false; }
  ta.remove();
  return ok;
}

function showDiff(r) {
  const box = $('#stx-result');
  const sel = getSel();
  const warn = [];
  const h = r.head || {};
  if (h.machine && h.machine !== sel.machine) warn.push(`Text stammt vom Drucker „${h.machine}“, gewählt ist „${sel.machine}“.`);
  if (h.process && h.process !== sel.process && !sel.quick) warn.push(`Text nennt Prozess „${h.process}“, gewählt ist „${sel.process}“.`);
  if (r.changes.some(c => c.type === 'process') && sel.quickMode) warn.push('Schnellwahl aktiv: Die Prozess-Änderungen gelten zusätzlich und haben Vorrang vor der Schnellwahl.');
  let html = `<div class="note ${r.changes.length ? 'ok' : 'warn'}"><b>${r.changes.length ? `${r.changes.length} Änderung(en) gefunden` : 'Keine Änderungen gefunden'}</b>`
    + (r.same ? `<div class="small muted">${r.same} Wert(e) sind schon so eingestellt.</div>` : '')
    + warn.map(w => `<div class="small">⚠ ${esc(w)}</div>`).join('') + '</div>';
  if (r.changes.length) {
    html += '<div class="list stx-list">' + r.changes.map((c, i) => `<label class="stx-row"><input type="checkbox" data-i="${i}" checked>
      <span><b>${esc(c.label)}</b> <span class="muted small">${c.type === 'part' ? `Teil ${c.part} „${esc(c.part_name)}“` : TYPE_DE[c.type]} · ${esc(c.key)}</span><br>
      <span class="small"><s class="muted">${esc(c.old.slice(0, 60)) || '–'}</s> → <b>${esc(c.new.slice(0, 60))}</b></span></span></label>`).join('') + '</div>';
  }
  const skipped = [...r.errors.map(e => `✘ ${esc(e.label)} (${esc(e.key)} = ${esc(e.value)}): ${esc(e.reason)}`),
    ...(r.unknown || []).map(k => `✘ ${esc(k)}: unbekannter Schlüssel`),
    ...(r.secret || []).map(k => `✘ ${esc(k)}: Zugangsdaten werden nie übernommen`)];
  if (skipped.length) html += `<details class="note warn"><summary>${skipped.length} Zeile(n) nicht übernommen</summary><div class="small">${skipped.join('<br>')}</div></details>`;
  if (r.changes.length) html += '<button class="primary" data-act="stx-apply">Übernehmen (noch nicht gespeichert)</button>';
  box.innerHTML = html;
}

export async function settingsTextAction(a, btn) {
  try {
    if (a === 'stx-export') {
      if (btn) btn.disabled = true;
      const purpose = $('#stx-purpose').value;
      const job = $('#stx-src').value;
      let r;
      try {
        r = job ? await api(`jobs/${job}/settings-text`, { method: 'POST', json: { purpose } })
          : await api('settings-text/export', { method: 'POST', json: { ...getSel(), purpose } });
      } finally { if (btn) btn.disabled = false; }
      lastText = r.text;
      $('#stx-out').value = r.text;
      $('#stx-out-box').classList.remove('hidden');
      $('#stx-save').dataset.url = r.url;
      $('#stx-save').dataset.file = r.file.replace(/-[0-9a-f]{6}(\.\w+)$/, '$1');
      return toast('Einstellungen als Text erstellt');
    }
    if (a === 'stx-copy') return toast((await copy(lastText)) ? 'Kopiert – jetzt in den KI-Chat einfügen' : 'Kopieren nicht möglich – bitte „Als Datei“ nehmen', !lastText);
    if (a === 'stx-save') {
      if (!btn.dataset.url) return toast('Erst „Text erstellen“ tippen', true);
      // In der Android-App: Text direkt über den Speicherdialog sichern (der Download-Manager scheitert z. B. über Nabu Casa/VPN)
      if (window.OrcaApp && window.OrcaApp.saveText && lastText) {
        try { if (window.OrcaApp.saveText(btn.dataset.file || 'Orca-Einstellungen.txt', lastText)) return toast('Speicherort wählen …'); } catch (_) { /* ältere App → normaler Download */ }
      }
      const el = document.createElement('a');
      el.href = btn.dataset.url; el.download = btn.dataset.file || '';
      document.body.append(el); el.click(); el.remove();
      return toast('Datei wird heruntergeladen');
    }
    if (a === 'stx-file') return $('#stx-file').click();
    if (a === 'stx-check') {
      const text = $('#stx-in').value;
      if (!text.trim()) return toast('Erst Text einfügen (z. B. die Antwort der KI)', true);
      const s = getSel();
      const parts = (s.objects || []).map(o => ({ uid: o.uid, name: o.name, settings: o.settings || {} }));
      pending = await api('settings-text/parse', { method: 'POST', json: { ...s, objects: undefined, parts, text, filament: s.filaments[0] || s.filament } });
      return showDiff(pending);
    }
    if (a === 'stx-apply') {
      if (!pending) return;
      const on = [...document.querySelectorAll('#stx-result input[type=checkbox]')].filter(x => x.checked).map(x => pending.changes[+x.dataset.i]);
      if (!on.length) return toast('Nichts ausgewählt', true);
      let lost = 0;
      for (const c of on) {
        if (c.type === 'part') { if (!setObjectSetting(c.uid, c.key, c.value)) lost++; } else S.edits[c.type][c.key] = c.value;
      }
      if (lost) toast(`${lost} Teil-Einstellung(en) nicht übernommen – Teil nicht mehr auf der Platte`, true);
      emit('edits-changed');
      pending = null;
      $('#stx-result').innerHTML = `<div class="note ok"><b>${on.length} Änderung(en) übernommen.</b><div class="small">Sie gelten schon fürs Slicen. Teil-Einstellungen hängen am Teil (Objekt-Einstellungen). Profilwerte dauerhaft: Einstellungen → „Speichern“ (Systemprofile werden dabei als eigenes Profil gespeichert).</div></div>`;
      $('#stx-in').value = '';
      if (afterApply) await afterApply();
      return toast(`${on.length} Änderung(en) übernommen`);
    }
  } catch (e) { toast(e.message, true); }
}

/** Quelle für den Export auffrischen: aktuelle Platte oder der Slice aus der Vorschau. */
export function openSettingsText(jobId = null) {
  const sel = $('#stx-src');
  const name = ($('#pv-name')?.textContent || '').trim();
  sel.innerHTML = '<option value="">Aktuelle Platte (so würde jetzt gesliced)</option>'
    + (S.currentJob ? `<option value="${esc(S.currentJob)}">Slice in der Vorschau: ${esc(name || 'letzter Slice')}</option>` : '');
  sel.value = jobId && S.currentJob === jobId ? jobId : '';
  $('#stx-out-box').classList.add('hidden');
}
