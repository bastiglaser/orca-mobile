// Drucker: Wechseln zwischen mehreren Druckern und Einrichtungsassistent (Hersteller → Drucker → Verbindung)
import { $, api, S, saveState, toast, dialog } from './core.js';

const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const POPULAR = ['Elegoo', 'BBL', 'Prusa', 'Creality', 'Voron', 'Anycubic', 'Qidi', 'Sovol', 'Flashforge', 'Snapmaker', 'Artillery', 'Custom'];
let w = null;      // Zustand des Assistenten
let types = null;  // Anbindungsarten vom Server

function modal(html) {
  const m = $('#modal-printer');
  m.querySelector('.modal-box').innerHTML = html;
  m.classList.remove('hidden');
  return m.querySelector('.modal-box');
}
function close() { $('#modal-printer').classList.add('hidden'); w = null; }

export const activePrinter = () => (S.state.printer_list || []).find(p => p.id === S.state.active_printer) || null;

// ---------------------------------------------------------------- Drucker wechseln
export function openSwitcher() {
  const list = S.state.printer_list || [];
  const box = modal(`
    <div class="row space"><b>Drucker</b><button class="ghost" data-x>✕</button></div>
    <div class="list">${list.map(p => `
      <div class="item ${p.id === S.state.active_printer ? 'on' : ''}" data-id="${esc(p.id)}">
        <span class="grow"><b>${esc(p.name)}</b><br><small class="muted">${esc(p.machine || p.vendor || '')} · ${esc((types?.[p.type]?.name || p.type).split(' (')[0])}${p.source === 'ha' ? ' · aus HA-Konfiguration' : ''}</small></span>
        ${p.id === S.state.active_printer ? '<span class="pill on">aktiv</span>' : '<button data-use>Wählen</button>'}
        ${p.source === 'ha' ? '' : '<button class="ghost" data-edit>✎</button><button class="ghost danger" data-del>🗑</button>'}
      </div>`).join('') || '<div class="muted">Noch kein Drucker eingerichtet.</div>'}</div>
    <button class="primary" data-add>＋ Drucker hinzufügen</button>
    <div class="note">Drucker lassen sich auch in Home Assistant unter <i>Einstellungen → Apps → Orca Server → Konfiguration → Drucker</i> eintragen. Jeder Drucker hat seine eigene Warteschlange und Plattenprüfung.</div>`);
  box.querySelector('[data-x]').onclick = close;
  box.querySelector('[data-add]').onclick = () => startWizard();
  box.querySelectorAll('.item').forEach(el => {
    const id = el.dataset.id;
    el.querySelector('[data-use]')?.addEventListener('click', async () => {
      await saveState({ active_printer: id });
      location.reload();
    });
    el.querySelector('[data-edit]')?.addEventListener('click', () => startWizard(list.find(p => p.id === id)));
    el.querySelector('[data-del]')?.addEventListener('click', async () => {
      if (!(await dialog(`Drucker „${list.find(p => p.id === id).name}“ entfernen? Profile und Aufträge bleiben erhalten.`, { okText: 'Entfernen' }))) return;
      await saveState({ printers: (S.state.printers || []).filter(p => p.id !== id) });
      location.reload();
    });
  });
}

// ---------------------------------------------------------------- Assistent
export async function startWizard(edit = null, firstRun = false) {
  types = types || await api('printer/types');
  w = edit ? { step: 'conn', edit: edit.id, vendor: edit.vendor, machine: edit.machine, type: edit.type, host: edit.host || '',
    user: edit.user || '', api_key: '', password: '', name: edit.name, hasSecret: edit.has_secret, sign_dir: edit.sign_dir || '',
    region: edit.region || 'global', cloud_user: edit.cloud_user || '', firstRun }
    : { step: 'vendor', firstRun, type: '', host: '', api_key: '', user: '', password: '', sign_dir: '', region: 'global', cloud_user: '', name: '' };
  render();
}

function header(title, back) {
  return `<div class="row space"><span>${back ? '<button class="ghost" data-back>‹</button>' : ''}<b>${title}</b></span>
    ${w.firstRun ? '<button class="ghost small" data-skip>Später</button>' : '<button class="ghost" data-x>✕</button>'}</div>`;
}

function bindHeader(box, back) {
  box.querySelector('[data-x]')?.addEventListener('click', close);
  box.querySelector('[data-back]')?.addEventListener('click', back);
  box.querySelector('[data-skip]')?.addEventListener('click', async () => {
    await saveState({ setup_done: true });
    close();
  });
}

async function render() {
  if (w.step === 'vendor') return renderVendor();
  if (w.step === 'printer') return renderPrinter();
  return renderConn();
}

async function renderVendor() {
  const box = modal(`${header(w.firstRun ? 'Willkommen! Welchen Drucker hast du?' : 'Hersteller wählen')}
    ${w.firstRun ? '<div class="note">Schritt 1 von 3 – wähle den Hersteller. Alle Druckerprofile kommen direkt aus OrcaSlicer.</div>' : ''}
    <input id="wz-q" type="search" placeholder="Hersteller suchen …">
    <div id="wz-list" class="list"><div class="muted">Lade …</div></div>`);
  bindHeader(box);
  const { vendors } = await api('setup/vendors');
  const draw = () => {
    const q = $('#wz-q').value.trim().toLowerCase();
    const pop = vendors.filter(v => POPULAR.includes(v.id)).sort((a, b) => POPULAR.indexOf(a.id) - POPULAR.indexOf(b.id));
    const rest = vendors.filter(v => !POPULAR.includes(v.id));
    const items = q ? vendors.filter(v => v.name.toLowerCase().includes(q) || v.id.toLowerCase().includes(q)) : [...pop, ...rest];
    $('#wz-list').innerHTML = items.map((v, i) => `${!q && i === pop.length ? '<div class="muted small" style="margin-top:8px">Weitere Hersteller</div>' : ''}
      <div class="item tap" data-v="${esc(v.id)}"><span class="grow">${esc(v.name)}</span><small class="muted">${v.models} Modelle</small><span>›</span></div>`).join('');
    $('#wz-list').querySelectorAll('[data-v]').forEach(el => el.onclick = () => { w.vendor = el.dataset.v; w.step = 'printer'; render(); });
  };
  $('#wz-q').oninput = draw;
  draw();
}

async function renderPrinter() {
  const box = modal(`${header('Drucker wählen', true)}
    ${w.firstRun ? '<div class="note">Schritt 2 von 3 – Modell und Düsengröße.</div>' : ''}
    <input id="wz-q" type="search" placeholder="Modell suchen …">
    <div id="wz-list" class="list"><div class="muted">Lade …</div></div>`);
  bindHeader(box, () => { w.step = 'vendor'; render(); });
  const printers = await api(`setup/printers/${encodeURIComponent(w.vendor)}`);
  const models = {};
  for (const p of printers) (models[p.model] = models[p.model] || []).push(p);
  const draw = () => {
    const q = $('#wz-q').value.trim().toLowerCase();
    $('#wz-list').innerHTML = Object.entries(models).filter(([m]) => !q || m.toLowerCase().includes(q)).map(([m, list]) => `
      <div class="item" style="flex-wrap:wrap"><span class="grow"><b>${esc(m)}</b></span>
        <span class="row wrap" style="margin:0;gap:6px">${list.map(p => `<button class="${p.name === w.machine ? 'primary' : ''}" data-m="${esc(p.name)}">${p.nozzle ? esc(p.nozzle) + ' mm' : 'wählen'}</button>`).join('')}</span></div>`).join('') ||
      '<div class="muted">Kein Modell gefunden.</div>';
    $('#wz-list').querySelectorAll('[data-m]').forEach(b => b.onclick = () => {
      w.machine = b.dataset.m;
      const p = printers.find(x => x.name === w.machine);
      w.name = w.name || p.model;
      w.type = w.type || guessType(w.vendor, p.model);
      w.step = 'conn';
      render();
    });
  };
  $('#wz-q').oninput = draw;
  draw();
}

function guessType(vendor, model) {
  if (vendor === 'Elegoo' && /centauri/i.test(model)) return 'sdcp';
  if (vendor === 'Prusa') return 'prusalink';
  if (vendor === 'BBL') return 'bambu';
  if (['Voron', 'Creality', 'Qidi', 'Sovol', 'Elegoo', 'Ratrig', 'Vzbot', 'Snapmaker', 'Anycubic', 'Artillery', 'FLSun'].includes(vendor)) return 'moonraker';
  return 'octoprint';
}

function renderConn() {
  const t = types[w.type] ? w.type : 'none';
  const f = types[t].fields;
  const hostHint = { sdcp: 'IP-Adresse, z. B. 192.168.1.50', moonraker: 'IP oder Adresse, z. B. 192.168.1.60 (Port 7125 wird ergänzt)', octoprint: 'z. B. http://octopi.local', prusalink: 'IP-Adresse des Druckers', bambu: 'IP-Adresse, z. B. 192.168.1.70' }[t] || '';
  const box = modal(`${header(w.edit ? 'Drucker bearbeiten' : 'Verbindung', !w.edit)}
    ${w.firstRun ? '<div class="note">Schritt 3 von 3 – wie erreicht Orca Mobile den Drucker?</div>' : ''}
    <div class="note">Profil: <b>${esc(w.machine || '–')}</b></div>
    <label>Name<input id="wz-name" value="${esc(w.name)}" placeholder="z. B. Werkstatt-Drucker"></label>
    <label>Verbindung<select id="wz-type">${Object.entries(types).map(([k, v]) => `<option value="${k}" ${k === t ? 'selected' : ''}>${esc(v.name)}</option>`).join('')}</select></label>
    ${t === 'bambu' ? '<div class="note warn">Bambu im LAN-Modus ist neu und noch nicht am echten Drucker getestet. Am Drucker unter Einstellungen → WLAN/Netzwerk „Nur LAN“ und (bei neuer Firmware) „Entwicklermodus“ einschalten. Dort stehen auch IP und Zugangscode. Anleitung: Handbuch → Bambu Lab.</div>' : ''}
    ${f.includes('host') ? `<label>Adresse<input id="wz-host" value="${esc(w.host)}" placeholder="${hostHint}" autocapitalize="off"></label>` : ''}
    ${t === 'sdcp' ? '<div class="row"><button class="ghost" data-disc>🔍 Im Netzwerk suchen</button></div><div id="wz-found" class="list"></div>' : ''}
    ${f.includes('api_key') ? `<label>API-Schlüssel${t === 'moonraker' ? ' (nur falls in Moonraker aktiviert)' : ''}<input id="wz-key" type="password" placeholder="${w.hasSecret ? 'gespeichert – leer lassen zum Behalten' : ''}" autocomplete="off"></label>` : ''}
    ${t === 'bambu' ? `<div class="row"><label>Seriennummer<input id="wz-user" value="${esc(w.user)}" placeholder="z. B. 01P00A…" autocapitalize="characters"></label><label>Zugangscode<input id="wz-pw" type="password" placeholder="${w.hasSecret ? 'gespeichert' : '8 Zeichen, am Drucker-Display'}" autocomplete="off"></label></div>` : ''}
    ${t === 'bambu' ? `<details${w.sign_dir ? ' open' : ''}><summary class="muted small">Drucken ohne Entwicklermodus (optional)</summary>
      <label>Signatur-Ordner<input id="wz-signdir" value="${esc(w.sign_dir)}" placeholder="/share/orca_mobile/bambu" autocapitalize="off"></label>
      <div class="row"><button type="button" class="ghost small" data-signdefault>Standardordner verwenden</button></div>
      <div class="note small">Ordner mit <b>slicer_key.pem</b> und <b>slicer_cert.pem</b>. Das Add-on legt den Ordner <b>/share/orca_mobile/bambu</b> schon an (mit Lies-mich) – lege die Dateien einfach dort hinein und tippe oben auf „Standardordner verwenden". Muss unter <b>/share</b> oder <b>/media</b> liegen, <b>nicht /config</b>. Leer lassen, wenn der Entwicklermodus am Drucker an ist. Nach dem Speichern zeigen die Drucker-Details, ob die Zertifikate gefunden wurden. Anleitung: Handbuch → Bambu Lab.</div></details>` : ''}
    ${f.includes('user') && t !== 'bambu' ? `<div class="row"><label>Benutzer<input id="wz-user" value="${esc(w.user || 'maker')}" autocapitalize="off"></label><label>Passwort<input id="wz-pw" type="password" placeholder="${w.hasSecret ? 'gespeichert' : 'am Drucker unter Einstellungen → Netzwerk'}"></label></div>` : ''}
    ${t === 'bambu_cloud' ? `<div class="note">Druck über dein <b>Bambu-Konto</b> – der Drucker bleibt im normalen Cloud-Modus, <b>kein Entwicklermodus</b>, die Companion-App läuft weiter. Orca speichert nur einen Zugangs-Token (wie ein Passwort). Anleitung: Handbuch → Bambu Lab.</div>
      ${(w._authed || w.cloud_user) ? `<div class="note ok">Angemeldet ✔ ${w.user ? '· Drucker: <b>' + esc(w.user) + '</b>' : '– bitte unten einen Drucker wählen'}</div>
      <div class="row"><button type="button" class="ghost small" data-cloudreset>Anderes Konto / neu anmelden</button></div>` : `
      <label>Bambu-Konto (E-Mail)<input id="wz-cemail" value="${esc(w.cemail || '')}" type="email" autocapitalize="off" autocomplete="username"></label>
      <label>Passwort<input id="wz-cpw" type="password" autocomplete="current-password"></label>
      <label>Region<select id="wz-region"><option value="global" ${w.region !== 'china' ? 'selected' : ''}>Europa / USA</option><option value="china" ${w.region === 'china' ? 'selected' : ''}>China</option></select></label>
      <div class="row"><button type="button" class="ghost" data-cloudlogin>Anmelden</button></div>
      <div id="wz-codebox" class="${w._codeStep ? '' : 'hidden'}"><label>Code aus der E-Mail<input id="wz-ccode" inputmode="numeric" autocomplete="one-time-code" placeholder="6-stelliger Code"></label><div class="row"><button type="button" class="ghost" data-cloudcode>Code bestätigen</button><button type="button" class="ghost small" data-cloudresend>Code erneut senden</button></div></div>`}
      <div id="wz-cloudmsg" class="note"></div>
      <div id="wz-cloudsel" class="list"></div>` : ''}
    ${t !== 'none' && t !== 'bambu_cloud' ? '<div class="row"><button data-test>Verbindung testen</button></div><div id="wz-test" class="note"></div>' : ''}
    <button class="primary" data-ok>${w.edit ? 'Speichern' : 'Fertig'}</button>`);
  bindHeader(box, () => { w.step = 'printer'; render(); });
  const read = () => {
    w.name = $('#wz-name').value.trim();
    w.host = $('#wz-host')?.value.trim() ?? '';
    w.api_key = $('#wz-key')?.value ?? '';
    // Bei Cloud-Konto gibt es KEIN Benutzer-Eingabefeld – w.user kommt aus der Geräteauswahl.
    // Nur überschreiben, wenn das Feld existiert (sonst würde die Drucker-Auswahl geleert).
    const uEl = $('#wz-user'); if (uEl) w.user = uEl.value.trim();
    // Cloud-Konto hat KEIN Passwort-Feld – der Token kommt aus der Anmeldung (applyCloud).
    // Nur überschreiben, wenn das Feld existiert, sonst würde der gespeicherte Token geleert.
    const pwEl = $('#wz-pw'); if (pwEl) w.password = pwEl.value;
    if ($('#wz-signdir')) w.sign_dir = $('#wz-signdir').value.trim();
  };
  $('#wz-type').onchange = e => { read(); w.type = e.target.value; renderConn(); };
  box.querySelector('[data-signdefault]')?.addEventListener('click', () => {
    const el = $('#wz-signdir');
    if (el) { el.value = '/share/orca_mobile/bambu'; w.sign_dir = el.value; }
  });
  box.querySelector('[data-disc]')?.addEventListener('click', async () => {
    $('#wz-found').innerHTML = '<div class="muted">Suche …</div>';
    const list = await api('printer/discover').catch(() => []);
    $('#wz-found').innerHTML = list.map(p => `<div class="item"><span class="grow">${esc(p.name || 'Drucker')} – ${esc(p.ip)}</span><button data-ip="${esc(p.ip)}">Übernehmen</button></div>`).join('') ||
      '<div class="muted">Nichts gefunden – IP bitte eintragen.</div>';
    $('#wz-found').querySelectorAll('[data-ip]').forEach(b => b.onclick = () => { $('#wz-host').value = b.dataset.ip; });
  });
  box.querySelector('[data-test]')?.addEventListener('click', async () => {
    read();
    $('#wz-test').textContent = 'Teste …';
    const r = await api('printer/test', { method: 'POST', json: { type: t, host: w.host, api_key: w.api_key, user: w.user, password: w.password } }).catch(e => ({ ok: false, text: e.message }));
    $('#wz-test').className = 'note ' + (r.ok ? 'ok' : 'err');
    $('#wz-test').textContent = r.text;
  });
  const cloudMsg = (txt, cls = '') => { const el = $('#wz-cloudmsg'); if (el) { el.className = 'note ' + cls; el.textContent = txt; } };
  const renderCloudDevices = devs => {
    const b2 = $('#wz-cloudsel'); if (!b2) return;
    if (!(w._authed || w.cloud_user)) { b2.innerHTML = ''; return; }
    if (!devs || !devs.length) {
      // Gespeicherter Drucker, der gerade nur bearbeitet wird (nicht frisch angemeldet): nicht alarmieren.
      if (!w._authed && w.user) {
        b2.innerHTML = `<div class="note">Gespeicherter Drucker: <b>${esc(w.user)}</b>. Zum Wechseln „Anderes Konto / neu anmelden".</div>`;
        return;
      }
      const why = w._devicesErr ? `<br><small class="muted">Grund: ${esc(w._devicesErr)}</small>` : '';
      b2.innerHTML = `<div class="note warn">Im Konto wurde kein Drucker gefunden. Ist der Drucker in der Bambu-App demselben Konto hinzugefügt?${why}</div>`;
      return;
    }
    const head = `<div class="muted small" style="margin-top:8px">Drucker im Konto wählen (${devs.length}):</div>`;
    b2.innerHTML = head + devs.map(d => {
      const sel = w.user === d.dev_id;
      return `<div class="item${sel ? ' sel' : ''}"><span class="grow">${sel ? '● ' : '○ '}<b>${esc(d.name || d.dev_id)}</b> ${d.online ? '· online' : '· offline'}<br><small class="muted">${esc(d.dev_id)}${d.model ? ' · ' + esc(d.model) : ''}</small></span><button type="button" data-dev="${esc(d.dev_id)}" data-dname="${esc(d.name || '')}">${sel ? 'Gewählt ✔' : 'Wählen'}</button></div>`;
    }).join('');
    b2.querySelectorAll('[data-dev]').forEach(bt => bt.onclick = () => { w.user = bt.dataset.dev; if (!w.name) w.name = bt.dataset.dname || ('Bambu ' + bt.dataset.dev); renderConn(); });
  };
  const applyCloud = r => {
    if (!r.token) return cloudMsg('Anmeldung fehlgeschlagen (kein Zugang erhalten). Bitte erneut versuchen.', 'err');
    w.password = r.token; w.cloud_user = r.username || ''; w.region = r.region || w.region; w.hasSecret = true;
    w._authed = true; w._codeStep = false; w._devices = r.devices || []; w._devicesErr = r.devices_error || '';
    // Beim Umstellen eines bestehenden Druckers auf Cloud keine alte Seriennummer „vorwählen" –
    // der Nutzer soll den Drucker bewusst aus der Kontoliste wählen.
    if (w.user && !w._devices.some(d => d.dev_id === w.user)) w.user = '';
    cloudMsg('Angemeldet ✔ – bitte unten den Drucker wählen.', 'ok');
    renderConn();
  };
  let busy = false;
  box.querySelector('[data-cloudlogin]')?.addEventListener('click', async () => {
    if (busy) return; busy = true;
    try {
      w.cemail = $('#wz-cemail').value.trim(); const pw = $('#wz-cpw').value; w.region = $('#wz-region').value;
      if (!w.cemail || !pw) return cloudMsg('Bitte E-Mail und Passwort eingeben.', 'err');
      cloudMsg('Melde an …');
      const r = await api('bambu-cloud/login', { method: 'POST', json: { email: w.cemail, password: pw, region: w.region } });
      if (r.status === 'code_required') { w._codeStep = true; $('#wz-codebox').classList.remove('hidden'); cloudMsg('Code per E-Mail verschickt – bitte eingeben (kann 1–2 Min. dauern).'); }
      else applyCloud(r);
    } catch (e) { cloudMsg(e.message, 'err'); } finally { busy = false; }
  });
  box.querySelector('[data-cloudcode]')?.addEventListener('click', async () => {
    if (busy) return; busy = true;
    try {
      const code = $('#wz-ccode').value.trim(); if (!code) return cloudMsg('Bitte den Code eingeben.', 'err');
      cloudMsg('Prüfe Code …');
      applyCloud(await api('bambu-cloud/code', { method: 'POST', json: { email: w.cemail, code, region: w.region } }));
    } catch (e) { cloudMsg(e.message, 'err'); } finally { busy = false; }
  });
  box.querySelector('[data-cloudresend]')?.addEventListener('click', async () => {
    if (busy) return; busy = true;
    try { await api('bambu-cloud/resend', { method: 'POST', json: { email: w.cemail, region: w.region } }); cloudMsg('Neuer Code verschickt.'); }
    catch (e) { cloudMsg(e.message, 'err'); } finally { busy = false; }
  });
  box.querySelector('[data-cloudreset]')?.addEventListener('click', () => { w.cloud_user = ''; w.password = ''; w.user = ''; w.hasSecret = false; w._authed = false; w._codeStep = false; w._devices = []; renderConn(); });
  if (t === 'bambu_cloud' && (w._authed || w.cloud_user)) renderCloudDevices(w._devices || []);
  box.querySelector('[data-ok]').onclick = async () => {
    read();
    if (!w.name) return toast('Bitte einen Namen eingeben', true);
    if (f.includes('host') && !w.host) return toast('Bitte die Adresse eingeben', true);
    if (t === 'bambu' && !w.user) return toast('Bitte die Seriennummer eingeben', true);
    if (t === 'bambu_cloud' && !(w.hasSecret || w.password)) return cloudMsg('Bitte erst am Bambu-Konto anmelden.', 'err');
    if (t === 'bambu_cloud' && !w.user) return cloudMsg('Bitte oben einen Drucker aus dem Konto wählen.', 'err');
    const base = w.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'drucker';
    let id = w.edit || base;
    // „Drucker Ä“ und „Drucker Ö“ ergeben dieselbe Kennung – ein neuer Drucker darf keinen anders benannten ersetzen
    for (let n = 2; !w.edit && (S.state.printers || []).some(p => p.id === id && p.name !== w.name); n++) id = `${base}-${n}`;
    const entry = { id, name: w.name, type: t, host: w.host, user: w.user, api_key: w.api_key, password: w.password, vendor: w.vendor, machine: w.machine, sign_dir: w.sign_dir || '', region: w.region || 'global', cloud_user: w.cloud_user || '' };
    const others = (S.state.printers || []).filter(p => p.id !== id);
    const vendors = [...new Set([...(S.state.vendors || []), w.vendor].filter(Boolean))];
    const patch = { printers: [...others, entry], vendors, setup_done: true };
    if (!w.edit) patch.active_printer = id;  // der Server übernimmt beim Wechsel das Druckerprofil
    const wasMachine = activePrinter()?.machine;
    await saveState(patch);
    if (w.edit && id === S.state.active_printer && w.machine && w.machine !== wasMachine)
      await saveState({ machine: w.machine, process: '', filament: '', slots: [] });
    toast('Gespeichert');
    location.reload();
  };
}
