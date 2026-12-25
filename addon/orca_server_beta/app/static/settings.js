// Einstellungen: alle Orca-Optionen (Seiten/Gruppen 1:1 aus dem Orca-Quellcode), mobil aufbereitet
import { esc, $, $$, api, enc, S, toast, dialog, emit, label, saveState } from './core.js';
import { QUICK, quickBase, quickBaseName, quickCustom, quickOverrides, quickSet, seamOverrides, quickState, saveQuickCustom } from './quick.js';
import { baseValues, plainName } from './slicecard.js';

const VEC = new Set(['bools', 'ints', 'floats', 'percents', 'floatsorpercents', 'strings', 'floatsornil']);
// Orcas eigene Stufe „Einfach“ lässt sogar Schichthöhe und Füllung weg. Das hier gehört für Einsteiger dazu:
const BASIC = new Set(`layer_height initial_layer_print_height seam_position ironing_type wall_loops top_shell_layers bottom_shell_layers sparse_infill_density
  sparse_infill_pattern initial_layer_speed outer_wall_speed inner_wall_speed sparse_infill_speed enable_support support_type support_on_build_plate_only
  support_threshold_angle support_top_z_distance brim_type brim_width enable_prime_tower print_sequence spiral_mode elefant_foot_compensation
  filament_type filament_vendor filament_diameter filament_density filament_cost filament_flow_ratio nozzle_temperature_initial_layer nozzle_temperature
  textured_plate_temp textured_plate_temp_initial_layer hot_plate_temp hot_plate_temp_initial_layer cool_plate_temp eng_plate_temp filament_max_volumetric_speed
  fan_min_speed fan_max_speed nozzle_diameter printable_height`.split(/\s+/));
const rank = (k, m) => (BASIC.has(k) ? 0 : MODE_RANK[m.mode || 'advanced']);
const MODE_RANK = { simple: 0, advanced: 1, expert: 2, develop: 3 };
let type = 'process';
let page = 0;
let detail = null;   // {name, system, inherits, values, own}
let live = null;     // aktive Schnellwahl: Werte, die beim Slicen wirklich gelten (Basisprofil der Vorlage + Vorlage)
let parent = null;   // aufgelöste Werte des Elternprofils (für „geändert“-Markierung)
const openGroups = new Set();
let focus = null;    // {keys: Set, title} – aus den Hilfe-Tipps: nur diese Einstellungen zeigen
let qmode = null;    // Schnellvorlage, die gerade angepasst wird ('quality' | 'speed' | 'strong'), sonst null
let qEdits = {};     // eigene Werte dieser Vorlage (Arbeitskopie bis „Speichern“)
let qMachine = null; // Druckerprofil, zu dem qEdits gehört
// Änderungen landen im Vorlagen-Modus in qEdits, sonst in den normalen Profil-Änderungen
const ed = () => (qmode ? qEdits : S.edits[type]);
const qDirty = () => qmode && JSON.stringify(qEdits) !== JSON.stringify(quickCustom(qmode));

/** Schnellvorlage für das aktuelle Druckerprofil anpassen (aus „Vorbereiten“ oder über die Profilauswahl). */
export async function editQuick(mode) {
  if (!(await confirmDiscard())) return;
  type = 'process'; page = 0; focus = null;
  $$('#set-type button').forEach(x => x.classList.toggle('on', x.dataset.type === 'process'));
  qmode = QUICK[mode] ? mode : null;
  qEdits = qmode ? quickCustom(qmode) : {};
  qMachine = S.state.machine;
  await loadPresetList();
}

/** Hilfe-Tipp: genau diese Einstellungen zeigen (Seitenwechsel/Suche hebt den Filter wieder auf). */
export async function focusKeys(t, keys, title) {
  focus = { keys: new Set(keys), title };
  $('#set-search').value = '';
  await openSettings(t);
  render();
  $('#view-settings').scrollTop = 0;
}

export function initSettings() {
  $$('#set-type button').forEach(b => b.addEventListener('click', async () => {
    if (qmode && !(await confirmDiscard())) return;   // Änderungen je Reiter bleiben, nur eine offene Vorlage fragt nach
    type = b.dataset.type; page = 0; focus = null; qmode = null;
    $$('#set-type button').forEach(x => x.classList.toggle('on', x === b));
    await loadPresetList();
  }));
  $('#set-preset').addEventListener('change', async e => {
    const v = e.target.value;
    if (!(await confirmDiscard())) { e.target.value = qmode ? 'quick:' + qmode : detail.name; return; }
    if (v.startsWith('quick:')) return editQuick(v.slice(6));
    if (qmode) { qmode = null; if (v === S.state[type]) return loadPresetList(); }
    emit('select-preset', { type, name: v });
  });
  $('#set-search').addEventListener('input', () => { focus = null; render(); });
  // Einsteiger sehen zuerst nur das Wichtigste. Wer schon eigene Profile hat, behält „Erweitert“; die Wahl bleibt gemerkt.
  let mode = null;
  try { mode = localStorage.getItem('om_set_mode'); } catch (_) { /* ohne Speicher */ }
  setMode(mode in MODE_RANK ? mode : null);
  $('#set-mode').addEventListener('change', e => { setMode(e.target.value); render(); });
}

export async function openSettings(t) {
  if (t && t !== type) {
    type = t; page = 0; qmode = null;
    $$('#set-type button').forEach(x => x.classList.toggle('on', x.dataset.type === t));
  }
  await loadPresetList();
}

async function confirmDiscard() {
  if (qmode) {
    if (!qDirty()) return true;
    const ok = await dialog('Ungespeicherte Änderungen an der Vorlage verwerfen?', { okText: 'Verwerfen' });
    if (ok) qEdits = quickCustom(qmode);
    return !!ok;
  }
  if (!Object.keys(S.edits[type]).length) return true;
  const ok = await dialog('Ungespeicherte Änderungen verwerfen?', { okText: 'Verwerfen' });
  if (ok) { S.edits[type] = {}; emit('edits-changed'); }
  return !!ok;
}

export async function loadPresetList() {
  const list = S.presets[type];
  const cur = S.state[type];
  const sys = list.filter(p => p.system), usr = list.filter(p => !p.system);
  $('#set-preset').innerHTML =
    (usr.length ? `<optgroup label="Eigene">${usr.map(p => `<option>${esc(p.name)}</option>`).join('')}</optgroup>` : '') +
    `<optgroup label="System">${sys.map(p => `<option>${esc(p.name)}</option>`).join('')}</optgroup>` +
    (type === 'process' && list.length ? `<optgroup label="⚡ Schnellvorlagen anpassen">${Object.entries(QUICK).map(([k, q]) =>
      `<option value="quick:${k}">⚡ ${q.label}${Object.keys(quickCustom(k)).length ? ' ✎' : ''}</option>`).join('')}</optgroup>` : '');
  if (qmode && type === 'process' && list.length) {
    $('#set-preset').value = 'quick:' + qmode;
    if (qMachine !== S.state.machine) { qEdits = quickCustom(qmode); qMachine = S.state.machine; } // Drucker gewechselt
    return loadQuickDetail();
  }
  qmode = null;
  if (cur) $('#set-preset').value = cur;
  if (!list.length) {
    detail = null;
    $('#set-pages').innerHTML = '';
    $('#set-groups').innerHTML = '<div class="sheet note err">Keine passenden Profile für den gewählten Drucker gefunden. Bitte unter „Vorbereiten“ das Druckerprofil prüfen.</div>';
    return;
  }
  await loadDetail($('#set-preset').value);
}

// Vorlage = Basisprofil + feste Vorlagenwerte („Standard“); eigene Werte kommen als Änderungen obendrauf
let loadSeq = 0; // nur die zuletzt angestoßene Ladung darf anzeigen (Profil und Vorlage können sich überholen)
async function loadQuickDetail() {
  const seq = ++loadSeq, mode = qmode, base = quickBaseName(mode);
  let bv = {};
  try { bv = (await api(`presets/process/${enc(base)}`)).values; } catch (_) { bv = {}; }
  if (seq !== loadSeq || qmode !== mode) return;
  detail = { name: base, system: true, values: { ...bv, ...quickSet(qmode) }, quick: true };
  live = null;
  parent = bv; // Markierung „geändert“: was die Vorlage gegenüber dem Basisprofil ändert
  render();
}

async function loadDetail(name) {
  if (!name) return;
  const seq = ++loadSeq;
  const d = await api(`presets/${type}/${enc(name)}`);
  let par = null;
  if (!d.system && d.inherits) {
    try { par = (await api(`presets/${type}/${enc(d.inherits)}`)).values; } catch (_) { par = null; }
  }
  const lv = type === 'process' && quickState().mode !== 'profile' ? { ...await baseValues('process', quickBase()), ...seamOverrides(), ...quickOverrides() }
    : type === 'process' ? { ...seamOverrides(), ...quickOverrides() } : null;
  if (seq !== loadSeq || qmode) return;
  detail = d; parent = par; live = lv;
  render();
}

const layout = () => S.meta.layouts[type === 'machine' ? 'printer' : type];
const curVal = key => {
  if (key in ed()) return ed()[key];
  return refVal(key);
};
// Wert ohne eigene Änderung: Schnellwahl (falls aktiv) vor Profil
const refVal = key => {
  if (live && live[key] !== undefined) return live[key];
  if (detail.values[key] !== undefined) return detail.values[key];
  const m = S.meta.options[key] || {};
  if (m.nullable) return 'nil';
  return m.default; // nicht im Profil gesetzt -> Orca-Standardwert
};

const QUICK_NAMES = { quality: 'Max. Qualität', speed: 'Max. Speed', strong: 'Stabil' };

// Hinweis, wenn in „Vorbereiten“ eine Schnellwahl aktiv ist: dann gilt deren Basisprofil, Prozess-Änderungen hier werden nicht benutzt
function renderQuickNote() {
  const el = $('#set-quick-note');
  if (!el) return;
  if (qmode) {
    el.classList.remove('hidden');
    el.textContent = `⚡ Vorlage „${QUICK[qmode].label}“ nur für „${S.state.machine}“ anpassen (Basis: ${quickBaseName(qmode)}). ` +
      'Gilt, wenn in „Vorbereiten“ diese Schnellwahl aktiv ist. „Standard“ = Werte wie ausgeliefert.';
    return;
  }
  const m = (S.state.quick || {}).mode;
  const on = type === 'process' && QUICK_NAMES[m];
  el.classList.toggle('hidden', !on);
  if (on) {
    el.textContent = `⚡ „${QUICK_NAMES[m]}“ ist aktiv und hier schon eingerechnet (Basis: ${quickBase()}). Deine Änderungen haben Vorrang. `;
    const b = Object.assign(document.createElement('button'), { className: 'linkish', textContent: `${QUICK_NAMES[m]} selbst anpassen` });
    b.onclick = () => { const sel = $('#set-preset'); sel.value = 'quick:' + m; sel.dispatchEvent(new Event('change')); };
    el.append(b);
  }
}

let modeSet = false;
function setMode(m) {
  if (m) { modeSet = true; try { localStorage.setItem('om_set_mode', m); } catch (_) { /* egal */ } }
  $('#set-mode').value = m || (Object.values(S.presets || {}).flat().some(p => p && p.system === false) ? 'advanced' : 'simple');
}

const SYNONYMS = { 'bügeln': 'ironing', 'infill': 'füllung', 'retraction': 'retract', 'volumenstrom': 'volumetric', 'z-hop': 'z_hop', 'z hop': 'z_hop', 'zhop': 'z_hop' };   // geläufige Wörter, die im Namen nicht vorkommen

function render() {
  if (!modeSet) setMode(null);
  if (!detail) return;
  renderQuickNote();
  const typed = $('#set-search').value.trim().toLowerCase(), q = SYNONYMS[typed] || typed;
  const mode = MODE_RANK[$('#set-mode').value];
  const pages = layout();
  const tabs = $('#set-pages');
  tabs.innerHTML = pages.map((p, i) => `<button data-i="${i}" class="${i === page && !q && !focus ? 'on' : ''}">${p.title_de}</button>`).join('');
  tabs.querySelectorAll('button').forEach(b => b.onclick = () => { page = +b.dataset.i; focus = null; $('#set-search').value = ''; render(); $('#view-settings').scrollTop = 0; });
  const act = tabs.querySelector('.on');
  if (act) tabs.scrollLeft = act.offsetLeft - (tabs.clientWidth - act.offsetWidth) / 2;
  const box = $('#set-groups');
  box.classList.toggle('simple', mode === 0);   // „Einfach“ ohne Orcas interne Namen
  box.innerHTML = '';
  if (focus) {
    const ban = document.createElement('div');
    ban.className = 'note ok focus-note';
    ban.innerHTML = '<div></div><button class="ghost small-btn">Alle Einstellungen</button>';
    ban.firstChild.textContent = focus.title;
    ban.querySelector('button').onclick = () => { focus = null; render(); };
    box.appendChild(ban);
  }
  const shown = q || focus ? pages : [pages[page]];
  let count = 0, more = 0;
  for (const p of shown) {
    for (const g of p.groups) {
      const opts = g.options.filter(o => {
        const m = S.meta.options[o.key];
        if (!m) return false;
        if (focus) return focus.keys.has(o.key);
        if (!q && rank(o.key, m) > mode) { if (rank(o.key, m) === mode + 1) more++; return false; }
        if (q) {
          const hay = `${o.key} ${plainName(o.key)} ${label(m, o.key)} ${m.label || ''} ${o.line_de || ''} ${m.tooltip_de || ''}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });
      if (!opts.length) continue;
      count += opts.length;
      const gid = `${type}/${p.title}/${g.title}`;
      const el = document.createElement('div');
      el.className = 'group' + (q || focus || openGroups.has(gid) || openGroups.size === 0 ? '' : ' closed');
      el.innerHTML = `<h3><span>${q || focus ? p.title_de + ' › ' : ''}${g.title_de}</span><span>${opts.length}</span></h3><div class="opts"></div>`;
      el.querySelector('h3').onclick = () => {
        el.classList.toggle('closed');
        el.classList.contains('closed') ? openGroups.delete(gid) : openGroups.add(gid);
      };
      const optsEl = el.querySelector('.opts');
      let lastLine = null;
      for (const o of opts) {
        if (o.line && o.line !== lastLine) {
          const h = document.createElement('div');
          h.className = 'opt full';
          h.innerHTML = `<div class="lbl muted" style="font-size:12.5px">${o.line_de || o.line}</div>`;
          optsEl.append(h);
        }
        lastLine = o.line || null;
        optsEl.append(renderOpt(o.key));
      }
      box.append(el);
    }
  }
  if (more) {   // nichts verschwindet: Die nächste Stufe ist einen Tipp entfernt
    const b = Object.assign(document.createElement('button'), { className: 'ghost wide-btn', textContent: more === 1 ? '＋ 1 weitere Einstellung zeigen' : `＋ ${more} weitere Einstellungen zeigen` });
    b.onclick = () => { setMode(Object.keys(MODE_RANK).find(k => MODE_RANK[k] === mode + 1)); render(); };
    box.append(b);
  }
  const has = (t, hit) => t !== type && (S.meta.layouts[t === 'machine' ? 'printer' : t] || []).some(p => p.groups.some(g => g.options.some(o => S.meta.options[o.key] && hit(o.key, label(S.meta.options[o.key], o.key)))));
  const kinds = Object.entries({ process: 'Prozess', filament: 'Filament', machine: 'Drucker' });
  const exact = q ? kinds.filter(([t]) => has(t, k => k === q)) : [];
  const others = exact.length || !q ? exact : kinds.filter(([t]) => has(t, (k, l) => `${k} ${plainName(k)} ${l}`.toLowerCase().includes(q)));
  const links = others.map(([t, l]) => `„${l}“ <button class="linkish" data-go="${t}">Dort suchen</button>`).join(' oder ');
  if (count && links) box.insertAdjacentHTML('beforeend', `<div class="sheet small">Weitere Treffer unter ${links}</div>`);
  if (!count && !more) {
    // Hier stehen nur Druckprofile. Wer nach Meldungen sucht, kommt mit einem Tipp zum richtigen Schalter.
    const notes = /meld|nachricht|kamera|erste schicht/i.test($('#set-search').value);
    // Die Suche gilt für den gewählten Reiter: Steht es in einem anderen, dorthin führen
    box.innerHTML = links ? `<div class="sheet">Das steht unter ${links}</div>` : notes ? '<div class="sheet">Meldungen und Kamera stellst du unter „Aufträge“ ein. <button class="linkish" data-act="go-notes">Dorthin</button></div>'
      : '<div class="sheet muted">Keine Einstellungen gefunden. Vielleicht heißt sie anders: 💡 zeigt, welche Einstellung wofür gut ist.</div>';
  }
  box.querySelectorAll('[data-go]').forEach(b => b.addEventListener('click', () => $(`#set-type [data-type=${b.dataset.go}]`).click()));
  if (openGroups.size === 0) box.querySelectorAll('.group').forEach((g, i) => { if (i > 1 && !q) g.classList.add('closed'); });
  updateSavebar();
}

const isVec = m => VEC.has(m.type);
const first = v => (Array.isArray(v) ? v[0] : v);

function renderOpt(key) {
  const m = S.meta.options[key];
  const v = curVal(key);
  const el = document.createElement('div');
  const ref = parent ? parent[key] : undefined;
  const changed = parent && JSON.stringify(detail.values[key]) !== JSON.stringify(ref);
  const edited = key in ed();
  const full = m.multiline || m.full_width || m.type === 'points';
  el.className = 'opt' + (full ? ' full' : '') + (changed ? ' changed' : '') + (edited ? ' edited' : '');
  const lbl = document.createElement('div');
  lbl.className = 'lbl';
  lbl.innerHTML = `<span class="t">${label(m, key)}<span class="k">${key}</span></span>`;
  if (m.tooltip_de || m.tooltip) {
    const info = document.createElement('button');
    info.className = 'info'; info.textContent = 'i';
    info.onclick = () => showTip(`${label(m, key)}\n\n${m.tooltip_de || m.tooltip}`);
    lbl.append(info);
  }
  if (edited || changed) {
    const rs = document.createElement('button');
    rs.className = 'reset'; rs.title = edited ? 'Änderung zurücknehmen' : 'Auf Elternprofil zurücksetzen';
    rs.textContent = '↺';
    rs.onclick = () => {
      if (edited) delete ed()[key];
      else ed()[key] = ref;
      if (!qmode) emit('edits-changed'); el.replaceWith(renderOpt(key)); updateSavebar();
    };
    lbl.append(rs);
  }
  el.append(lbl);
  const val = document.createElement('div');
  val.className = 'val';
  val.append(editor(key, m, v));
  if (m.sidetext && !['bool', 'bools'].includes(m.type)) {
    const u = document.createElement('span'); u.className = 'unit';
    u.textContent = (m.sidetext_de || m.sidetext).replace(' or ', ' oder ');
    val.append(u);
  }
  el.append(val);
  return el;
}

function setVal(key, m, raw, old) {
  let nv;
  if (isVec(m)) {
    const arr = Array.isArray(old) ? [...old] : [old ?? ''];
    if (!arr.length) arr.push('');
    arr[0] = raw;
    nv = arr;
  } else nv = raw;
  const base = live && live[key] !== undefined ? live[key] : detail.values[key];
  if (base !== undefined && JSON.stringify(nv) === JSON.stringify(base)) delete ed()[key];
  else ed()[key] = nv;
  if (!qmode) emit('edits-changed');
  updateSavebar();
}

function editor(key, m, v) {
  const one = isVec(m) ? first(v) : v;
  const commit = raw => { setVal(key, m, raw, v); const opt = el.closest('.opt'); if (opt) opt.replaceWith(renderOpt(key)); };
  let el;
  if (m.nullable && (m.type === 'bool' || m.type === 'bools')) { // Überschreibung: leer = Wert vom Drucker
    el = document.createElement('select');
    el.innerHTML = '<option value="nil">Drucker-Wert</option><option value="1">An</option><option value="0">Aus</option>';
    el.value = one === '1' || one === '0' ? one : 'nil';
    el.addEventListener('change', () => commit(el.value));
    return el;
  }
  if (m.type === 'bool' || m.type === 'bools') {
    el = document.createElement('label');
    el.className = 'switch';
    const on = one === '1' || one === 1 || one === true || one === 'true';
    el.innerHTML = `<input type="checkbox" ${on ? 'checked' : ''}><span></span>`;
    el.querySelector('input').addEventListener('change', e => commit(e.target.checked ? '1' : '0'));
    return el;
  }
  if (m.enum_values && m.enum_values.length && !m.multiline) {
    el = document.createElement('select');
    const vals = [...m.enum_values];
    const labels = [...(m.enum_labels_de || m.enum_labels || vals)];
    if (m.nullable && !vals.includes('nil')) { vals.unshift('nil'); labels.unshift('Drucker-Wert'); }
    if (one != null && !vals.includes(String(one))) { vals.push(String(one)); labels.push(String(one)); }
    el.innerHTML = vals.map((x, i) => `<option value="${esc(x)}">${esc(labels[i] || x)}</option>`).join('');
    el.value = one ?? '';
    el.addEventListener('change', () => commit(el.value));
    return el;
  }
  if (m.multiline || (m.type === 'string' && (m.full_width || String(one || '').includes('\n')))) {
    el = document.createElement('textarea');
    el.value = one ?? '';
    el.rows = Math.min(16, Math.max(4, String(one || '').split('\n').length + 1));
    el.spellcheck = false;
    el.addEventListener('change', () => commit(el.value));
    return el;
  }
  if (m.type === 'points' || m.type === 'point' || m.type === 'point3') {
    el = document.createElement('input');
    el.value = Array.isArray(v) ? v.join(', ') : (v ?? '');
    el.placeholder = 'z. B. 0x0, 256x0, 256x256, 0x256';
    el.addEventListener('change', () => {
      const parts = el.value.split(',').map(s => s.trim()).filter(Boolean);
      const nv = m.type === 'points' ? parts : parts.join(',');
      if (JSON.stringify(nv) === JSON.stringify(detail.values[key])) delete ed()[key]; else ed()[key] = nv;
      if (!qmode) emit('edits-changed'); el.closest('.opt').replaceWith(renderOpt(key)); updateSavebar();
    });
    return el;
  }
  el = document.createElement('input');
  const numeric = ['int', 'ints', 'float', 'floats'].includes(m.type);
  el.type = numeric ? 'number' : 'text';
  if (numeric) {
    el.step = m.type.startsWith('int') ? '1' : 'any';
    el.inputMode = 'decimal';
    if (m.min != null) el.min = m.min;
    if (m.max != null) el.max = m.max;
  } else if (m.type.includes('percent')) el.inputMode = 'decimal';
  const pct = m.type === 'percent' || m.type === 'percents';
  el.value = pct ? String(one ?? '').replace(/%$/, '') : one ?? '';  // „%“ steht schon als Einheit daneben
  const shown = el.value;
  if (m.nullable) {
    if (one === 'nil' || one == null) el.value = '';
    el.placeholder = 'Drucker-Wert';
  }
  el.addEventListener('change', () => {
    let x = el.value.trim().replace(',', '.');
    if (m.nullable && x === '') return commit('nil');
    const bad = badNumber(m, x);
    if (bad) { toast(`${label(m, key)}: ${bad}`, true); el.value = one === 'nil' ? '' : shown; return; }
    if (pct && !x.endsWith('%')) x += '%';
    commit(x);
  });
  return el;
}

/** Tippfehler abfangen („abc“, „15%55%“, außerhalb der Orca-Grenzen): Text zum Anzeigen oder ''. */
export function badNumber(m, x) {
  if (!/^(int|ints|float|floats|floatsornil|percent|percents|floatorpercent|floatsorpercents)$/.test(m.type)) return '';
  if (!/^-?(\d+\.?\d*|\.\d+)%?$/.test(x)) return 'Bitte eine Zahl eingeben. Der alte Wert bleibt.';
  const isPct = x.endsWith('%');
  if (isPct && !/percent/.test(m.type)) return 'Bitte ohne % eingeben. Der alte Wert bleibt.';
  if (isPct && /orpercent/.test(m.type)) return '';
  const n = parseFloat(x);
  if (m.min != null && n < m.min) return `Mindestens ${m.min}. Der alte Wert bleibt.`;
  if (m.max != null && n > m.max) return `Höchstens ${m.max}. Der alte Wert bleibt.`;
  return '';
}

function showTip(text) {
  const t = $('#tooltip');
  t.textContent = text;
  t.classList.remove('hidden');
  const close = () => { t.classList.add('hidden'); document.removeEventListener('pointerdown', close, true); };
  setTimeout(() => document.addEventListener('pointerdown', close, true), 50);
}

function updateSavebar() {
  const del = $('[data-act=set-delete]');
  $('[data-act=set-discard]').disabled = false;
  if (qmode) {
    const n = Object.keys(qEdits).length;
    $('#set-dirty').textContent = (qDirty() ? 'Ungespeichert · ' : '') + (n ? `${n === 1 ? '1 eigener Wert' : n + ' eigene Werte'}` : 'Standard der Vorlage');
    del.textContent = 'Standard';
    del.title = 'Alle eigenen Werte dieser Vorlage verwerfen';
    del.classList.toggle('hidden', !Object.keys(quickCustom(qmode)).length && !n);
    return;
  }
  del.textContent = 'Löschen'; del.title = '';
  const n = Object.keys(S.edits[type]).length;
  $('#set-dirty').textContent = n ? `${n} ungespeicherte Änderung${n > 1 ? 'en' : ''} (gilt schon fürs Slicen)` : (detail?.system ? 'Systemprofil' : 'Eigenes Profil');
  $('[data-act=set-delete]').classList.toggle('hidden', !detail || detail.system);
  $('[data-act=set-discard]').disabled = !n;
}

async function quickAction(act) {
  const lbl = QUICK[qmode].label;
  if (act === 'set-discard') qEdits = quickCustom(qmode);
  else if (act === 'set-save') {
    try { await saveQuickCustom(qmode, qEdits); toast(`Vorlage „${lbl}“ für dieses Druckerprofil gespeichert`); } catch (e) { return toast(e.message, true); }
  } else if (act === 'set-delete') {
    if (!(await dialog(`Alle eigenen Werte der Vorlage „${lbl}“ für „${S.state.machine}“ verwerfen und Standard verwenden?`, { okText: 'Standard' }))) return;
    try { await saveQuickCustom(qmode, {}); qEdits = {}; toast('Standard wiederhergestellt'); } catch (e) { return toast(e.message, true); }
  }
  emit('quick-changed');
  await loadPresetList();
}

async function saveWithQuick(over, qm) {
  const base = quickBase();
  const name = await dialog(`${qm ? `„${qm.label}“` : 'Die Auswahl aus „Vorbereiten“'} mit deinen Änderungen als eigenes Profil speichern unter:`, { input: `${qm ? qm.label : base} - Eigene`, okText: 'Speichern' });
  if (!name) return;
  try {
    const b = await api(`presets/process/${enc(base)}`);
    await api(`presets/process/${enc(name)}`, { method: 'PUT', json: { inherits: b.system ? base : (b.inherits || ''), values: { ...b.values, ...seamOverrides(), ...over, ...S.edits.process }, machine: S.state.machine } });
    S.edits.process = {}; S.dropped = null;
    await saveState({ quick: { mode: 'profile', supports: 'profile', brim: 'profile', ironing: false } });
    toast(`Gespeichert. „${name}“ gilt jetzt.`);
    emit('select-preset', { type: 'process', name, reload: true });
    emit('quick-changed');
  } catch (e) { toast(e.message, true); }
}

export async function settingsAction(act) {
  if (qmode) return quickAction(act);
  if (act === 'set-discard') {
    S.edits[type] = {};
    emit('edits-changed');
    render();
  } else if (act === 'set-save') {
    // Gilt gerade eine Schnellwahl, gehört sie mit ins Profil: sonst wäre nach dem Speichern wieder die Schnellwahl stärker als der eigene Wert
    const over = type === 'process' ? quickOverrides() : {}, qm = QUICK[quickState().mode];
    if (type === 'process' && (qm || Object.keys(S.edits.process).some(k => k in over))) return saveWithQuick(over, qm);
    const suggested = detail.system ? `${detail.name} - Eigene` : detail.name;
    const name = await dialog(detail.system ? 'Systemprofile sind schreibgeschützt. Als eigenes Profil speichern unter:' : 'Profil speichern als:', { input: suggested, okText: 'Speichern' });
    if (!name) return;
    const inherits = detail.system ? detail.name : (name === detail.name ? detail.inherits : (detail.inherits || ''));
    const seam = type === 'process' && Object.keys(S.edits.process).some(k => /^(seam_|scarf_)/.test(k));   // Naht selbst geändert: ganz ins Profil, dann gilt sie von dort
    const values = { ...detail.values, ...(seam ? seamOverrides() : {}), ...S.edits[type] };
    try {
      await api(`presets/${type}/${enc(name)}`, { method: 'PUT', json: { inherits, values, machine: type === 'machine' ? null : S.state.machine } });
      S.edits[type] = {};
      toast(`Gespeichert. „${name}“ gilt jetzt.`);
      emit('select-preset', { type, name, reload: true });
    } catch (e) { toast(e.message, true); }
  } else if (act === 'set-delete') {
    if (!(await dialog(`Eigenes Profil „${detail.name}“ löschen?`, { okText: 'Löschen' }))) return;
    try {
      await api(`presets/${type}/${enc(detail.name)}`, { method: 'DELETE' });
      S.edits[type] = {};
      emit('select-preset', { type, name: detail.inherits || '', reload: true });
    } catch (e) { toast(e.message, true); }
  }
}
