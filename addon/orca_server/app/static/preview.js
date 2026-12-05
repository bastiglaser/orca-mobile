// Vorschau: G-Code-Linien je Schicht und Linientyp (Farben wie in OrcaSlicer)
import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';
import { $, api, enc, S, fmtTime, toast, emit } from './core.js';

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
let data = null; // {layerZ, perType:[{lines, starts}], nl}
let hidden = new Set();
let jobs = [];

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
  }).observe(canvas.parentElement);
  (function loop() {
    requestAnimationFrame(loop);
    if (!canvas.offsetParent) return;
    controls.update();
    renderer.render(scene, camera);
  })();
  $('#layer-max').addEventListener('input', applyRange);
  $('#layer-min').addEventListener('input', applyRange);
  $('#pv-job').addEventListener('change', e => showJob(e.target.value));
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
  sel.innerHTML = jobs.map(j => `<option value="${j.id}">${new Date(j.created * 1000).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' })} – ${j.name}</option>`).join('');
  const id = selectId || S.currentJob || jobs[0]?.id;
  if (id) { sel.value = id; await showJob(id); }
}

export async function showJob(id) {
  const j = await api('jobs/' + id);
  S.currentJob = id;
  $('#pv-empty').classList.add('hidden');
  $('#pv-content').classList.remove('hidden');
  $('#pv-name').textContent = j.name;
  $('#pv-download').href = `api/jobs/${id}/gcode`;
  const st = j.result.stats || {};
  const time = st['estimated printing time (normal mode)'] || st['total estimated time'] || st['model printing time'] || '–';
  const grams = st['total filament used [g]'] || st['filament used [g]'] || st['total filament weight [g]'] || '–';
  const mm = parseFloat(st['filament used [mm]']);
  $('#pv-stats').innerHTML =
    `<div><span>Druckzeit</span><b>${time}</b></div>` +
    `<div><span>Filament</span><b>${grams} g</b></div>` +
    `<div><span>Länge</span><b>${isNaN(mm) ? '–' : (mm / 1000).toFixed(2) + ' m'}</b></div>` +
    `<div><span>Schichten</span><b>${j.result.layers}</b></div>` +
    `<div><span>Höhe</span><b>${(j.result.max_z || 0).toFixed(2)} mm</b></div>` +
    `<div><span>Datei</span><b>${(j.result.size / 1048576).toFixed(1)} MB</b></div>` +
    `<div style="grid-column: span 3"><span>Profile</span><b style="font-size:12px">${j.result.process} · ${j.result.filament}</b></div>`;
  await loadPreview(id, j.result);
}

async function loadPreview(id, result) {
  const buf = await (await fetch(`api/jobs/${id}/preview`)).arrayBuffer();
  const dv = new DataView(buf);
  const nseg = dv.getUint32(0, true), nl = dv.getUint32(4, true);
  const starts = new Uint32Array(buf, 8, nl);
  const layerZ = new Float32Array(buf.slice(8 + nl * 4, 8 + nl * 8));
  const segs = new Float32Array(buf.slice(8 + nl * 8, 8 + nl * 8 + nseg * 20));
  const types = new Uint8Array(buf, 8 + nl * 8 + nseg * 20, nseg);
  // je Typ eigene Liniengeometrie mit Schicht-Startindizes
  const counts = new Uint32Array(COLORS.length);
  for (let i = 0; i < nseg; i++) counts[types[i]]++;
  const perType = [...counts].map(c => ({ pos: new Float32Array(c * 6), starts: new Uint32Array(nl + 1), n: 0 }));
  let layer = 0;
  for (let i = 0; i < nseg; i++) {
    while (layer < nl && starts[layer] <= i) {
      for (const t of perType) t.starts[layer] = t.n;
      layer++;
    }
    const t = perType[types[i]], o = t.n * 6, s = i * 5;
    t.pos[o] = segs[s]; t.pos[o + 1] = segs[s + 1]; t.pos[o + 2] = segs[s + 4];
    t.pos[o + 3] = segs[s + 2]; t.pos[o + 4] = segs[s + 3]; t.pos[o + 5] = segs[s + 4];
    t.n++;
  }
  while (layer <= nl) { for (const t of perType) t.starts[layer] = t.n; layer++; }
  group.clear();
  perType.forEach((t, i) => {
    if (!t.n) return;
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(t.pos, 3));
    t.line = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: COLORS[i] }));
    t.line.visible = !hidden.has(i);
    group.add(t.line);
  });
  data = { layerZ, perType, nl };
  const mx = $('#layer-max'), mn = $('#layer-min');
  mx.max = mn.max = Math.max(0, nl - 1);
  mx.value = nl - 1; mn.value = 0;
  $('#pv-legend').innerHTML = result.used_types.map(i =>
    `<label><input type="checkbox" data-type="${i}" ${hidden.has(i) ? '' : 'checked'}><i style="background:${COLORS[i]}"></i>${TYPE_DE[result.types[i]] || result.types[i]}</label>`).join('');
  $('#pv-legend').querySelectorAll('input').forEach(cb => cb.addEventListener('change', () => {
    const i = +cb.dataset.type;
    cb.checked ? hidden.delete(i) : hidden.add(i);
    if (perType[i].line) perType[i].line.visible = cb.checked;
  }));
  applyRange();
  view('iso', result.max_z || 20);
}

function applyRange() {
  if (!data) return;
  let lo = +$('#layer-min').value, hi = +$('#layer-max').value;
  if (lo > hi) { lo = hi; $('#layer-min').value = lo; }
  for (const t of data.perType) {
    if (!t.line) continue;
    const a = t.starts[lo], b = t.starts[hi + 1];
    t.line.geometry.setDrawRange(a * 2, Math.max(0, b - a) * 2);
  }
  $('#layer-label').innerHTML = `${hi + 1}<br>${(data.layerZ[hi] || 0).toFixed(2)}`;
}

export async function sendToPrinter(start) {
  if (!S.currentJob) return toast('Kein Slice-Ergebnis gewählt', true);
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
    await api(`printer/send/${enc(S.currentJob)}`, { method: 'POST', json: { start,
      leveling: $('#opt-leveling').checked, timelapse: $('#opt-timelapse').checked } });
    st.className = 'note ok';
    st.textContent = start ? 'Druck gestartet ✔' : 'Datei hochgeladen ✔';
    toast(start ? 'Druck gestartet' : 'Hochgeladen');
  } catch (e) {
    st.className = 'note err';
    st.textContent = e.message;
  } finally { clearInterval(timer); }
}
