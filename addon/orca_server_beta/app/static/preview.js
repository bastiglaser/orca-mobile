// Vorschau: G-Code-Linien je Schicht und Linientyp (Farben wie in OrcaSlicer)
import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';
import { esc, $, $$, api, enc, S, fmtTime, toast, emit, dialog, onDemand, disposeGroup } from './core.js';
import { confirmPlateEmpty, addToQueue } from './jobs.js';
import { forecast } from './energy.js';

const TYPE_DE = {
  'Outer wall': 'Außenwand', 'Inner wall': 'Innenwand', 'Overhang wall': 'Überhangwand', 'Sparse infill': 'Füllung',
  'Internal solid infill': 'Innere massive Füllung', 'Top surface': 'Obere Fläche', 'Bottom surface': 'Untere Fläche',
  'Bridge': 'Brücke', 'Internal Bridge': 'Innere Brücke', 'Gap infill': 'Lückenfüllung', 'Skirt': 'Skirt', 'Brim': 'Brim',
  'Support': 'Stützen', 'Support interface': 'Stützschnittstelle', 'Support transition': 'Stützübergang',
  'Prime tower': 'Reinigungsturm', 'Ironing': 'Glätten', 'Custom': 'Sonstiges', 'Travel': 'Leerfahrt',
};
const COLORS = ['#ff7d38', '#ffe74d', '#3050ff', '#b03029', '#9654cc', '#ff4b4b', '#66e070', '#4d80ba', '#6a9fd0',
  '#ffffff', '#00876e', '#00a88a', '#30d050', '#108a10', '#205020', '#b3b3b3', '#ff8c69', '#7a7a7a', '#3355ff'];

let renderer, scene, camera, controls, group;
let redraw = () => {};  // nach jeder sichtbaren Änderung aufrufen (gezeichnet wird nur bei Bedarf)
let wanted = null;      // {id, result}: gewählter Slice, dessen Linien noch nicht geladen sind
let data = null; // {layerZ, perType:[{lines, starts}], nl}
let hidden = new Set();
let mode = 'type';
let raw = null; // zuletzt geladene Vorschau (für Moduswechsel)
let jobs = [];
let head = null;  // Markierung der Düse beim Bewegungsregler

// Zahlen-Modi wie in Orca: Einheit, Nachkommastellen, Wert je Linienstück
const NUMERIC = {
  speed: { label: 'Geschwindigkeit', unit: 'mm/s', dec: 0 },
  flow: { label: 'Volumenstrom', unit: 'mm³/s', dec: 1 },
  width: { label: 'Linienbreite', unit: 'mm', dec: 2 },
  lh: { label: 'Schichthöhe', unit: 'mm', dec: 2 },
  fan: { label: 'Lüfter', unit: '%', dec: 0 },
  temp: { label: 'Temperatur', unit: '°C', dec: 0 },
  layertime: { label: 'Schichtzeit', unit: 's', dec: 0 },
};
const BINS = 12;
const binColor = i => `hsl(${240 - (i / (BINS - 1)) * 240}, 82%, ${i > BINS * 0.6 ? 55 : 52}%)`;

/** mm³/s: Eine Bahn hat runde Seiten (Querschnitt wie in Orca), dazu kommt das Flussverhältnis des Filaments */
const flowOf = (e, i) => e.speed[i] * e.height[i] * Math.max(0, e.width[i] - e.height[i] * (1 - Math.PI / 4)) * (raw.result.filaments?.[raw.tools[i]]?.flow || 1);

function numericValues(m) {
  const { nseg, nl, starts, segs, ext } = raw;
  const v = new Float32Array(nseg);
  if (m === 'layertime') {
    for (let l = 0; l < nl; l++) {
      const a = starts[l], b = l + 1 < nl ? starts[l + 1] : nseg;
      let t = 0;
      for (let i = a; i < b; i++) { const sp = ext.speed[i]; if (sp > 0) t += Math.hypot(segs[i * 5 + 2] - segs[i * 5], segs[i * 5 + 3] - segs[i * 5 + 1]) / sp; }
      for (let i = a; i < b; i++) v[i] = t;
    }
  } else if (m === 'flow') {
    for (let i = 0; i < nseg; i++) v[i] = flowOf(ext, i);
  } else {
    const src = { speed: ext.speed, width: ext.width, lh: ext.height, fan: ext.fan, temp: ext.temp }[m];
    v.set(src);
  }
  return v;
}

function rangeOf(v) {
  // 1.–99. Perzentil, damit einzelne Ausreißer die Skala nicht verderben
  const s = v.filter(x => x > 0).sort();  // Float32Array sortiert nach Zahlen – viel schneller als ein normales Array
  if (!s.length) return [0, 1];
  let lo = s[Math.floor(s.length * 0.01)], hi = s[Math.min(s.length - 1, Math.floor(s.length * 0.99))];
  if (hi - lo < 1e-6) hi = lo + 1e-6;
  return [lo, hi];
}

export function initPreview() {
  const canvas = $('#preview-canvas');
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  scene = new THREE.Scene();
  scene.background = new THREE.Color(0x1b1e21);
  camera = new THREE.PerspectiveCamera(40, 1, 0.5, 5000);
  camera.up.set(0, 0, 1);
  controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true;
  controls.screenSpacePanning = true;
  redraw = onDemand(canvas, controls, () => renderer.render(scene, camera));
  group = new THREE.Group();
  scene.add(group);
  const g = [];
  for (let x = 0; x <= 256; x += 10) g.push(x, 0, 0, x, 256, 0);
  for (let y = 0; y <= 256; y += 10) g.push(0, y, 0, 256, y, 0);
  const gg = new THREE.BufferGeometry();
  gg.setAttribute('position', new THREE.Float32BufferAttribute(g, 3));
  scene.add(new THREE.LineSegments(gg, new THREE.LineBasicMaterial({ color: 0x3a4148 })));
  view('iso');
  new ResizeObserver(() => {
    const el = canvas.parentElement;
    if (!el.clientWidth) return;
    renderer.setSize(el.clientWidth, el.clientHeight, false);
    camera.aspect = el.clientWidth / el.clientHeight;
    camera.updateProjectionMatrix();
    renderer.render(scene, camera);  // sofort: setSize leert das Bild (sonst Flackern)
    loadWanted().catch(e => toast('Vorschau: ' + e.message, true));  // Reiter wurde geöffnet
  }).observe(canvas.parentElement);
  $('#layer-max').addEventListener('input', applyRange);
  $('#layer-min').addEventListener('input', applyRange);
  $('#pv-job').addEventListener('change', e => showJob(e.target.value));
  $('#pv-mode').addEventListener('change', e => {
    mode = e.target.value;
    hidden = new Set();
    if (raw) build();
  });
  $('#move-pos').addEventListener('input', applyRange);
  head = new THREE.Mesh(new THREE.SphereGeometry(0.6, 16, 12), new THREE.MeshBasicMaterial({ color: 0xffffff, depthTest: false }));
  head.renderOrder = 999; head.visible = false; scene.add(head);
  $('#opt-leveling').addEventListener('change', e => emit('save-state', { leveling: e.target.checked }));
  $('#opt-timelapse').addEventListener('change', e => emit('save-state', { timelapse: e.target.checked }));
}

export function view(v, z = 20) {
  controls.target.set(128, 128, z / 2);
  if (v === 'top') camera.position.set(128, 127.99, 420);
  else camera.position.set(90, -180, 260);
  controls.update();
}

export async function refreshJobs(selectId) {
  jobs = (await api('jobs')).filter(j => j.status === 'fertig');
  const sel = $('#pv-job');
  sel.innerHTML = jobs.map(j => `<option value="${j.id}">${new Date(j.created * 1000).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' })} – ${esc(j.name)}${j.result && j.result.quick ? ' · ⚡ ' + esc(j.result.quick.split(' · ')[0]) : ''}</option>`).join('');
  if (!jobs.length) {
    S.currentJob = null;
    $('#pv-empty').classList.remove('hidden');
    $('#pv-content').classList.add('hidden');
    return;
  }
  const id = jobs.some(j => j.id === (selectId || S.currentJob)) ? (selectId || S.currentJob) : jobs[0].id;
  sel.value = id;
  await showJob(id);
}

let curKeepout = 0;  // Sperrzonen im gewählten Slice
let curSoak = false; // Filament ist ASA/ABS → im Prüfdialog Vorheizen anbieten

export async function showJob(id) {
  const j = await api('jobs/' + id);
  if (S.currentJob !== id) $('#send-status').textContent = '';
  S.currentJob = id;
  $('#pv-empty').classList.add('hidden');
  $('#pv-content').classList.remove('hidden');
  $('#pv-name').textContent = j.name;
  $('#pv-file').textContent = j.file ? `Datei am Drucker: ${j.file}` : '';
  $('#pv-download').href = `api/jobs/${id}/gcode`;
  S.currentGcode3mf = !!j.result.gcode3mf;
  // Bambu: die Orca-.gcode.3mf (mit Vorschau) statt rohem G-Code anbieten
  const dl = $('#pv-download');
  dl.href = `api/jobs/${id}/${S.currentGcode3mf ? 'gcode3mf' : 'gcode'}`;
  dl.textContent = S.currentGcode3mf ? '⬇️ .gcode.3mf herunterladen' : '⬇️ G-Code herunterladen';
  dl.dataset.file = S.currentGcode3mf ? `${(j.file || 'Orca').replace(/\.gcode$/i, '')}.gcode.3mf` : '';
  const u = j.result.used, ub = $('#pv-used');  // womit gesliced wurde (Slices ab 0.9.2-beta.2)
  ub.classList.toggle('hidden', !u);
  if (u) {
    ub.firstElementChild.innerHTML = '<b>Womit gesliced wurde</b><span class="small muted"></span>';
    ub.querySelector('span').textContent = u.text || `${j.result.process} · unverändert`;
    ub.lastElementChild.textContent = '';
    for (const t of [`Drucker: ${j.result.machine}`, `Prozess: ${j.result.process}`, `Filament: ${(j.result.filaments || []).map(f => f.name).join(', ')}`, ...(j.result.bed_type ? [`Druckplatte: ${[...$('#sel-bed').options].find(o => o.value === j.result.bed_type)?.textContent || j.result.bed_type}`] : []), ...(u.rows || []), ...(u.checks || []).map(c => '⚠ ' + c)])
      ub.lastElementChild.append(Object.assign(document.createElement('div'), { className: 'small', textContent: t }));
  }
  emit('job-shown');
  const cl = u?.checks || [], cb = $('#pv-checks');
  cb.classList.toggle('hidden', !cl.length);
  cb.textContent = cl.length ? `⚠ ${cl[0]}${cl.length > 1 ? ` (+${cl.length - 1} weitere)` : ''} ` : '';
  if (cl.length) cb.append(Object.assign(document.createElement('button'), { className: 'linkish', textContent: 'beheben' }));
  const st = j.result.stats || {};
  const time = st['estimated printing time (normal mode)'] || st['total estimated time'] || st['model printing time'] || '–';
  const grams = st['total filament used [g]'] || st['filament used [g]'] || st['total filament weight [g]'] || '–';
  const mm = String(st['filament used [mm]'] ?? '').split(',').reduce((a, x) => a + parseFloat(x), 0);   // je Filament ein Wert
  const warns = j.result.warnings || [];
  // Sperrzone: Auto-Nivellierung würde die ganze Platte abtasten und das liegende Teil treffen → aus
  curKeepout = (j.result.keepout || []).length;
  curSoak = (j.result.filaments || []).some(f => /\b(ASA|ABS|PC|PA\d*)\b/i.test(f.name || ''));
  const lv = $('#opt-leveling');
  lv.disabled = !!curKeepout;
  if (curKeepout) lv.checked = false; else lv.checked = !!S.state.leveling;
  lv.closest('label').title = curKeepout ? 'Bei Sperrzone aus: die Nivellierung tastet die ganze Platte ab' : '';
  const changed = (u?.rows || []).filter(r => r.includes(' → ')).map(r => r.replace(/: .* → /, ' '));   // „Schichthöhe: 0.2 → 0.16 mm“ kurz
  const edits = changed.length ? `<span style="font-size:11px;display:block">geändert: ${esc(changed.slice(0, 3).join(' · ').replace(/(\d)\.(\d)/g, '$1,$2'))}${changed.length > 3 ? ' …' : ''}</span>` : '';
  $('#pv-stats').innerHTML =
    (warns.length ? `<div class="pv-warn" style="grid-column: span 3"><b>⚠ ${warns.length === 1 ? 'Warnung' : warns.length + ' Warnungen'} beim Slicen</b>${warns.map(w => `<div>${esc(w)}</div>`).join('')}</div>` : '') +
    `<div><span>Druckzeit</span><b>${esc(time)}</b></div>` +
    `<div><span>Filament</span><b>${esc(String(grams).replace(/\./g, ','))} g</b></div>` +
    `<div><span>Länge</span><b>${isNaN(mm) ? '–' : (mm / 1000).toFixed(2).replace('.', ',') + ' m'}</b></div>` +
    `<div><span>Schichten</span><b>${esc(st['total layers count'] || j.result.layers)}</b></div>` +
    `<div><span>Höhe</span><b>${(j.result.max_z || 0).toFixed(2).replace('.', ',')} mm</b></div>` +
    `<div><span>Datei</span><b>${(j.result.size / 1048576).toFixed(1).replace('.', ',')} MB</b></div>` +
    (j.result.quick
      ? `<div style="grid-column: span 3"><span>Schnellwahl</span><b style="color:var(--accent)">⚡ ${esc(j.result.quick)}</b><span style="font-size:11px">Basis: ${esc(j.result.process)}</span>${edits}</div>`
      : `<div style="grid-column: span 3"><span>Profil</span><b style="font-size:12px">${esc(j.result.process)}</b>${edits}</div>`) +
    (j.result.filaments || []).map((f, i) => `<div style="grid-column: span 3;text-align:left"><span><i style="display:inline-block;width:10px;height:10px;border-radius:50%;background:${esc(f.color || '#888')}"></i> Filament ${i + 1}: ${esc(f.name)}</span><b>${j.result.grams ? (j.result.grams[i] || 0).toFixed(2).replace('.', ',') + ' g' : ''}</b></div>`).join('') +
    (j.result.cost != null ? `<div style="grid-column: span 3"><span>Kosten (laut Filamentprofil)</span><b>${j.result.cost.toFixed(2).replace('.', ',')} €</b></div>` : '');
  forecast(time).then(f => {  // Strom-Prognose aus den gemessenen letzten Drucken (Energie & Steckdose)
    if (!f || S.currentJob !== id) return;
    $('#pv-stats').insertAdjacentHTML('beforeend', `<div style="grid-column: span 3"><span>Strom (Prognose aus Ø ${f.avg_w} W der letzten ${f.samples} Drucke)</span><b>ca. ${f.kwh.toFixed(2).replace('.', ',')} kWh${f.cost != null ? ` · ${f.cost.toFixed(2).replace('.', ',')} €` : ''}</b></div>`);
  });
  if (raw && raw.id === id) { wanted = null; return; }  // schon geladen (ein fertiger Slice ändert sich nicht)
  wanted = { id, result: j.result };
  await loadWanted();
}

// Linien erst laden, wenn der Reiter „Vorschau“ sichtbar ist (oft viele MB – bremste sonst schon den Start der Seite)
async function loadWanted() {
  if (!wanted || !$('#preview-canvas').offsetParent) return;
  const w = wanted;
  wanted = null;
  try { await loadPreview(w.id, w.result); } catch (e) { if (!wanted) wanted = w; throw e; }
}

// Gegenstück zu gcode.compact() am Server: Spalten mit Änderungen → Linienstücke
function unpack(buf) {
  const dv = new DataView(buf);
  if (dv.getUint32(0) !== 0x4f4d5032) throw new Error('Vorschau unlesbar'); // „OMP2“
  const nseg = dv.getUint32(4, true), nl = dv.getUint32(8, true), nc = dv.getUint32(12, true);
  let o = 16;
  const take = (T, n) => { const a = new T(buf.slice(o, o + n * T.BYTES_PER_ELEMENT)); o += a.byteLength; return a; };
  const starts = take(Uint32Array, nl), layerZ = take(Float32Array, nl), types = take(Uint8Array, nseg), tools = take(Uint8Array, nseg);
  const b = new Uint8Array(buf);
  const word = (p, i) => b[p + i] | b[p + nseg + i] << 8 | b[p + 2 * nseg + i] << 16 | b[p + 3 * nseg + i] << 24;
  const zz = v => (v >>> 1) ^ -(v & 1);
  const segs = new Float32Array(nseg * 5), w = nseg * 4;
  for (let i = 0, x = 0, y = 0, z = 0, s = 0; i < nseg; i++, s += 5) {
    x += zz(word(o, i)); y += zz(word(o + w, i));
    segs[s] = x / 1000; segs[s + 1] = y / 1000;
    x += zz(word(o + 2 * w, i)); y += zz(word(o + 3 * w, i)); z += zz(word(o + 4 * w, i));
    segs[s + 2] = x / 1000; segs[s + 3] = y / 1000; segs[s + 4] = z / 1000;
  }
  o += 5 * w;
  let ext = null;
  if (nc >= 10) {
    const col = () => {
      const u = new Uint32Array(nseg);
      for (let i = 0, v = 0; i < nseg; i++) u[i] = v = (v + word(o, i)) >>> 0;
      o += w;
      return new Float32Array(u.buffer);
    };
    ext = { speed: col(), width: col(), height: col(), fan: col(), temp: col() };
  }
  return { nseg, nl, starts, layerZ, segs, types, tools, ext };
}

async function loadPreview(id, result) {
  const r = await fetch(`api/jobs/${id}/preview?v=2`);
  if (!r.ok) throw new Error('Vorschau fehlt auf dem Server');
  const buf = await r.arrayBuffer();
  if (S.currentJob !== id) return;  // inzwischen anderer Slice gewählt
  raw = { id, result, ...unpack(buf) };
  $('#pv-mode').querySelectorAll('option').forEach(o => { o.disabled = !raw.ext && !!NUMERIC[o.value]; });
  if (!raw.ext && NUMERIC[mode]) { mode = 'type'; $('#pv-mode').value = 'type'; }
  build();
  view('iso', result.max_z || 20);
}

function build() {
  const { nseg, nl, starts, layerZ, segs, types, tools, result } = raw;
  // Gruppen je Modus: Linientyp / Filament / Höhe
  let key, colors, labels;
  if (mode === 'tool') {
    const fl = result.filaments || [];
    const n = tools.reduce((m, t) => Math.max(m, t + 1), 1);  // kein Math.max(...): bricht bei großen Slices ab
    key = tools;
    colors = Array.from({ length: n }, (_, i) => fl[i]?.color || ['#00a896', '#f0a020', '#4d80ba', '#e5534b'][i % 4]);
    labels = colors.map((_, i) => `Filament ${i + 1}${fl[i] ? ': ' + fl[i].name : ''}`);
  } else if (mode === 'height') {
    const bins = 10;
    key = new Uint8Array(nseg);
    let layer = 0;
    for (let i = 0; i < nseg; i++) {
      while (layer + 1 < nl && starts[layer + 1] <= i) layer++;
      key[i] = Math.min(bins - 1, Math.floor((layer / Math.max(1, nl)) * bins));
    }
    colors = Array.from({ length: bins }, (_, i) => `hsl(${240 - i * 24}, 80%, 55%)`);
    labels = colors.map((_, i) => `${Math.round((i / bins) * 100)}–${Math.round(((i + 1) / bins) * 100)} % Höhe`);
  } else if (NUMERIC[mode] && raw.ext) {
    const vals = numericValues(mode), [lo, hi] = rangeOf(vals), nm = NUMERIC[mode];
    key = new Uint8Array(nseg);
    for (let i = 0; i < nseg; i++) key[i] = Math.max(0, Math.min(BINS - 1, Math.floor((vals[i] - lo) / (hi - lo) * BINS)));
    colors = Array.from({ length: BINS }, (_, i) => binColor(i));
    const fmt = x => x.toLocaleString('de-DE', { maximumFractionDigits: nm.dec, minimumFractionDigits: nm.dec });
    labels = colors.map((_, i) => `${fmt(lo + (hi - lo) * i / BINS)}–${fmt(lo + (hi - lo) * (i + 1) / BINS)} ${nm.unit}`);
    raw.numeric = { vals, nm, fmt };
    $('#pv-scale-min').textContent = `${fmt(lo)} ${nm.unit}`;
    $('#pv-scale-max').textContent = `${fmt(hi)} ${nm.unit}`;
  } else {
    key = types;
    colors = COLORS;
    labels = result.types.map(t => TYPE_DE[t] || t);
  }
  if (!NUMERIC[mode]) raw.numeric = null;
  raw.key = key;
  $('#pv-scale').classList.toggle('hidden', !raw.numeric);
  $('#pv-legend').classList.toggle('hidden', !!raw.numeric);
  const G = colors.length;
  const counts = new Uint32Array(G);
  for (let i = 0; i < nseg; i++) counts[key[i]]++;
  const per = [...counts].map(c => ({ pos: new Float32Array(c * 6), starts: new Uint32Array(nl + 1), n: 0 }));
  let layer = 0;
  for (let i = 0; i < nseg; i++) {
    while (layer < nl && starts[layer] <= i) { for (const t of per) t.starts[layer] = t.n; layer++; }
    const t = per[key[i]], o = t.n * 6, s = i * 5;
    t.pos[o] = segs[s]; t.pos[o + 1] = segs[s + 1]; t.pos[o + 2] = segs[s + 4];
    t.pos[o + 3] = segs[s + 2]; t.pos[o + 4] = segs[s + 3]; t.pos[o + 5] = segs[s + 4];
    t.n++;
  }
  while (layer <= nl) { for (const t of per) t.starts[layer] = t.n; layer++; }
  disposeGroup(group);
  per.forEach((t, i) => {
    if (!t.n) return;
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(t.pos, 3));
    t.line = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: new THREE.Color(colors[i]) }));
    t.line.visible = !hidden.has(i);
    group.add(t.line);
  });
  const keepRange = data && data.nl === nl;
  data = { layerZ, perType: per, nl };
  const mx = $('#layer-max'), mn = $('#layer-min');
  if (!keepRange) {
    mx.max = mn.max = Math.max(0, nl - 1);
    mx.value = nl - 1; mn.value = 0;
  }
  const used = per.map((t, i) => (t.n ? i : -1)).filter(i => i >= 0);
  $('#pv-legend').innerHTML = used.map(i =>
    `<label><input type="checkbox" data-type="${i}" ${hidden.has(i) ? '' : 'checked'}><i style="background:${colors[i]}"></i>${labels[i]}</label>`).join('');
  $('#pv-legend').querySelectorAll('input').forEach(cb => cb.addEventListener('change', () => {
    const i = +cb.dataset.type;
    cb.checked ? hidden.delete(i) : hidden.add(i);
    if (per[i].line) per[i].line.visible = cb.checked;
    redraw();
  }));
  applyRange();
}

function applyRange() {
  if (!data) return;
  redraw();
  let lo = +$('#layer-min').value, hi = +$('#layer-max').value;
  if (lo > hi) { lo = hi; $('#layer-min').value = lo; }
  // Bewegungsregler: Linienstücke der obersten sichtbaren Schicht nacheinander
  const { starts, nseg, key, segs } = raw;
  const la = starts[hi], lb = hi + 1 < data.nl ? starts[hi + 1] : nseg, n = lb - la;
  const mv = $('#move-pos');
  if (+mv.max !== n || mv.dataset.layer !== String(hi)) { mv.max = n; mv.value = n; mv.dataset.layer = hi; }
  const m = Math.min(+mv.value, n);
  // je Farbgruppe: wie viele ihrer Stücke dieser Schicht liegen vor der Reglerposition
  const partial = new Uint32Array(data.perType.length);
  for (let i = la; i < la + m; i++) partial[key[i]]++;
  data.perType.forEach((t, g) => {
    if (!t.line) return;
    const a = t.starts[lo], b = t.starts[hi] + partial[g];
    t.line.geometry.setDrawRange(a * 2, Math.max(0, b - a) * 2);
  });
  const start = data.nl - (parseInt(raw.result.stats?.['total layers count'], 10) || data.nl) === 1 ? 1 : 0;   // Startcode vor der 1. Schicht nicht mitzählen
  $('#layer-label').innerHTML = `${hi + 1 - start || 'Start'}<br>${(data.layerZ[hi] || 0).toFixed(2).replace('.', ',')}`;
  if (m < n && m > 0) {
    const i = la + m - 1, s5 = i * 5;
    head.position.set(segs[s5 + 2], segs[s5 + 3], segs[s5 + 4]);
    head.visible = true;
    const e = raw.ext;
    const typ = TYPE_DE[raw.result.types[raw.types[i]]] || raw.result.types[raw.types[i]];
    const de = (x, d) => x.toLocaleString('de-DE', { minimumFractionDigits: d, maximumFractionDigits: d });
    $('#move-info').textContent = `Bewegung ${m} / ${n} · ${typ}` + (e ? ` · ${Math.round(e.speed[i])} mm/s · Breite ${de(e.width[i], 2)} mm` +
      ` · ${de(flowOf(e, i), 1)} mm³/s · Lüfter ${Math.round(e.fan[i])} % · ${Math.round(e.temp[i])} °C` : '');
  } else {
    head.visible = false;
    $('#move-info').textContent = '';
  }
}

export function queueCurrent() {
  if (!S.currentJob) return toast('Kein Slice-Ergebnis gewählt', true);
  addToQueue([S.currentJob]);
}

// Vor der Platten-Abfrage klären, ob überhaupt ein Drucker da ist
async function hasPrinter() {
  let s;
  try { s = await api('printer/status'); } catch (_) { return true; }  // Netz kurz weg: der Versand meldet es selbst
  if (s.type !== 'none' && s.ip) return true;
  if (await dialog('Es ist noch kein Drucker eingerichtet. Jetzt einrichten?', { okText: 'Drucker einrichten' })) emit('add-printer');
  return false;
}

export async function sendToPrinter(start) {
  if (!S.currentJob) return toast('Kein Slice-Ergebnis gewählt', true);
  $('#send-status').textContent = '';  // Meldung vom vorigen Druck gilt nicht mehr
  if (!(await hasPrinter())) return;
  const ko = !!curKeepout;
  if (start && !(await confirmPlateEmpty(ko ? 'Platte frei bis auf die Sperrzone?' : undefined, { keepout: ko, soak: curSoak, job: S.currentJob }))) return;
  const st = $('#send-status');
  st.className = 'note';
  st.textContent = 'Übertrage an den Drucker …';
  const timer = setInterval(async () => {
    try {
      const s = await api('printer/status');
      if (s.upload && s.upload.job === S.currentJob) st.textContent = `${s.upload.state} – ${Math.round((s.upload.progress || 0) * 100)} %`;
    } catch (_) { /* ignore */ }
  }, 700);
  try {
    await api(`printer/send/${enc(S.currentJob)}`, { method: 'POST', json: { start, plate_checked: start,
      leveling: !ko && $('#opt-leveling').checked, timelapse: $('#opt-timelapse').checked } });
    st.className = 'note ok';
    st.textContent = start ? 'Druck gestartet ✔' : 'Datei hochgeladen ✔';
    if (start) st.insertAdjacentHTML('beforeend', ' <button class="linkish" data-act="go-device">Druck verfolgen</button>');
    toast(start ? 'Druck gestartet' : 'Hochgeladen');
    if (start) emit('print-started');
  } catch (e) {
    st.className = 'note err';
    st.textContent = e.message; if (/anderer Druck/.test(e.message)) st.dataset.busy = '1';
  } finally { clearInterval(timer); }
}
