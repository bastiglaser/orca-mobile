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
    user: edit.user || '', api_key: '', password: '', name: edit.name, hasSecret: edit.has_secret, sign_dir: edit.sign_dir || '', firstRun }
    : { step: 'vendor', firstRun, type: '', host: '', api_key: '', user: '', password: '', sign_dir: '', name: '' };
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
    ${t !== 'none' ? '<div class="row"><button data-test>Verbindung testen</button></div><div id="wz-test" class="note"></div>' : ''}
    <button class="primary" data-ok>${w.edit ? 'Speichern' : 'Fertig'}</button>`);
  bindHeader(box, () => { w.step = 'printer'; render(); });
  const read = () => {
    w.name = $('#wz-name').value.trim();
    w.host = $('#wz-host')?.value.trim() ?? '';
    w.api_key = $('#wz-key')?.value ?? '';
    w.user = $('#wz-user')?.value.trim() ?? '';
    w.password = $('#wz-pw')?.value ?? '';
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
  box.querySelector('[data-ok]').onclick = async () => {
    read();
    if (!w.name) return toast('Bitte einen Namen eingeben', true);
    if (f.includes('host') && !w.host) return toast('Bitte die Adresse eingeben', true);
    if (t === 'bambu' && !w.user) return toast('Bitte die Seriennummer eingeben', true);
    const id = w.edit || w.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'drucker';
    const entry = { id, name: w.name, type: t, host: w.host, user: w.user, api_key: w.api_key, password: w.password, vendor: w.vendor, machine: w.machine, sign_dir: w.sign_dir || '' };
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
