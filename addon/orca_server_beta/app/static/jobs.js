// Aufträge: Warteschlange (nie Autostart), Kamera-Prüfung „Platte leer?“, Verbrauch/Kosten, Kalibrierung
import { PROBLEMS, rateHtml, suggest } from './rate.js';
import { $, $$, api, enc, S, toast, emit, on, dialog, saveState } from './core.js';
import { printHints } from './check.js';
import { loadSpools, shortSpool, spoolAction } from './spools.js';

// ---------------------------------------------------------------- Prüfdialog „Ist die Platte leer?“
let checkResolve = null, hist = [];
let nextJob = null;  // Auftrag, den „nächsten Druck starten“ startet

export function confirmPlateEmpty(title = 'Ist die Druckplatte leer?', opts = {}) {
  return new Promise(res => {
    checkResolve = res;
    $('#mc-title').textContent = title;
    // Mit Sperrzone darf genau dort noch ein Teil liegen – sonst muss die Platte leer sein
    $('#mc-ok-text').textContent = opts.keepout
      ? 'Ich habe geprüft: Die Platte ist frei – nur in der Sperrzone (🚧) liegt noch ein Teil.'
      : 'Ich habe geprüft: Die Platte ist leer und sauber.';
    $('#mc-ok').checked = false;
    $('#mc-go').disabled = true;
    // ASA/ABS: Hinweis zum Vorheizen des Bauraums (nur ein Knopf – gestartet wird erst mit „Druck starten“)
    $('#mc-soak').classList.toggle('hidden', !opts.soak);
    $('#mc-soak-go').textContent = 'Bett vorheizen';
    $('#modal-check').classList.remove('hidden');
    const box = $('#mc-checks');
    box.classList.add('hidden');
    $('#mc-spool').classList.add('hidden');
    hintsFor = opts.job || null;
    showHints();
    loadSnapshot();
  });
}

let hintsFor = null;
async function showHints() {
  const box = $('#mc-checks'), id = hintsFor, res = checkResolve;
  const l = id ? await printHints(id) : [];
  if (checkResolve !== res || hintsFor !== id) return;
  box.textContent = l.length ? `Vor dem Start ansehen:\n${l.map(t => '• ' + t).join('\n')}` : '';
  box.classList.toggle('hidden', !l.length);
  $('#mc-spool').classList.toggle('hidden', !shortSpool());
}

async function loadSnapshot() {
  const img = $('#mc-img'), hint = $('#mc-hint');
  img.src = '';
  $('#mc-loading').classList.remove('hidden');
  $('#mc-loading').textContent = 'Lade Kamerabild …';
  hint.className = 'note';
  hint.textContent = '';
  img.onload = () => $('#mc-loading').classList.add('hidden');
  img.onerror = () => { $('#mc-loading').textContent = 'Kein Kamerabild – bitte direkt am Drucker prüfen.'; };
  img.src = `api/printer/snapshot?t=${Date.now()}`;
  try {
    const c = await api('printer/plate-check');
    if (c.no_camera) hint.textContent = 'Dieser Drucker hat keine Kamera – bitte direkt am Drucker prüfen, dass die Platte leer ist.';
    else if (c.similarity == null) hint.textContent = 'Tipp: Unter „Aufträge“ ein Bild der leeren Platte speichern, dann vergleicht die App automatisch.';
    else {
      hint.className = 'note ' + (c.looks_empty ? 'ok' : 'err');
      hint.textContent = c.looks_empty ? `Sieht aus wie die leere Platte (${c.similarity} % ähnlich). Bitte trotzdem selbst prüfen.`
        : `⚠ Unterschied zum Bild der leeren Platte (${c.similarity} % ähnlich) – liegt noch etwas auf der Platte?`;
    }
  } catch (_) { /* Kamera nicht da */ }
}

function closeCheck(ok) {
  $('#modal-check').classList.add('hidden');
  $('#mc-img').src = '';
  if (checkResolve) checkResolve(ok);
  checkResolve = null;
}

// ---------------------------------------------------------------- Meldungen aufs Handy
const phoneName = s => s.replace('notify.mobile_app_', '').replaceAll('_', ' ');

async function loadPhones() {
  const d = await api('notify').catch(() => null);
  if (!d) return;
  const chosen = S.state.notify_service || '', sel = $('#opt-notify');
  const list = [...new Set([...d.phones, ...(chosen ? [chosen] : [])])];
  sel.replaceChildren(new Option('wie in den Add-on-Einstellungen', ''), ...list.map(s => new Option(phoneName(s), s)));
  sel.value = chosen;
  $('#notify-note').textContent = d.current.startsWith('notify.mobile_app_') ? `Fotos gehen an „${phoneName(d.current)}“ (Home-Assistant-App).`
    : d.phones.length ? 'Für ein Foto aufs Handy bitte hier dein Handy auswählen.'
      : 'Kein Handy gefunden: Installiere die Home-Assistant-App auf dem Handy, melde dich an und starte Home Assistant neu.';
}

// ---------------------------------------------------------------- Warteschlange
let qTimer = null;

export function initJobs() {
  $('#mc-ok').addEventListener('change', e => ($('#mc-go').disabled = !e.target.checked));
  qTimer = setInterval(refreshQueue, 5000);
  refreshQueue();
  on('spools', () => { if (checkResolve) showHints(); });   // Rest im Prüffenster berichtigt: Hinweis neu rechnen
  $('#opt-first-layer').addEventListener('change', e => saveState({ first_layer: e.target.checked }));
  $('#opt-done-photo').addEventListener('change', e => saveState({ done_photo: e.target.checked }));
  $('#fold-notes').addEventListener('toggle', e => { if (e.target.open) loadPhones(); });
  $('#opt-notify').addEventListener('change', async e => { await saveState({ notify_service: e.target.value }); loadPhones(); });
  on('printer-status', st => {   // „läuft ein anderer Druck“ gilt nur, solange er läuft
    const el = $('#send-status');
    if (el.dataset.busy && [0, 8, 9].includes(st?.state_code)) { el.textContent = ''; delete el.dataset.busy; }
  });
  on('again-ask', l => printAgain(l.job, l.bad));
  document.addEventListener('click', e => { const b = e.target.closest('[data-rate]'); if (b) rate(b); });
  $('#st-hist').addEventListener('click', e => { const b = e.target.closest('[data-again]'); if (b) printAgain(b.dataset.again, hist.find(h => h.job === b.dataset.again && h.rating)?.rating); });
  $$('#cal-kind button').forEach(b => b.addEventListener('click', () => {
    $$('#cal-kind button').forEach(x => x.classList.toggle('on', x === b));
    showCalInfo(b.dataset.kind);
  }));
}

/** Ist der Vorschlag schon eingestellt? */
function taken(s, used) {
  if (!s?.t) return false;
  if (s.t === 'brim') return !['profile', 'off', 'none', undefined].includes(S.state.quick?.brim) || /^(outer|brim_ears|inner)/.test(S.edits.process.brim_type || '');
  const fil = used?.filament_name;   // bei mehreren Filamenten zählt nur das, um das es ging
  const sets = s.t !== 'filament' ? [S.edits[s.t]] : S.state.filament === fil ? [S.edits.filament] : (S.state.slots || []).filter(x => x.name === fil).map(x => x.set);
  return sets.some(e => e && s.key in e && Math.abs(parseFloat([].concat(e[s.key])[0]) - s.to) < 1e-6);
}

/** Bewertung eines Drucks: „gut“, „schlecht“, ein Problem oder leer (zurücknehmen). */
async function rate(b) {
  const v = b.dataset.v;
  b.disabled = true;
  try {
    await api('queue/rate', { method: 'POST', json: { id: b.dataset.rate, ok: v ? v === 'gut' : null, problem: v === 'schlecht' || v === 'gut' ? '' : v, fil: b.dataset.fil ? +b.dataset.fil : null } });
    if ($('#view-jobs').classList.contains('active')) loadStats();
    await refreshQueue();
  } catch (e) { b.disabled = false; toast(e.message, true); }
}

let qBusy = false, lastSig = null, seen = false;
export async function refreshQueue() {
  if (qBusy) return;  // bei langsamer Verbindung keine Anfragen stapeln
  qBusy = true;
  let q;
  try { q = await api('queue'); } catch (_) { return; } finally { qBusy = false; }
  if (lastSig !== null && lastSig.split('|')[1] !== String(q.awaiting_clear)) loadSpools();   // Druck zu Ende: Rest auf der Spule hat sich geändert
  emit('queue-state', q);
  const waiting = q.items.filter(i => i.status === 'wartet').length;
  nextJob = q.items.find(i => i.status === 'wartet')?.job;
  // Druck gestartet, fertig oder gestoppt: offene Liste „Frühere Drucke“ gleich mitziehen
  const sig = `${q.current}|${q.awaiting_clear}|${q.note}|${q.again?.job}`;
  if (lastSig !== null && sig !== lastSig && $('#view-jobs').classList.contains('active')) loadStats();
  lastSig = sig;
  const sent = $('#send-status');
  if (q.awaiting_clear && sent.textContent.startsWith('Druck gestartet')) sent.innerHTML = `${q.rate?.result === 'abgebrochen' ? 'Druck abgebrochen' : 'Druck beendet'}. <button class="linkish" data-act="go-device">Ansehen und bewerten</button>`;
  if (!q.awaiting_clear && /^Druck (beendet|abgebrochen)/.test(sent.textContent)) sent.textContent = '';
  const badge = $('#nav-badge');
  // „!“ nur, bis der Hinweis zum Abräumen einmal zu sehen war (er steht unter „Aufträge“ und „Gerät“)
  if (!q.awaiting_clear) seen = false;
  else if (document.visibilityState === 'visible' && $('#view-jobs.active, #view-device.active')) seen = true;
  const alert = q.awaiting_clear && !seen;
  badge.classList.toggle('hidden', !(waiting || alert));
  badge.textContent = alert ? '!' : waiting;
  for (const banner of [$('#q-banner'), $('#dev-clear')]) {
    banner.classList.toggle('hidden', !q.awaiting_clear && !q.rate);
    const text = q.awaiting_clear ? `🧹 ${q.note || 'Druck beendet.'}` : '', key = (text || q.rate) && text + JSON.stringify(q.rate || '') + (q.rate?.rating?.problem ? taken(suggest(q.rate.rating.problem, q.rate.rating.used), q.rate.rating.used) : '');
    if (banner.dataset.t === key) continue;
    banner.dataset.t = key;
    banner.innerHTML = (text ? `${escH(text)}<div class="row"><button class="small-btn" data-act="q-cleared">✓ Platte ist leer</button></div>` : q.rate ? escH(`Letzter Druck: „${q.rate.name}“`) : '') + rateHtml(q.rate, false, taken);
  }
  $('#q-next').disabled = !waiting;
  for (const id of ['#q-next', '#q-note']) $(id).classList.toggle('hidden', !waiting);
  $('#q-next').textContent = `▶ Platte prüfen & nächsten Druck starten (${waiting} wartend)`;
  for (const again of [$('#q-again'), $('#dev-again')]) {
    again.classList.toggle('hidden', !q.again);
    if (q.again) { again.textContent = `↻ „${q.again.name}“ nochmal drucken`; again.onclick = () => printAgain(q.again.job, q.again.bad); }
  }
  for (const id of ['#first-layer', '#dev-badge']) $(id).classList.toggle('hidden', !q.first_layer);
  if (q.first_layer && $('#view-device').classList.contains('active')) emit('first-layer', q.first_layer.at);
  const box = $('#q-list');
  box.innerHTML = q.items.length ? '' : '<div class="muted">Leer. In der Vorschau legst du mit „＋ Warteschlange“ Drucke hier ab.</div>';
  let pos = 0;   // Reihenfolge: oben = zuerst, nur wartende Einträge werden nummeriert
  const total = waiting;
  if (total > 1) box.insertAdjacentHTML('beforeend', '<div class="muted"><small>Reihenfolge: oben wird zuerst gedruckt, unten zuletzt.</small></div>');
  for (const i of q.items) {
    const el = document.createElement('div');
    el.className = 'item';
    const nr = i.status === 'wartet' ? ++pos : 0;
    const tag = nr ? `<b title="Platz in der Reihenfolge">${nr}.</b> ` : '';
    const hint = nr === 1 ? '<br><small class="muted">▶ kommt als nächstes</small>' : nr && nr === total ? '<br><small class="muted">⏹ kommt zuletzt</small>' : '';
    el.innerHTML = `<span class="grow">${tag}${escH(i.name)}${i.plate != null && !String(i.name).startsWith('Platte') ? ` · Platte ${i.plate + 1}` : ''}${i.quick ? `<br><small class="muted">⚡ ${escH(i.quick)}</small>` : ''}${i.warnings ? `<br><small style="color:var(--warn)">⚠ ${i.warnings === 1 ? '1 Warnung' : i.warnings + ' Warnungen'} beim Slicen – in der Vorschau ansehen</small>` : ''}${hint}</span><span class="q-status ${i.status}">${i.status}</span>` +
      (i.status === 'wartet' ? '<button class="ghost">▲</button><button class="ghost">▼</button><button class="ghost danger">✕</button>' :
        (i.status !== 'druckt' ? '<button class="ghost danger">✕</button>' : ''));
    const btns = el.querySelectorAll('button');
    if (i.status === 'wartet') {
      btns[0].onclick = () => api(`queue/${i.id}/move`, { method: 'POST', json: { delta: -1 } }).then(refreshQueue);
      btns[1].onclick = () => api(`queue/${i.id}/move`, { method: 'POST', json: { delta: 1 } }).then(refreshQueue);
      btns[2].onclick = () => api(`queue/${i.id}`, { method: 'DELETE' }).then(refreshQueue);
    } else if (btns[0]) btns[0].onclick = () => api(`queue/${i.id}`, { method: 'DELETE' }).then(refreshQueue);
    box.append(el);
  }
}

export async function addToQueue(jobIds) {
  try {
    await api('queue', { method: 'POST', json: { jobs: jobIds } });
    toast(`${jobIds.length} Auftrag/Aufträge in der Warteschlange`);
    refreshQueue();
  } catch (e) { toast(e.message, true); }
}

export async function startNext() {
  if (!(await confirmPlateEmpty('Platte leer? Dann startet der nächste Auftrag.', { job: nextJob }))) return;
  try {
    const r = await api('queue/confirm', { method: 'POST', json: { plate_checked: true } });
    toast(r.started ? `Gestartet: ${r.started.name}` : 'Keine wartenden Aufträge');
    if (r.started) emit('print-started');
  } catch (e) { toast(e.message, true); }
  refreshQueue();
}

const mb = v => String(v).replace('.', ',');
export async function loadStorage() {
  try {
    const s = await api('storage');
    $('#sto-total').textContent = `${mb(s.total_mb)} MB gesamt`;
    $('#sto-boxes').innerHTML = `<div><span>Slices</span><b>${s.jobs}</b><small>${mb(s.jobs_mb)} MB</small></div>` +
      `<div><span>Modelle</span><b>${s.models}</b><small>${mb(s.models_mb)} MB</small></div>`;
    $('#sto-note').textContent = `Automatisch gelöscht werden Slices nach ${s.keep_days} Tagen (in Home Assistant beim Add-on Orca unter „Konfiguration“ einstellbar) und Modelle, die auf keiner Platte liegen und ${Math.max(7, s.keep_days)} Tage nicht benutzt wurden. Aufträge in der Warteschlange und die letzten drei bleiben immer erhalten.`;
  } catch (_) { /* ignore */ }
}

async function cleanStorage(all) {
  if (all && !(await dialog('Alle Aufträge und Modelle löschen, die nicht in der Warteschlange stehen bzw. auf keiner Platte liegen? Die letzten drei Aufträge bleiben erhalten.', { okText: 'Löschen' }))) return;
  const r = await api('storage/cleanup', { method: 'POST', json: { all } });
  toast(`Gelöscht: ${r.jobs} Aufträge, ${r.models} Modelle`);
  loadStorage();
}

const euro = v => v.toFixed(2).replace('.', ',') + ' €';
const escH = t => String(t ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

export async function loadSlices() {
  try {
    const [list, q] = await Promise.all([api('jobs'), api('queue')]);
    const queued = new Set(q.items.filter(i => ['wartet', 'startet', 'druckt'].includes(i.status)).map(i => i.job));
    $('#sl-sum').textContent = list.length ? `${list.length} Slice${list.length === 1 ? '' : 's'}` : '';
    const twice = j => list.filter(x => x.name === j.name).length > 1;   // eigene Werte dazuschreiben: Daran erkennt man auch Slices mit gleichem Namen
    const what = j => { const u = j.result?.used; return !u ? '' : [...new Set([...(u.rows || []).filter(r => r.includes(' → ')).slice(0, 4), ...(twice(j) ? (u.text || '').split(' · ').filter(t => /^(Stützen|Rand):/.test(t)) : [])])].map(t => ' · ' + escH(t.replace(/(\d)\.(\d)/g, '$1,$2'))).join(''); };
    const names = new Set(), old = j => { const o = names.has(j.name); names.add(j.name); return o; };   // gleicher Name: nur der neueste ohne Zusatz
    $('#sl-list').innerHTML = list.map(j => `<div class="item" data-id="${escH(j.id)}">
        <span class="grow tap" data-open><b>${escH(j.name)}</b><br><small class="muted">${old(j) ? 'ältere Fassung vom ' : ''}${new Date(j.created * 1000).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' })}
        · ${j.status === 'fertig' ? escH((j.result?.stats || {})['estimated printing time (normal mode)'] || 'fertig') : escH(j.status)}${j.result?.quick ? ' · ⚡ ' + escH(j.result.quick.split(' · ')[0]) : ''}${queued.has(j.id) ? ' · in Warteschlange' : ''}${what(j)}</small></span>
        ${j.reopenable && j.status === 'fertig' ? '<button class="ghost" data-reopen title="Neu bearbeiten: Platte und Einstellungen wieder laden">↩️</button>' : ''}<button class="ghost" data-ren title="Umbenennen">✏️</button>${queued.has(j.id) ? '' : '<button class="ghost danger" data-del>🗑</button>'}</div>`).join('') || '<div class="muted">Keine Slices gespeichert.</div>';
    $('#sl-list').querySelectorAll('.item').forEach(el => {
      el.querySelector('[data-del]')?.addEventListener('click', async () => {
        if (!(await dialog(`Slice „${el.querySelector('b').textContent}“ vom ${el.querySelector('small').textContent.split('·')[0].replace('ältere Fassung vom', '').trim()} löschen?`, { okText: 'Löschen', danger: true }))) return;
        try { await api('jobs/' + el.dataset.id, { method: 'DELETE' }); el.remove(); toast('Slice gelöscht'); emit('jobs-changed'); loadStorage(); loadSlices(); } catch (e) { toast(e.message, true); }
      });
      el.querySelector('[data-open]')?.addEventListener('click', () => emit('show-job', el.dataset.id));
      el.querySelector('[data-reopen]')?.addEventListener('click', () => reopenJob(el.dataset.id));
      el.querySelector('[data-ren]')?.addEventListener('click', async () => {
        if (await renameJob(el.dataset.id, el.querySelector('b').textContent)) loadSlices();
      });
    });
  } catch (_) { /* ignore */ }
}

/** Fertigen Slice zurück in die Vorbereitung holen: gleiche Teile, Profile und Änderungen – dann ändern und neu slicen.
 *  Name: vorgeschlagen wird die nächste freie Nummer („Name 1“); wer den alten Namen eintippt, bekommt einen zweiten Slice
 *  mit gleichem Namen (der alte bleibt in der Liste). Gedruckt wird nichts. */
async function reopenJob(id) {
  let r;
  try { r = await api(`jobs/${id}/restore`); } catch (e) { return toast(e.message, true); }
  if (r.missing.length) return toast(`Modell nicht mehr vorhanden (${r.missing.join(', ')}) – bitte neu hinzufügen.`, true);
  const name = await dialog(`„${r.name}“ neu bearbeiten? Die aktuelle Platte wird ersetzt (sie wird vorher als Projekt gesichert). Name des neuen Slice:`,
    { input: r.suggested, okText: 'Öffnen' });
  if (!name) return;
  const { restore } = r;
  try {
    if (S.state.plate?.length) {
      await new Promise(res => setTimeout(res, 700)); // laufendes Speichern der Platte abwarten
      const t = new Date().toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' });
      await api('projects', { method: 'POST', json: { name: `Vor Neubearbeitung ${t}` } });
    }
    await saveState({ ...restore.state, plate: restore.plate, plates: 1, plate_active: 0, plate_names: { 0: name }, keepout: {} });
    sessionStorage.setItem('om-reopen-edits', JSON.stringify(restore.edits || {}));
    location.reload();
  } catch (e) { toast(e.message, true); }
}

/** Nach dem Neuladen: ungespeicherte Änderungen des geöffneten Slice wieder setzen (einmalig). */
export function applyReopenEdits() {
  const raw = sessionStorage.getItem('om-reopen-edits');
  if (raw == null) return;
  sessionStorage.removeItem('om-reopen-edits');
  try {
    const e = JSON.parse(raw);
    for (const t of ['machine', 'process', 'filament']) S.edits[t] = e[t] || {};
    emit('edits-changed');
  } catch (_) { /* ignorieren */ }
}

/** Slice umbenennen – der Name wird zum Dateinamen am Drucker. */
export async function renameJob(id, current) {
  const name = await dialog('Name für den Drucker (so erscheint die Datei dort):', { input: current || '', okText: 'Umbenennen' });
  if (!name) return false;
  try {
    const r = await api('jobs/' + id, { method: 'PATCH', json: { name } });
    toast(`Umbenannt – am Drucker: ${r.file}`);
    emit('jobs-changed');
    emit('job-renamed', { from: current, to: name });
    return true;
  } catch (e) { toast(e.message, true); return false; }
}

async function clearSlices() {
  if (!(await dialog('Alle geslicten Dateien löschen? Aufträge in der Warteschlange bleiben erhalten.', { okText: 'Alle löschen' }))) return;
  const r = await api('jobs/delete', { method: 'POST', json: { all: true } });
  toast(`${r.deleted} Slice(s) gelöscht${r.skipped ? `, ${r.skipped} behalten (Warteschlange)` : ''}`);
  emit('jobs-changed');
  loadSlices(); loadStorage();
}

async function clearHistory() {
  if (!(await dialog('Druck-Verlauf und Verbrauchsstatistik leeren?', { okText: 'Leeren' }))) return;
  await api('stats/history', { method: 'DELETE' });
  toast('Verlauf geleert');
  loadStats();
}

/** „Nochmal drucken“ nach einem Fehldruck: Der alte Slice enthält den Vorschlag nicht, das würde den Fehler wiederholen. */
async function printAgain(id, bad) {
  const s = bad && suggest(bad.problem, bad.used);
  if (s?.text) {
    const a = await dialog(`Beim letzten Mal: „${PROBLEMS[bad.problem].l}“.\nIn diesem Slice steckt der Vorschlag noch nicht: ${s.text}.`, { okText: 'Neu slicen', extraText: 'Unverändert drucken' });
    if (!a) return;
    if (a !== 'extra') return void $('#bottomnav [data-view=prepare]').click();
  }
  emit('print-again', id);
}

export async function loadStats() {
  loadStorage();
  loadSlices();
  try {
    const s = await api('stats');
    hist = s.history;
    $('#st-sum').textContent = `${s.prints} ${s.prints === 1 ? 'Druck' : 'Drucke'}${s.failed ? `, ${s.failed} abgebrochen` : ''}`;
    $('#st-boxes').innerHTML = `<div><span>Filament</span><b>${s.grams < 1000 ? `${String(Math.round(s.grams * 10) / 10).replace('.', ',')} g` : `${(s.grams / 1000).toFixed(2).replace('.', ',')} kg`}</b></div>` +
      `<div><span>Kosten</span><b>${euro(s.cost)}</b></div><div><span>Drucke</span><b>${s.prints}</b></div>` +
      (s.kwh != null ? `<div><span>Strom</span><b>${s.kwh.toFixed(1).replace('.', ',')} kWh</b></div><div><span>Stromkosten</span><b>${euro(s.kwh_cost || 0)}</b></div>` : '');
    $('#st-fil').innerHTML = s.per_filament.map(f => `<div class="item"><span class="grow">${escH(f.name)}</span><b>${String(f.grams).replace('.', ',')} g</b></div>`).join('');
    const newest = s.history.find(h => ['fertig', 'abgebrochen'].includes(h.result) && h.job)?.id;
    $('#st-hist').innerHTML = s.history.map(h => {
      const info = [new Date(h.started * 1000).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' }), h.result, h.source === 'am Drucker gestartet' ? h.source : '', `${h.result === 'abgebrochen' && h.part != null ? 'etwa ' : ''}${((h.grams || []).reduce((a, b) => a + b, 0) * (h.part ?? 1)).toFixed(1).replace('.', ',')} g`,
        h.cost ? euro(h.cost * (h.part ?? 1)) : '', h.kwh != null ? `⚡ ${h.kwh.toFixed(2).replace('.', ',')} kWh` : ''].filter(Boolean).join(' · ');
      return `<div class="item"><span class="grow"><b class="wrap-name">${escH(h.name)}</b><br><small class="muted">${info}</small>${h.id === newest ? rateHtml(h) : h.rating ? rateHtml(h, true) : ''}</span>`
        + `${h.again && h.result !== 'druckt' ? `<button class="ghost small-btn" data-again="${escH(h.job)}">↻ Nochmal</button>` : ''}</div>`;
    }).join('') || '<div class="muted">Noch keine Drucke</div>';
  } catch (_) { /* ignore */ }
}

// ---------------------------------------------------------------- Kalibrierung
let cal = null;
let calKind = null;
// Kurzerklärung + Testparameter je Test (leer lassen = Standardwert; Grenzen prüft der Server)
const CAL_INFO = {
  temp: { t: 'Turm aus Segmenten, jedes mit anderer Düsentemperatur. Das sauberste Segment (glatt, wenig Fäden) wählen.',
    p: [['start', 'Start °C', 'Filament-Max'], ['end', 'Ende °C', 'Filament-Min'], ['step', 'Schritt °C', '5']] },
  flow: { t: 'Sieben Plättchen mit −15 … +15 % Fluss. Das mit der glattesten Oberseite wählen.', p: [] },
  pa: { t: 'Hohler Turm, Pressure Advance steigt je mm. Höhe mit den saubersten Ecken messen. Nur Klipper-Firmware (CC, Moonraker).',
    p: [['start', 'Start', '0'], ['end', 'Ende', '0.08']] },
  retract: { t: 'Zwei Säulen, Rückzugslänge steigt alle 4 mm. Ab welchem Abschnitt keine Fäden mehr sind? Wirkt nicht bei Firmware-Rückzug (G10/G11).',
    p: [['start', 'Start mm', '0.2'], ['step', 'Schritt mm', '0.2']] },
  maxflow: { t: 'Vase mit steigendem Volumenstrom. Höhe messen, ab der die Wand rau/löchrig wird; im Alltag ~10 % darunter bleiben.',
    p: [['start', 'Start mm³/s', '5'], ['end', 'Ende mm³/s', '30']] },
};

function showCalInfo(kind) {
  calKind = kind;
  const i = CAL_INFO[kind];
  $('#cal-info').textContent = i.t;
  $('#cal-info').classList.remove('hidden');
  const box = $('#cal-params');
  box.innerHTML = i.p.map(([k, l, d]) => `<label class="small">${l}<input data-cp="${k}" type="number" step="any" placeholder="${d}" style="width:6.5em"></label>`).join('');
  box.classList.toggle('hidden', !i.p.length);
  $('#cal-result').classList.add('hidden');
  $('#cal-body').textContent = 'Werte bei Bedarf ändern (leer = Standard), dann „Testmodell erzeugen“.';
  $('#cal-go').classList.remove('hidden');
}

export function openCalib() {
  $('#cal-fil').textContent = S.state.filament;
  $('#modal-calib').classList.remove('hidden');
}

async function startCalib(kind) {
  const params = {};
  $$('#cal-params input').forEach(i => { if (i.value !== '') params[i.dataset.cp] = i.value; });
  $('#cal-result').classList.add('hidden');
  $('#cal-body').textContent = 'Erzeuge Testmodell und slice …';
  try {
    cal = await api(`calib/${kind}`, { method: 'POST', json: { machine: S.state.machine, process: S.state.process, filament: S.state.filament, bed_type: S.state.bed_type, params } });
    let j = cal.job;
    while (!['fertig', 'fehler'].includes(j.status)) {
      await new Promise(r => setTimeout(r, 1000));
      j = await api('jobs/' + cal.job.id);
    }
    if (j.status === 'fehler') throw new Error(j.error);
    cal.jobDone = j;
    $('#cal-body').textContent = `Fertig gesliced – ${(j.result.stats || {})['estimated printing time (normal mode)'] || ''}`;
    $('#cal-legend').innerHTML = cal.legend.map(l => `<div class="item"><span class="grow">${escH(l)}</span></div>`).join('');
    $('#cal-ask').textContent = cal.ask;
    const sel = $('#cal-choice'), h = $('#cal-height');
    if (cal.apply.formula) { sel.classList.add('hidden'); h.classList.remove('hidden'); }
    else {
      h.classList.add('hidden'); sel.classList.remove('hidden');
      sel.innerHTML = cal.apply.values.map((v, i) => `<option value="${escH(v)}">${escH(cal.legend[i] || v)} → ${escH(v)}</option>`).join('');
    }
    $('#cal-result').classList.remove('hidden');
  } catch (e) { $('#cal-body').textContent = 'Fehler: ' + e.message; }
}

export async function calibAction(act) {
  if (act === 'cal-close') return $('#modal-calib').classList.add('hidden');
  if (act === 'cal-go') return calKind && startCalib(calKind);
  if (!cal) return;
  if (act === 'cal-print') {
    if (!(await confirmPlateEmpty())) return;
    try {
      await api(`printer/send/${cal.job.id}`, { method: 'POST', json: { start: true, plate_checked: true } });
      toast('Testdruck gestartet');
    } catch (e) { toast(e.message, true); }
  } else if (act === 'cal-queue') addToQueue([cal.job.id]);
  else if (act === 'cal-preview') { $('#modal-calib').classList.add('hidden'); emit('show-job', cal.job.id); }
  else if (act === 'cal-apply') {
    let value;
    if (cal.apply.formula) {
      const h = parseFloat($('#cal-height').value);
      if (isNaN(h)) return toast('Höhe in mm eingeben', true);
      value = +(cal.apply.formula.start + cal.apply.formula.step * h).toFixed(4);
    } else value = $('#cal-choice').value;
    try {
      const base = { filament: S.state.filament, key: cal.apply.key, value };
      const d = await api('calib-apply', { method: 'POST', json: { ...base, dry: true } });
      if (!confirm(`${cal.apply.key}\nAlt: ${d.old ?? '(nicht gesetzt)'}  →  Neu: ${value}\nProfil: „${d.name}“` +
        (d.backup ? '\nVorher wird eine Sicherung „… (vor Kalibrierung)“ angelegt.' : '\nDas Systemprofil bleibt unverändert.') + '\n\nÜbernehmen?')) return;
      const r = await api('calib-apply', { method: 'POST', json: base });
      toast(`Gespeichert: ${cal.apply.key} ${r.old ?? '–'} → ${value} in „${r.name}“` + (r.backup ? ` (Sicherung: ${r.backup})` : ''));
      emit('select-preset', { type: 'filament', name: r.name, reload: true, stay: true });
    } catch (e) { toast(e.message, true); }
  }
}

export async function jobsAction(act) {
  if (act === 'mc-cancel') closeCheck(false);
  else if (act === 'mc-go') closeCheck(true);
  else if (act === 'mc-spool') spoolAction('sp-edit', { dataset: { id: shortSpool() } });
  else if (act === 'mc-reload') loadSnapshot();
  else if (act === 'mc-soak-go') {
    try {
      const r = await api('printer/preheat', { method: 'POST', json: { preset: 'asa_abs', minutes: Number($('#mc-soak-min').value) } });
      $('#mc-soak-go').textContent = `✔ Heizt vor (${r.minutes} min)`;
    } catch (e) { toast(e.message, true); }
  }
  else if (act === 'q-next') startNext();
  else if (act === 'q-cleared') api('queue/cleared', { method: 'POST', json: {} }).then(refreshQueue).catch(e => toast(e.message, true));
  else if (act === 'q-fl-ok') api('queue/first-layer-seen', { method: 'POST', json: {} }).then(refreshQueue).catch(e => toast(e.message, true));
  else if (act === 'q-fl-off') {
    await saveState({ first_layer: false });
    $('#opt-first-layer').checked = false;
    for (const id of ['#first-layer', '#dev-badge']) $(id).classList.add('hidden');
    await api('queue/first-layer-seen', { method: 'POST', json: {} });
    toast('Keine Meldung mehr nach der ersten Schicht. Wieder an: Aufträge → Meldung & Kamera-Prüfung');
  }
  else if (act === 'q-refresh') { refreshQueue(); loadStats(); }
  else if (act === 'sto-clean') cleanStorage(false);
  else if (act === 'sl-clear') clearSlices();
  else if (act === 'st-clear') clearHistory();
  else if (act === 'sto-clean-all') cleanStorage(true);
  else if (act === 'q-notify-test') {
    toast('Foto wird aufgenommen …');
    const r = await api('notify/test', { method: 'POST' }).catch(e => toast(e.message, true));
    if (r) toast(r.photo ? 'Test-Meldung mit Foto gesendet' : 'Gesendet, aber ohne Foto (kein Kamerabild)', !r.photo);
  }
  else if (act === 'q-reference') {
    try { await api('printer/reference', { method: 'POST', json: {} }); toast('Bild der leeren Platte gespeichert'); } catch (e) { toast(e.message, true); }
  }
}
