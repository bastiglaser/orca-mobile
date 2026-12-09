// Orca CAD – einfacher Baukasten-Editor für Handy und Tablet (Formen, Löcher, Gruppen, Vorlagen)
import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';
import { STLLoader } from './vendor/STLLoader.js';

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const DEG = Math.PI / 180;
const Q = new URLSearchParams(location.search);
const BACK = safeBack(Q.get('back'));
const ORCA = Q.get('orca') || '';
const REPLACE = Q.get('replace') || '';
const ORCA_COLS = (Q.get('colors') || '').split(',').filter(x => /^[0-9a-f]{6}$/i.test(x)).map(x => '#' + x);
const SLOTS = ORCA_COLS.length;  // so viele Filamente hat Orca gerade angelegt
// Immer mindestens 4 Farben anbieten – fehlende legt man danach in Orca unter „Filamente“ an
const COLORS = [...ORCA_COLS, ...['#00a896', '#e5534b', '#f5c211', '#2f7cf6'].slice(ORCA_COLS.length)];
const BED = (() => { const m = /^(\d+)x(\d+)$/.exec(Q.get('bed') || ''); return m ? [+m[1], +m[2]] : [220, 220]; })();

function safeBack(u) { // nur zurück zu einer http(s)-Adresse oder einem Pfad – keine javascript:-Links
  if (!u) return '';
  try { const x = new URL(u, location.href); return /^https?:$/.test(x.protocol) ? x.href : ''; } catch (_) { return ''; }
}

// ---------------------------------------------------------------- Formen
const D3 = [['sx', 'Breite X'], ['sy', 'Tiefe Y'], ['sz', 'Höhe Z']];
const EDGE = [['et', 'Kante oben mm', 'adv'], ['eb', 'Kante unten mm', 'adv'], ['ek', 'Kantenart', 'sel', [[0, 'Rundung'], [1, 'Fase']], 'adv']];
const SCREW_M = [[2, 'M2'], [2.5, 'M2,5'], [3, 'M3'], [4, 'M4'], [5, 'M5'], [6, 'M6'], [8, 'M8']];
const SCREW_T = [[0, 'Durchgang'], [1, 'Senkkopf'], [2, 'Zylinderkopf'], [3, 'Mutterfalle'], [4, 'Einschmelzmutter']];
const fitDefault = () => { try { const v = parseFloat(localStorage.getItem('orca_cad_fit')); return isNaN(v) ? 0.2 : v; } catch (_) { return 0.2; } };
export const KIND = {
  box: { n: 'Würfel', i: '⬛', p: { sx: 20, sy: 20, sz: 20, r: 0 }, f: [...D3, ['r', 'Ecken rund'], ...EDGE] },
  cylinder: { n: 'Zylinder', i: '⬤', p: { sx: 20, sy: 20, sz: 20 }, f: [...D3, ...EDGE] },
  cone: { n: 'Kegel', i: '▲', p: { sx: 20, sy: 20, sz: 20, top: 0 }, f: [...D3, ['top', 'Oben (0–0,98)']] },
  sphere: { n: 'Kugel', i: '●', p: { sx: 20, sy: 20, sz: 20 }, f: D3 },
  tube: { n: 'Rohr', i: '◎', p: { sx: 20, sy: 20, sz: 20, wall: 2 }, f: [...D3, ['wall', 'Wand']] },
  torus: { n: 'Ring', i: '⭘', p: { sx: 30, sy: 30, sz: 6 }, f: [['sx', 'Ø X'], ['sy', 'Ø Y'], ['sz', 'Dicke']] },
  wedge: { n: 'Keil', i: '◺', p: { sx: 20, sy: 20, sz: 20 }, f: D3 },
  pyramid: { n: 'Pyramide', i: '△', p: { sx: 20, sy: 20, sz: 20 }, f: D3 },
  polygon: { n: 'Vieleck', i: '⬢', p: { sx: 20, sy: 20, sz: 10, n: 6 }, f: [...D3, ['n', 'Ecken']] },
  arc: { n: 'Bogen', i: '◠', p: { sx: 30, wall: 3, sz: 10, angle: 180 }, f: [['sx', 'Außen-Ø'], ['wall', 'Wand'], ['sz', 'Höhe'], ['angle', 'Winkel °']] },
  text: { n: 'Text', i: 'Aa', p: { text: 'Text', h: 10, sz: 2, font: 'sans-bold' }, f: [['text', 'Text', 'text'], ['h', 'Schrifthöhe'], ['sz', 'Dicke'], ['font', 'Schrift', 'font']] },
  sketch: { n: 'Umriss', i: '✏️', p: { sz: 10 }, f: [['sz', 'Höhe'], ['pts', 'Umriss: je Zeile x ; y (mm)', 'pts']] },
  revolve: { n: 'Drehkörper', i: '◍', p: { angle: 360 }, f: [['angle', 'Winkel °'], ['pts', 'Profil: je Zeile Abstand zur Achse ; Höhe (mm)', 'pts']] },
  screw: { n: 'Schraubloch', i: '🔩', p: { m: 3, type: 0, sz: 20, c: 0.2 }, f: [['m', 'Größe', 'sel', SCREW_M], ['type', 'Art', 'sel', SCREW_T], ['sz', 'Länge'], ['c', 'Druckspiel']] },
  gear: { n: 'Zahnrad', i: '⚙️', p: { n: 20, m: 1.5, sz: 6, bore: 5 }, f: [['n', 'Zähne'], ['m', 'Modul'], ['sz', 'Dicke'], ['bore', 'Bohrung Ø']] },
  image: { n: 'Bild/Logo', i: '🖼️', p: { sx: 40, sz: 1.5 }, f: [['sx', 'Breite'], ['sz', 'Dicke']] },
  gridfinity: { n: 'Gridfinity', i: '🔲', p: { ux: 2, uy: 1, uh: 3, div: 1, divy: 1 }, f: [['ux', 'Raster X'], ['uy', 'Raster Y'], ['uh', 'Höhe (×7)'], ['div', 'Fächer X'], ['divy', 'Fächer Y']] },
  gfbase: { n: 'Gridfinity-Grundplatte', i: '▦', p: { ux: 3, uy: 3 }, f: [['ux', 'Raster X'], ['uy', 'Raster Y']] },
  halfsphere: { n: 'Halbkugel', i: '◓', p: { sx: 20, sy: 20, sz: 10 }, f: D3 },
  star: { n: 'Stern', i: '★', p: { sx: 30, sy: 30, sz: 5, n: 5, ri: 0.45 }, f: [...D3, ['n', 'Zacken'], ['ri', 'Innen (0,1–0,95)']] },
  heart: { n: 'Herz', i: '♥', p: { sx: 30, sy: 27, sz: 5 }, f: D3 },
  arrow: { n: 'Pfeil', i: '➜', p: { sx: 40, sy: 20, sz: 3, shaft: 0.4 }, f: [...D3, ['shaft', 'Schaft (0,1–0,9)']] },
  slot: { n: 'Langloch', i: '⬭', p: { sx: 30, sy: 8, sz: 10 }, f: [['sx', 'Länge X'], ['sy', 'Breite Y'], ['sz', 'Höhe Z']] },
  shell: { n: 'Schale', i: '⊔', p: { sx: 40, sy: 30, sz: 20, wall: 2, r: 2 }, f: [...D3, ['wall', 'Wand'], ['r', 'Ecken rund']] },
  countersink: { n: 'Senkbohrung', i: '⌵', p: { d: 3.5, dk: 7, sz: 20 }, f: [['d', 'Schraube Ø'], ['dk', 'Kopf Ø'], ['sz', 'Länge']] },
  mesh: { n: 'Modell', i: '🧊', p: {}, f: D3 },
  group: { n: 'Gruppe', i: '⊕', f: [] },
};
const INT = ['n', 'ux', 'uy', 'uh', 'div', 'divy'];
const fieldsOf = s => (s.img ? KIND.image : KIND[s.kind]).f;  // Logo-Gruppe: Breite/Dicke gelten für alle Farbschichten
const FONTS = [['sans-bold', 'Sans fett'], ['sans', 'Sans'], ['condensed', 'Schmal fett'], ['serif-bold', 'Serif fett'], ['serif', 'Serif'], ['mono', 'Mono']];

// ---------------------------------------------------------------- Zustand
const S = { design: null, sel: [], multi: false, snap: 1, result: false, templates: [] };
const hist = { undo: [], redo: [] };
const rt = new Map();  // uid → {node, mesh, key, keepBottom, place}
const uid = () => (crypto.randomUUID ? crypto.randomUUID() : Math.random().toString(36).slice(2)).slice(0, 12);
window.__cad = { S, rt, KIND, sync: () => sync(), screen: (id, top) => toScreen(id, top), proj: (x, y, z) => toScreen(null, false, new THREE.Vector3(x, y, z)) };  // für automatische Tests

async function api(path, opts = {}) {
  const o = { ...opts };
  if (o.json !== undefined) { o.body = JSON.stringify(o.json); o.headers = { 'Content-Type': 'application/json' }; delete o.json; }
  const r = await fetch('api/' + path, o);
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch (_) { /* egal */ }
    throw new Error(msg);
  }
  return (r.headers.get('content-type') || '').includes('json') ? r.json() : r;
}

let toastT;
function toast(msg, err = false) {
  const t = $('#toast');
  t.textContent = msg; t.classList.toggle('err', err); t.classList.remove('hidden');
  clearTimeout(toastT); toastT = setTimeout(() => t.classList.add('hidden'), err ? 5000 : 2500);
}
function dialog(text, { input = null, okText = 'OK' } = {}) {
  return new Promise(res => {
    const d = $('#dlg');
    $('#dlg-t').textContent = text; $('#dlg-ok').textContent = okText;
    const i = $('#dlg-i'); i.classList.toggle('hidden', input === null); i.value = input ?? '';
    d.onclose = () => res(d.returnValue === 'ok' ? (input === null ? true : i.value) : null);
    d.showModal(); if (input !== null) i.select();
  });
}
const busy = on => $('#busy').classList.toggle('hidden', !on);
const find = id => S.design.shapes.find(s => s.uid === id);
const selShapes = () => S.sel.map(find).filter(Boolean);

// ---------------------------------------------------------------- 3D
let renderer, scene, camera, controls, resultMesh = null, sketchLine = null;
const loader = new STLLoader();
const geoCache = new Map();

function init3d() {
  const cv = $('#cv');
  renderer = new THREE.WebGLRenderer({ canvas: cv, antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  scene = new THREE.Scene();
  scene.background = new THREE.Color(0x1b1e21);
  camera = new THREE.PerspectiveCamera(40, 1, 1, 5000);
  camera.up.set(0, 0, 1);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x404850, 1.7));
  const dl = new THREE.DirectionalLight(0xffffff, 1.5); dl.position.set(-150, -250, 400); scene.add(dl);
  controls = new OrbitControls(camera, cv);
  controls.enableDamping = true;
  controls.screenSpacePanning = true;
  // Arbeitsfläche: Druckplatte als Rahmen, Raster 10 mm
  const [w, d] = BED;
  const plane = new THREE.Mesh(new THREE.PlaneGeometry(w, d), new THREE.MeshStandardMaterial({ color: 0x2a3036, roughness: 1 }));
  plane.position.z = -0.05; scene.add(plane);
  const g = new THREE.GridHelper(Math.max(w, d), Math.round(Math.max(w, d) / 10), 0x46505a, 0x353c43);
  g.rotation.x = Math.PI / 2; scene.add(g);
  const ax = (to, c) => scene.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), to]), new THREE.LineBasicMaterial({ color: c })));
  ax(new THREE.Vector3(30, 0, 0.1), 0xe5534b); ax(new THREE.Vector3(0, 30, 0.1), 0x3fbf60);
  setView('iso');
  new ResizeObserver(resize).observe(cv.parentElement);
  (function loop() { requestAnimationFrame(loop); controls.update(); renderer.render(scene, camera); })();
}

function resize() {
  const el = renderer.domElement.parentElement;
  const w = el.clientWidth, h = el.clientHeight;
  if (!w || !h) return;
  renderer.setSize(w, h, false);
  camera.aspect = w / h; camera.updateProjectionMatrix();
}

let viewMode = 'iso';
function setView(v, box = null) {
  viewMode = v;
  const b = box || sceneBox();
  const c = b ? b.getCenter(new THREE.Vector3()) : new THREE.Vector3();
  const r = b ? Math.max(40, b.getSize(new THREE.Vector3()).length() * 1.5) : 120;
  controls.target.copy(c);
  if (v === 'top') camera.position.set(c.x, c.y - 0.01, c.z + r * 1.8);
  else camera.position.set(c.x - r * 0.5, c.y - r * 1.3, c.z + r * 1.0);
  controls.update();
}

function toScreen(id, top = false, pt = null) { // Bildschirmposition der Mitte (oder Oberseite) einer Form (für Tests)
  let c = pt;
  if (!c) {
    const r = rt.get(id);
    if (!r?.mesh) return null;
    const bb = new THREE.Box3().setFromObject(r.node, true);
    c = bb.getCenter(new THREE.Vector3());
    if (top) c.z = bb.max.z - 0.5;
  }
  c.project(camera);
  const b = renderer.domElement.getBoundingClientRect();
  return { x: b.left + (c.x + 1) / 2 * b.width, y: b.top + (1 - c.y) / 2 * b.height };
}

function inView(s) {
  const b = boxOf(s);
  if (!b) return true;
  camera.updateMatrixWorld();
  const f = new THREE.Frustum().setFromProjectionMatrix(new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
  return f.containsPoint(b.min) && f.containsPoint(b.max);
}

function sceneBox() {
  const b = new THREE.Box3();
  for (const r of rt.values()) if (r.mesh) b.expandByObject(r.node, true);
  return b.isEmpty() ? null : b;
}

function parseStl(buf) {
  const g = loader.parse(buf);
  const dv = new DataView(buf);
  const n = dv.getUint32(80, true);
  const idx = new Uint8Array(n);
  let multi = false;
  for (let i = 0; i < n; i++) { idx[i] = dv.getUint16(84 + i * 50 + 48, true); if (idx[i] !== idx[0]) multi = true; }
  if (multi) {
    const col = new Float32Array(n * 9), c = new THREE.Color();
    for (let i = 0; i < n; i++) {
      c.set(COLORS[((idx[i] || 1) - 1) % COLORS.length]);
      for (let k = 0; k < 3; k++) col.set([c.r, c.g, c.b], i * 9 + k * 3);
    }
    g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  }
  g.userData.single = multi ? 0 : (idx[0] || 1);
  g.computeVertexNormals();
  g.computeBoundingBox();
  return g;
}

const stripKey = list => list.map(s => ({ k: s.kind, p: s.p, pos: s.pos, rot: s.rot, m: s.mir, h: !!s.hole, c: s.color, ch: s.children ? stripKey(s.children) : undefined }));
const geoKey = s => s.kind === 'group' ? 'g' + JSON.stringify(stripKey(s.children || [])) : JSON.stringify([s.kind, s.p]);

function fetchGeo(s) {
  const key = geoKey(s);
  if (!geoCache.has(key)) {
    const body = s.kind === 'group' ? { shapes: s.children || [] } : { kind: s.kind, p: s.p };
    geoCache.set(key, (async () => {
      const r = await api(s.kind === 'group' ? 'preview' : 'shape', { method: 'POST', json: body });
      return parseStl(await r.arrayBuffer());
    })());
    geoCache.get(key).catch(() => geoCache.delete(key));
    if (geoCache.size > 300) geoCache.delete(geoCache.keys().next().value);
  }
  return geoCache.get(key);
}

const matCache = new Map();
function material(s, geo, selected) {
  const hole = !!s.hole;
  const vc = !hole && s.kind === 'group' && !s.color && geo && !geo.userData.single;
  const color = hole ? '#8a96a3' : COLORS[(((s.kind === 'group' && !s.color) ? (geo?.userData.single || 1) : (s.color || 1)) - 1) % COLORS.length];
  const key = `${hole}|${vc}|${color}|${selected}`;
  if (!matCache.has(key)) {
    const m = new THREE.MeshStandardMaterial({ color: vc ? 0xffffff : color, vertexColors: vc, roughness: .55, metalness: .05,
      transparent: hole, opacity: hole ? (selected ? .55 : .35) : 1, depthWrite: !hole,
      emissive: selected ? 0x1d5c55 : 0x000000 });
    matCache.set(key, m);
  }
  return matCache.get(key);
}

function applyTransform(node, s) {
  node.position.set(...s.pos);
  node.rotation.set(s.rot[0] * DEG, s.rot[1] * DEG, s.rot[2] * DEG, 'XYZ');
  node.scale.set(...mirOf(s));
  node.updateMatrixWorld(true);
}

function sync() {
  const live = new Set();
  for (const s of S.design.shapes) {
    live.add(s.uid);
    let r = rt.get(s.uid);
    if (!r) {
      r = { node: new THREE.Group(), mesh: null, key: null };
      r.node.userData.uid = s.uid;
      scene.add(r.node);
      rt.set(s.uid, r);
    }
    applyTransform(r.node, s);
    const key = geoKey(s);
    if (r.key !== key) {
      r.key = key;
      fetchGeo(s).then(geo => {
        if (r.key !== key || !rt.has(s.uid)) return;
        if (!r.mesh) { r.mesh = new THREE.Mesh(geo); r.mesh.userData.uid = s.uid; r.node.add(r.mesh); } else r.mesh.geometry = geo;
        afterGeometry(s, r);
      }).catch(e => { if (r.key === key) { r.key = null; toast(`${KIND[s.kind]?.n || 'Form'}: ${e.message}`, true); } });
    }
    if (r.mesh) r.mesh.material = material(s, r.mesh.geometry, S.sel.includes(s.uid));
  }
  for (const [id, r] of rt) if (!live.has(id)) { scene.remove(r.node); rt.delete(id); }
  $('#hint').classList.toggle('hidden', S.design.shapes.length > 0);
  $('#btn-undo').disabled = !hist.undo.length; $('#btn-redo').disabled = !hist.redo.length;
  if (S.result) refreshResult();
  renderPanel();
}

function afterGeometry(s, r) {
  r.mesh.material = material(s, r.mesh.geometry, S.sel.includes(s.uid));
  if (r.keepBottom != null) { // Maß geändert: Unterkante bleibt, wo sie war
    const b = bottom(s);
    if (b != null && Math.abs(b - r.keepBottom) > 1e-4) { s.pos[2] = round(s.pos[2] + r.keepBottom - b); applyTransform(r.node, s); save(); }
    r.keepBottom = null;
  }
  if (r.place) { r.place = false; placeFree(s); }
  if (s.face) { const before = s.pos.join(); orientOnFace(s); if (s.pos.join() !== before) { applyTransform(r.node, s); save(); } }
  if (S.sel.includes(s.uid)) renderPanel();
}

function boxOf(s) {
  const r = rt.get(s.uid);
  if (!r?.mesh) return null;
  r.node.updateMatrixWorld(true);
  return new THREE.Box3().setFromObject(r.node, true);
}
function bottom(s) { const b = boxOf(s); return b ? b.min.z : null; }
const round = v => Math.round(v * 1000) / 1000;
const snapV = v => S.snap > 0 ? Math.round(v / S.snap) * S.snap : v;

function placeFree(s) { // neue Form neben die vorhandenen legen statt hinein
  const b = boxOf(s);
  if (!b) return;
  const others = S.design.shapes.filter(x => x !== s).map(boxOf).filter(Boolean);
  if (!others.length) { s.pos[0] = round(s.pos[0] - (b.min.x + b.max.x) / 2); s.pos[1] = round(s.pos[1] - (b.min.y + b.max.y) / 2); }
  else {
    const all = others.reduce((a, x) => a.union(x), new THREE.Box3());
    if (b.intersectsBox(all)) {
      s.pos[0] = round(snapV(s.pos[0] + all.max.x + 6 - b.min.x));
      s.pos[1] = round(snapV(s.pos[1] + (all.min.y + all.max.y) / 2 - (b.min.y + b.max.y) / 2));
    }
  }
  if (b.min.z < -0.001) s.pos[2] = round(s.pos[2] - b.min.z);
  applyTransform(rt.get(s.uid).node, s);
  save();
  if (S.result) refreshResult();
  if (!inView(s)) setView(viewMode);  // neue Form außerhalb des Bildes: alles zeigen
}

let resultSeq = 0;
async function refreshResult() {
  const seq = ++resultSeq;
  for (const r of rt.values()) r.node.visible = false;
  if (!S.design.shapes.length) { if (resultMesh) resultMesh.visible = false; return; }
  busy(true);
  try {
    const r = await api('preview', { method: 'POST', json: { shapes: S.design.shapes } });
    const geo = parseStl(await r.arrayBuffer());
    if (seq !== resultSeq || !S.result) return;
    if (!resultMesh) { resultMesh = new THREE.Mesh(); scene.add(resultMesh); }
    resultMesh.geometry = geo;
    resultMesh.material = material({ kind: 'group', color: 0 }, geo, false);
    resultMesh.visible = true;
  } catch (e) { toast(e.message, true); if (seq === resultSeq) setResult(false); } finally { if (seq === resultSeq) busy(false); }
}
function setResult(on) {
  S.result = on;
  $('#btn-result').classList.toggle('on', on);
  if (on) { select([]); refreshResult(); } else { resultSeq++; busy(false); if (resultMesh) resultMesh.visible = false; for (const r of rt.values()) r.node.visible = true; }
}

// ---------------------------------------------------------------- Ändern, Rückgängig, Speichern
function change(fn) {
  const before = JSON.stringify(S.design.shapes);
  fn();
  if (JSON.stringify(S.design.shapes) === before) return;
  hist.undo.push(before); if (hist.undo.length > 60) hist.undo.shift();
  hist.redo = [];
  sync(); save();
}
function undoRedo(from, to) {
  if (!from.length) return;
  to.push(JSON.stringify(S.design.shapes));
  S.design.shapes = JSON.parse(from.pop());
  S.sel = S.sel.filter(find);
  sync(); save();
}

let saveT = null;
function save() { clearTimeout(saveT); saveT = setTimeout(flushSave, 700); }
async function flushSave(keepalive = false) {
  clearTimeout(saveT); saveT = null;
  if (!S.design) return;
  try {
    await fetch('api/designs/' + S.design.id, { method: 'PUT', keepalive, headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: S.design.name, shapes: S.design.shapes, base: JSON.parse(S.openSnap || '[]'),
        hist: { undo: hist.undo.map(x => JSON.parse(x)), redo: hist.redo.map(x => JSON.parse(x)) } }) });
  } catch (_) { saveT = setTimeout(flushSave, 3000); }
}
addEventListener('pagehide', () => { if (saveT) flushSave(true); });
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden' && saveT) flushSave(true); });

// ---------------------------------------------------------------- Auswahl & Eigenschaften
function select(ids) {
  S.sel = ids.filter(find);
  for (const s of S.design.shapes) { const r = rt.get(s.uid); if (r?.mesh) r.mesh.material = material(s, r.mesh.geometry, S.sel.includes(s.uid)); }
  renderPanel();
}

const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const fmt = v => (Math.round(v * 100) / 100).toString();

function renderPanel() {
  const list = selShapes();
  $('#panel').classList.toggle('hidden', list.length !== 1);
  $('#multi-panel').classList.toggle('hidden', list.length < 2);
  if (list.length >= 2) { $('#m-count').textContent = `${list.length} ausgewählt`; return; }
  if (list.length !== 1) return;
  const s = list[0], K = s.img ? KIND.image : KIND[s.kind];
  $('#p-title').textContent = `${K.i} ${s.tpl ? (S.templates.find(t => t.id === s.tpl.id)?.name || 'Vorlage') : (s.name || K.n)} ▾`;
  $$('#p-type button').forEach(b => b.classList.toggle('on', (b.dataset.type === 'hole') === !!s.hole));
  $('#p-ungroup').classList.toggle('hidden', s.kind !== 'group');
  // Farben (Filament-Nummer wie in Orca)
  const cols = COLORS.map((c, i) => `<button data-col="${i + 1}" style="--c:${c}" class="${(s.color || 0) === i + 1 ? 'on' : ''}">${i + 1}</button>`).join('');
  $('#p-colors').innerHTML = s.hole ? '<span>Löcher haben keine Farbe – sie werden abgezogen.</span>'
    : `<span>Farbe</span>${cols}${s.kind === 'group' ? `<button data-col="0" style="--c:#555" class="${!s.color ? 'on' : ''}" title="Farben der Teile behalten">◐</button>` : ''}${colorHint(s)}`;
  // Maße
  const focusId = document.activeElement?.id;
  const field = ([k, label, type]) => {
    const v = s.p[k] ?? KIND[s.kind].p?.[k] ?? '';
    if (type === 'text') return `<label style="grid-column:1/-1">${label}<input id="pp-${k}" data-k="${k}" value="${esc(v)}" maxlength="80"></label>`;
    if (type === 'sel') { const opts = fieldsOf(s).find(f => f[0] === k)[3]; return `<label>${label}<select id="pp-${k}" data-k="${k}">${opts.map(([o, n]) => `<option value="${o}" ${+o === +v ? 'selected' : ''}>${n}</option>`).join('')}</select></label>`; }
    if (type === 'pts') return `<label style="grid-column:1/-1">${label}<textarea id="pp-${k}" data-k="${k}" rows="4">${esc(ptsText(s.p.pts || []))}</textarea></label>`;
    if (type === 'font') return `<label>${label}<select id="pp-${k}" data-k="${k}">${FONTS.map(([f, n]) => `<option value="${f}" ${f === v ? 'selected' : ''}>${n}</option>`).join('')}</select></label>`;
    return `<label>${label}<input type="number" id="pp-${k}" data-k="${k}" value="${fmt(+v)}" step="${['top', 'ri', 'shaft'].includes(k) ? 0.05 : INT.includes(k) ? 1 : k === 'm' ? 0.1 : 0.5}" inputmode="decimal"></label>`;
  };
  // Seltenes (Kanten) zugeklappt, damit es übersichtlich bleibt
  const isAdv = f => f[f.length - 1] === 'adv';
  const plain = f => (isAdv(f) ? f.slice(0, -1) : f);
  const adv = fieldsOf(s).filter(isAdv);
  const edged = adv.some(([k]) => k !== 'ek' && +(s.p[k] || 0) > 0);
  $('#p-params').innerHTML = fieldsOf(s).filter(f => !isAdv(f)).map(f => field(plain(f))).join('') +
    (adv.length ? `<details id="p-adv" style="grid-column:1/-1" ${S.advOpen || edged ? 'open' : ''}><summary>Kanten abrunden oder fasen${edged ? ' ✓' : ''}</summary><div class="grid3">${adv.map(f => field(plain(f))).join('')}</div></details>` : '') +
    (s.kind === 'group' || s.kind === 'sketch' || s.kind === 'text' ? sizeNote(s) : '');
  $('#p-adv')?.addEventListener('toggle', e => { S.advOpen = e.target.open; });
  $('#p-lock').parentElement.classList.toggle('hidden', !fieldsOf(s).some(([k]) => k === 'sy'));
  $('#p-tools').classList.toggle('on', S.facePick === s.uid);
  renderHeight(s);
  $('#p-facerow').classList.toggle('hidden', !s.face);
  if (s.face && document.activeElement?.id !== 'p-foff') $('#p-foff').value = fmt(s.face.off || 0);
  renderTemplate(s);
  $('#p-x').value = fmt(s.pos[0]); $('#p-y').value = fmt(s.pos[1]);
  const b = bottom(s); $('#p-z').value = b == null ? '' : fmt(b);
  ['rx', 'ry', 'rz'].forEach((k, i) => { $('#p-' + k).value = fmt(s.rot[i]); });
  if (focusId && $('#' + focusId) && focusId.startsWith('pp-')) $('#' + focusId).focus();
}
// Höhe per Schieberegler (das Maß „Höhe Z“, bei Gridfinity die Höheneinheiten)
const heightKey = s => fieldsOf(s).find(([k]) => k === 'sz' || k === 'uh')?.[0];
function renderHeight(s) {
  const k = heightKey(s), box = $('#p-hs');
  box.classList.toggle('hidden', !k);
  if (!k) return;
  const r = $('#p-hr'), v = +(s.p[k] ?? KIND[s.kind].p?.[k] ?? 10);
  $('#p-hl').textContent = (fieldsOf(s).find(f => f[0] === k)[1]) + (k === 'uh' ? '' : ' (mm)');
  $('#p-hv').textContent = fmt(v);
  if (document.activeElement === r) return;  // nicht umbauen, solange man daran zieht
  if (k === 'uh') Object.assign(r, { min: 1, max: 20, step: 1 });
  else Object.assign(r, { min: 0.5, max: Math.min(500, Math.max(50, Math.ceil(v * 2 / 10) * 10)), step: 0.5 });
  r.value = v;
}
let hT = null, hBefore = null;
function heightInput(final) {
  const s = selShapes()[0], k = s && heightKey(s);
  if (!k) return;
  const v = parseFloat($('#p-hr').value);
  if (!(v > 0)) return;
  if (hBefore == null) hBefore = JSON.stringify(S.design.shapes);
  const r = rt.get(s.uid), old = +s.p[k] || 0;
  if (r && r.keepBottom == null && !s.face) r.keepBottom = bottom(s);
  if (k === 'sz' && $('#p-lock').checked && old > 0) for (const q of ['sx', 'sy']) if (s.p[q] != null) s.p[q] = round(s.p[q] * v / old);
  s.p[k] = v;
  if (s.img) for (const c of s.children || []) c.p[k] = v;
  if (s.face) orientOnFace(s);
  $('#p-hv').textContent = fmt(v);
  clearTimeout(hT);
  hT = setTimeout(() => {
    const before = hBefore;
    if (final) { hBefore = null; if (before && before !== JSON.stringify(S.design.shapes)) { hist.undo.push(before); if (hist.undo.length > 60) hist.undo.shift(); hist.redo = []; } }
    sync(); save();
  }, final ? 0 : 120);
}

// Punkte als Text: je Zeile „x ; y“ (Komma als Dezimalzeichen erlaubt)
const ptsText = pts => pts.map(([x, y]) => `${fmt(x).replace('.', ',')} ; ${fmt(y).replace('.', ',')}`).join('\n');
function parsePts(t) {
  return String(t).split(/\n/).map(l => l.trim()).filter(Boolean).map(l => {
    const parts = l.includes(';') ? l.split(';') : l.split(/\s+/);
    return parts.slice(0, 2).map(v => parseFloat(v.trim().replace(',', '.')));
  }).filter(p => p.length === 2 && p.every(v => isFinite(v)));
}

function maxColor(s) { return s.hole ? 0 : Math.max(s.color || 0, ...(s.kind === 'group' && !s.color ? (s.children || []).map(maxColor) : [0])); }
function colorHint(s) { // Farbe gewählt, die es in Orca (noch) nicht gibt
  const c = maxColor(s);
  if (!ORCA || !SLOTS || c <= SLOTS) return '';
  return `<div class="note">Farbe ${c} gibt es in Orca noch nicht. Lege dort unter <b>Filamente</b> ein ${c}. Filament an – sonst druckt Orca alles in Farbe 1.</div>`;
}
function sizeNote(s) {
  const b = boxOf(s);
  if (!b) return '';
  const z = b.getSize(new THREE.Vector3());
  return `<div class="note" style="grid-column:1/-1">Größe: ${fmt(z.x)} × ${fmt(z.y)} × ${fmt(z.z)} mm</div>`;
}

// Vorlagen-Fenster mit Ordnern (z. B. „Gridfinity“)
function renderTplTiles(folder) {
  const tile = t => `<button data-tpl="${t.id}"><b>${t.icon}</b>${esc(t.name)}</button>`;
  const inF = S.templates.filter(t => (t.folder || '') === folder);
  const folders = folder ? [] : [...new Set(S.templates.map(t => t.folder).filter(Boolean))];
  $('#tpl-title').textContent = folder ? `Vorlagen › ${folder}` : 'Vorlagen';
  $('#tpl-tiles').innerHTML = (folder ? '<button data-folder=""><b>←</b>Zurück</button>' : '') +
    folders.map(f => `<button data-folder="${esc(f)}" class="folder"><b>📁</b>${esc(f)}<small>${S.templates.filter(t => t.folder === f).length} Vorlagen</small></button>`).join('') +
    inF.map(tile).join('');
}

function renderTemplate(s) {
  const box = $('#p-tpl');
  const t = s.tpl && S.templates.find(x => x.id === s.tpl.id);
  box.classList.toggle('hidden', !t);
  if (!t) { box.innerHTML = ''; return; }
  if (box.dataset.for === s.uid && box.innerHTML) return; // Regler nicht neu aufbauen, solange man daran zieht
  box.dataset.for = s.uid;
  box.innerHTML = `<b>${t.icon} ${esc(t.name)} anpassen</b>` + t.params.map(d => {
    const v = s.tpl.params[d.k] ?? d.v;
    if (d.type === 'text') return `<div class="slider"><label>${esc(d.label)}</label><input data-tk="${d.k}" value="${esc(v)}" style="grid-column:1/-1" maxlength="80"></div>`;
    if (d.type === 'check') return `<label class="check slider-check"><input type="checkbox" data-tk="${d.k}" ${+v ? 'checked' : ''}> ${esc(d.label)}</label>`;
    if (d.type === 'color') return `<div class="slider"><label>${esc(d.label)}</label><div class="colors" style="grid-column:1/-1">${COLORS.map((c, i) => `<button data-tc="${d.k}" data-v="${i + 1}" style="--c:${c}" class="${+v === i + 1 ? 'on' : ''}">${i + 1}</button>`).join('')}</div></div>`;
    return `<div class="slider"><label>${esc(d.label)}${d.unit ? ` (${d.unit})` : ''}</label><input type="range" data-tk="${d.k}" min="${d.min}" max="${d.max}" step="${d.step}" value="${v}"><input type="number" data-tn="${d.k}" min="${d.min}" max="${d.max}" step="${d.step}" value="${v}" inputmode="decimal"></div>`;
  }).join('') + '<div class="note">Regler ändern die ganze Vorlage neu.</div>';
}

let tplT = null, tplBefore = null;
function templateInput(s, k, v, final) {
  s.tpl.params[k] = v;
  const box = $('#p-tpl');
  const r = box.querySelector(`[data-tk="${k}"][type=range]`), n = box.querySelector(`[data-tn="${k}"]`);
  if (r && document.activeElement !== r) r.value = v;
  if (n && document.activeElement !== n) n.value = v;
  if (tplBefore == null) tplBefore = JSON.stringify(S.design.shapes);
  clearTimeout(tplT);
  tplT = setTimeout(async () => {
    try {
      const res = await api('templates/' + s.tpl.id, { method: 'POST', json: { params: s.tpl.params } });
      s.children = withUids(res.shapes);
      const before = tplBefore; tplBefore = null;
      if (before && before !== JSON.stringify(S.design.shapes)) { hist.undo.push(before); hist.redo = []; }
      sync(); save();
    } catch (e) { tplBefore = null; toast(e.message, true); }
  }, final ? 0 : 220);
}

function withUids(list) { return list.map(s => ({ ...s, uid: uid(), rot: s.rot || [0, 0, 0], pos: s.pos || [0, 0, 0], children: s.children ? withUids(s.children) : undefined })); }

function setParam(s, k, raw) {
  const def = fieldsOf(s).find(f => f[0] === k);
  const r = rt.get(s.uid);
  change(() => {
    if (def?.[2] === 'text' || def?.[2] === 'font') { s.p[k] = String(raw); }
    else if (def?.[2] === 'pts') { const pts = parsePts(raw); if (pts.length < 3) { toast('Mindestens 3 Punkte, je Zeile „x ; y“', true); return; } s.p.pts = pts; }
    else {
      const v = parseFloat(raw);
      if (!(v > 0) && !(['top', 'r', 'bore', 'type', 'ek', 'et', 'eb', 'c'].includes(k) && v === 0)) return;
      const old = +s.p[k] || 0;
      if ($('#p-lock').checked && ['sx', 'sy', 'sz'].includes(k) && old > 0) {
        const f = v / old;
        for (const q of ['sx', 'sy', 'sz']) if (s.p[q] != null) s.p[q] = round(s.p[q] * f);
      }
      s.p[k] = INT.includes(k) ? Math.round(v) : v;
      if (s.img) for (const c of s.children || []) c.p[k] = s.p[k];
    }
    if (s.face) orientOnFace(s); else if (r) r.keepBottom = bottom(s);
  });
}

// ---------------------------------------------------------------- Neue Formen
function addShape(kind, extra = {}) {
  const K = KIND[kind];
  const p = { ...K.p, ...(extra.p || {}) };
  const s = { uid: uid(), kind, hole: false, color: 1, pos: [0, 0, (p.sz || 10) / 2], rot: [0, 0, 0], p, ...extra, p };
  change(() => { S.design.shapes.push(s); });
  rt.get(s.uid).place = true;
  select([s.uid]);
  return s;
}

async function addTemplate(t) {
  const params = Object.fromEntries(t.params.map(d => [d.k, d.v]));
  try {
    const res = await api('templates/' + t.id, { method: 'POST', json: { params } });
    const g = { uid: uid(), kind: 'group', name: t.name, hole: false, color: 0, pos: [0, 0, 0], rot: [0, 0, 0],
      tpl: { id: t.id, params }, children: withUids(res.shapes) };
    change(() => { S.design.shapes.push(g); });
    rt.get(g.uid).place = true;
    select([g.uid]);
    $('#panel').classList.remove('collapsed');
  } catch (e) { toast(e.message, true); }
}

// ---------------------------------------------------------------- Gruppen, Ausrichten, Matrizen
const mirOf = s => (s.mir || [1, 1, 1]).map(v => (v < 0 ? -1 : 1));
function mat(s) {
  return new THREE.Matrix4().compose(new THREE.Vector3(...s.pos),
    new THREE.Quaternion().setFromEuler(new THREE.Euler(s.rot[0] * DEG, s.rot[1] * DEG, s.rot[2] * DEG, 'XYZ')), new THREE.Vector3(...mirOf(s)));
}
function setMat(s, m) {
  const p = new THREE.Vector3(), q = new THREE.Quaternion(), sc = new THREE.Vector3();
  m.decompose(p, q, sc);  // gespiegelt: three.js gibt die Spiegelung als negatives X zurück
  const e = new THREE.Euler().setFromQuaternion(q, 'XYZ');
  s.pos = [round(p.x), round(p.y), round(p.z)];
  s.rot = [e.x, e.y, e.z].map(a => { const d = round(a / DEG); return Math.abs(d) < 1e-6 ? 0 : d; });
  const mir = [sc.x, sc.y, sc.z].map(v => (v < 0 ? -1 : 1));
  if (mir.some(v => v < 0)) s.mir = mir; else delete s.mir;
}

function groupSel() {
  const list = selShapes();
  if (list.length < 2) return;
  const boxes = list.map(boxOf);
  if (boxes.some(b => !b)) return toast('Einen Moment – Formen werden noch geladen', true);
  const all = boxes.reduce((a, b) => a.union(b), new THREE.Box3());
  const c = [round((all.min.x + all.max.x) / 2), round((all.min.y + all.max.y) / 2), round(all.min.z)];
  const g = { uid: uid(), kind: 'group', name: 'Gruppe', hole: false, color: 0, pos: c, rot: [0, 0, 0], children: [] };
  change(() => {
    const idx = Math.min(...list.map(s => S.design.shapes.indexOf(s)));
    for (const s of list) {
      s.pos = [round(s.pos[0] - c[0]), round(s.pos[1] - c[1]), round(s.pos[2] - c[2])];
      g.children.push(s);
    }
    S.design.shapes = S.design.shapes.filter(s => !list.includes(s));
    S.design.shapes.splice(idx, 0, g);
  });
  setMulti(false);
  select([g.uid]);
  toast(list.some(s => s.hole) ? 'Gruppiert – die Löcher sind jetzt abgezogen' : 'Gruppiert');
}

function ungroup() {
  const g = selShapes()[0];
  if (!g || g.kind !== 'group') return;
  const M = mat(g);
  const kids = g.children.map(c => { const k = { ...c }; setMat(k, M.clone().multiply(mat(c))); return k; });
  change(() => {
    const idx = S.design.shapes.indexOf(g);
    S.design.shapes.splice(idx, 1, ...kids);
  });
  select(kids.map(k => k.uid));
  if (kids.length > 1) setMulti(true);
}

// Ausrichten: Bezug = gemeinsamer Rahmen, erstes ausgewähltes Teil (bleibt stehen) oder die Druckplatte
function openAlign(single) {
  S.alSingle = single;
  if (single || !['box', 'first', 'plate'].includes(S.alRef)) S.alRef = single ? 'plate' : 'box';
  renderAlign();
  openModal('m-align');
}
function renderAlign() {
  const single = S.alSingle || selShapes().length < 2, plate = single || S.alRef === 'plate';
  if (single) S.alRef = 'plate';
  $('#al-ref').classList.toggle('hidden', single);
  $$('#al-ref button').forEach(b => b.classList.toggle('on', b.dataset.ref === S.alRef));
  $$('#m-align [data-al="z5"], #m-align [data-al="z1"]').forEach(b => { b.disabled = plate; });
  $('#al-dist').classList.toggle('hidden', single);
  $('#m-align [data-al="dx"]').disabled = $('#m-align [data-al="dy"]').disabled = selShapes().length < 3;
  $('#al-note').textContent = plate ? 'Richtet an der Druckplatte aus: „Mitte“ setzt das Teil mittig auf die Platte, „Unten“ auf den Boden.'
    : S.alRef === 'first' ? 'Das zuerst angetippte Teil bleibt stehen, die anderen richten sich danach.'
      : 'Richtet alle ausgewählten Teile am gemeinsamen Rahmen aus. Verteilen: gleiche Abstände (ab 3 Teilen). Stapeln: Teile mittig aufeinander.';
}
function align(how) {
  const list = selShapes();
  const boxes = list.map(boxOf);
  if (!list.length || boxes.some(b => !b)) return toast('Einen Moment – Formen werden noch geladen', true);
  if (how === 'dx' || how === 'dy') return distribute(list, boxes, how === 'dx' ? 0 : 1);
  if (how === 'st') return stack(list, boxes);
  const ref = list.length < 2 ? 'plate' : S.alRef;
  const R = ref === 'plate' ? new THREE.Box3(new THREE.Vector3(-BED[0] / 2, -BED[1] / 2, 0), new THREE.Vector3(BED[0] / 2, BED[1] / 2, 0))
    : ref === 'first' ? boxes[0] : boxes.reduce((a, b) => a.clone().union(b), boxes[0].clone());
  const ax = 'xyz'.indexOf(how[0]), mode = how[1];
  const key = 'xyz'[ax];
  change(() => list.forEach((s, i) => {
    if (ref === 'first' && i === 0) return;
    const b = boxes[i];
    const target = mode === '0' ? R.min[key] : mode === '1' ? R.max[key] : (R.min[key] + R.max[key]) / 2;
    const cur = mode === '0' ? b.min[key] : mode === '1' ? b.max[key] : (b.min[key] + b.max[key]) / 2;
    delete s.face;
    s.pos[ax] = round(s.pos[ax] + target - cur);
  }));
}
function distribute(list, boxes, ax) { // äußere Teile bleiben, dazwischen gleiche Lücken
  if (list.length < 3) return toast('Zum Verteilen mindestens 3 Teile auswählen', true);
  const key = 'xyz'[ax];
  const o = list.map((s, i) => ({ s, b: boxes[i] })).sort((a, b) => (a.b.min[key] + a.b.max[key]) - (b.b.min[key] + b.b.max[key]));
  const span = o[o.length - 1].b.max[key] - o[0].b.min[key];
  const gap = (span - o.reduce((t, x) => t + x.b.max[key] - x.b.min[key], 0)) / (o.length - 1);
  change(() => {
    let at = o[0].b.max[key] + gap;
    for (const x of o.slice(1, -1)) { delete x.s.face; x.s.pos[ax] = round(x.s.pos[ax] + at - x.b.min[key]); at += x.b.max[key] - x.b.min[key] + gap; }
  });
}
function stack(list, boxes) { // in der Reihenfolge der Höhe mittig aufeinander, das unterste bleibt
  const o = list.map((s, i) => ({ s, b: boxes[i] })).sort((a, b) => a.b.min.z - b.b.min.z);
  const c = o[0].b.getCenter(new THREE.Vector3());
  change(() => {
    let top = o[0].b.max.z;
    for (const x of o.slice(1)) {
      const xc = x.b.getCenter(new THREE.Vector3());
      delete x.s.face;
      x.s.pos[0] = round(x.s.pos[0] + c.x - xc.x); x.s.pos[1] = round(x.s.pos[1] + c.y - xc.y);
      x.s.pos[2] = round(x.s.pos[2] + top - x.b.min.z);
      top += x.b.max.z - x.b.min.z;
    }
  });
}

function duplicate() {
  const list = selShapes();
  if (!list.length) return;
  const copies = list.map(s => { const c = withUids([JSON.parse(JSON.stringify(s))])[0]; c.pos[0] = round(c.pos[0] + 10); c.pos[1] = round(c.pos[1] + 10); return c; });
  change(() => S.design.shapes.push(...copies));
  select(copies.map(c => c.uid));
}

function del() {
  const ids = new Set(S.sel);
  if (!ids.size) return;
  change(() => { S.design.shapes = S.design.shapes.filter(s => !ids.has(s.uid)); });
  select([]);
}

function setMulti(on) { S.multi = on; $('#btn-multi').classList.toggle('on', on); }

// ---------------------------------------------------------------- Finger: auswählen, verschieben, Umriss zeichnen
const ray = new THREE.Raycaster();
function ndc(e) {
  const r = renderer.domElement.getBoundingClientRect();
  return new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
}
function hitShape(e, skip = null) {
  ray.setFromCamera(ndc(e), camera);
  const meshes = [...rt.values()].filter(r => r.mesh && r.node.visible && r.node.userData.uid !== skip).map(r => r.mesh);
  const h = ray.intersectObjects(meshes, false);
  // Körper vor Löchern: ein Loch im Inneren eines Körpers soll trotzdem antippbar sein → erstes Ergebnis nehmen
  return h[0] || null;
}
function planeHit(e, z) {
  ray.setFromCamera(ndc(e), camera);
  const p = new THREE.Vector3();
  return ray.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 0, 1), -z), p) ? p : null;
}

let drag = null, sketch = null;
const pointers = new Set();
function setupPointer() {
  const stage = $('#stage'), cv = renderer.domElement;
  stage.addEventListener('pointerdown', e => {
    if (e.target !== cv) return;
    pointers.add(e.pointerId);
    if (pointers.size > 1) { // zweiter Finger: Ziehen abbrechen, Ansicht zoomen
      if (drag?.moved) { const old = JSON.parse(drag.before); drag.list.forEach((s, i) => { s.pos = [...drag.start[i]]; const o = old.find(x => x.uid === s.uid); if (o?.face) s.face = o.face; applyTransform(rt.get(s.uid).node, s); }); }
      drag = null; controls.enabled = !sketch; return;
    }
    if (sketch) { e.preventDefault(); controls.enabled = false; sketchPoint(e, true); return; }
    if (S.facePick) { e.preventDefault(); e.stopPropagation(); facePick(e); return; }
    if (S.measure) { e.preventDefault(); measurePoint(e); drag = { tap: true, x: e.clientX, y: e.clientY, keep: true }; return; }
    if (S.result) { drag = { tap: true, x: e.clientX, y: e.clientY }; return; }
    const h = hitShape(e);
    if (!h) { drag = { tap: true, x: e.clientX, y: e.clientY }; return; }
    const id = h.object.userData.uid;
    controls.enabled = false;
    const moveIds = S.sel.includes(id) ? S.sel : [id];
    const list = moveIds.map(find).filter(Boolean);
    drag = { id, x: e.clientX, y: e.clientY, z: h.point.z, p0: h.point.clone(), list, start: list.map(s => [...s.pos]), before: JSON.stringify(S.design.shapes), moved: false };
    const fs = list.length === 1 && list[0].face;
    if (fs) { // angepinntes Teil: gleitet über seine Fläche statt über den Boden
      const pl = new THREE.Plane().setFromNormalAndCoplanarPoint(new THREE.Vector3(...fs.n).normalize(), new THREE.Vector3(...fs.pt));
      ray.setFromCamera(ndc(e), camera);
      const q = ray.ray.intersectPlane(pl, new THREE.Vector3());
      if (q) Object.assign(drag, { plane: pl, p0: q, fpt: [...fs.pt] });
    }
  }, { capture: true });
  addEventListener('pointermove', e => {
    if (sketch && sketch.drawing) { sketchPoint(e, false); return; }
    if (!drag || drag.tap) return;
    if (!drag.moved && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 7) return;
    if (!drag.moved) { drag.moved = true; if (!S.sel.includes(drag.id)) select([drag.id]); if (!drag.plane) drag.list.forEach(s => { delete s.face; }); }
    if (drag.plane) {
      ray.setFromCamera(ndc(e), camera);
      const q = ray.ray.intersectPlane(drag.plane, new THREE.Vector3());
      if (!q) return;
      const s = drag.list[0], { x, y } = faceBasis(s.face), d = q.sub(drag.p0);
      const u = snapV(d.dot(x)), v = snapV(d.dot(y));  // Raster gilt entlang der Fläche
      s.face.pt = new THREE.Vector3(...drag.fpt).addScaledVector(x, u).addScaledVector(y, v).toArray().map(round);
      orientOnFace(s); applyTransform(rt.get(s.uid).node, s);
      return;
    }
    const p = planeHit(e, drag.z);
    if (!p) return;
    const dx = snapV(p.x - drag.p0.x), dy = snapV(p.y - drag.p0.y);
    drag.list.forEach((s, i) => {
      s.pos[0] = round(drag.start[i][0] + dx); s.pos[1] = round(drag.start[i][1] + dy);
      applyTransform(rt.get(s.uid).node, s);
    });
    $('#p-x').value = fmt(drag.list[0].pos[0]); $('#p-y').value = fmt(drag.list[0].pos[1]);
  });
  const up = e => {
    pointers.delete(e.pointerId);
    if (sketch) { if (sketch.drawing) sketch.drawing = false; return; }
    const d = drag; drag = null;
    controls.enabled = true;
    if (!d) return;
    if (d.tap) { if (!d.keep && Math.hypot(e.clientX - d.x, e.clientY - d.y) < 7 && !S.multi) select([]); return; }
    if (d.moved) {
      if (d.before !== JSON.stringify(S.design.shapes)) { hist.undo.push(d.before); hist.redo = []; sync(); save(); }
      return;
    }
    // Tippen auf eine Form
    if (S.multi) select(S.sel.includes(d.id) ? S.sel.filter(x => x !== d.id) : [...S.sel, d.id]);
    else select([d.id]);
  };
  addEventListener('pointerup', up);
  addEventListener('pointercancel', up);
}

// ---------------------------------------------------------------- Auf eine Fläche setzen (Text/Logo an die Wand)
function startFacePick(s) {
  if (S.facePick === s.uid) { S.facePick = null; $('#face-bar').classList.add('hidden'); renderPanel(); return; }
  setResult(false);
  S.facePick = s.uid;
  $('#face-bar').classList.remove('hidden');
  renderPanel();
}
function facePick(e) {
  const s = find(S.facePick);
  S.facePick = null; $('#face-bar').classList.add('hidden');
  const h = s && hitShape(e, s.uid);
  if (!h || !h.face) { renderPanel(); toast('Keine Fläche getroffen – nochmal 📌 drücken und genau auf die Wand tippen.', true); return; }
  const n = h.face.normal.clone().transformDirection(h.object.matrixWorld).normalize();
  change(() => { s.face = { pt: h.point.toArray().map(round), n: n.toArray().map(v => round(v)) }; orientOnFace(s); });
  toast(s.hole ? 'Eingraviert ✓' : 'Auf die Fläche gesetzt ✓');
}
function faceExtent(s) { // Abstand der Unter- und Oberseite vom Bezugspunkt in lokaler Z-Richtung
  const g = rt.get(s.uid)?.mesh?.geometry;
  if (g?.boundingBox && rt.get(s.uid).key === geoKey(s)) return [-g.boundingBox.min.z, g.boundingBox.max.z];
  const t = (+(s.p?.sz) || (KIND[s.kind]?.p?.sz) || 2) / 2;
  return [t, t];
}
function faceBasis(f) { // x/y liegen in der Fläche (y zeigt nach oben bzw. hinten), n zeigt heraus
  const n = new THREE.Vector3(...f.n).normalize();
  const up = Math.abs(n.z) > 0.95 ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(0, 0, 1);
  let y = up.sub(n.clone().multiplyScalar(up.dot(n))).normalize();
  let x = new THREE.Vector3().crossVectors(y, n);
  const a = (f.spin || 0) * DEG;
  if (a) { const x2 = x.clone().multiplyScalar(Math.cos(a)).addScaledVector(y, Math.sin(a)); y = new THREE.Vector3().crossVectors(n, x2); x = x2; }
  return { x, y, n };
}
function orientOnFace(s) { // lokale Z-Achse zeigt aus der Fläche heraus, Schrift steht aufrecht
  const { x, y, n } = faceBasis(s.face), P = new THREE.Vector3(...s.face.pt);
  const eu = new THREE.Euler().setFromRotationMatrix(new THREE.Matrix4().makeBasis(x, y, n), 'XYZ');
  const [lo, hi] = faceExtent(s);
  // Körper 0,2 mm einsinken lassen (sicher verbunden), Loch 0,1 mm herausstehen lassen (sauber geschnitten); dazu der eigene Abstand
  P.addScaledVector(n, (s.hole ? -(hi - 0.1) : lo - 0.2) + (+s.face.off || 0));
  s.pos = P.toArray().map(round);
  s.rot = [eu.x, eu.y, eu.z].map(a => round(((a / DEG) % 360 + 360) % 360));
}

// ---------------------------------------------------------------- Muster, Spiegeln
function selCenter(list) {
  const boxes = list.map(boxOf);
  if (boxes.some(b => !b)) return null;
  return boxes.reduce((a, b) => a.union(b), new THREE.Box3()).getCenter(new THREE.Vector3());
}
function renderPattern() {
  const m = S.ptMode || 'row';
  $$('#pt-mode button').forEach(b => b.classList.toggle('on', b.dataset.pm === m));
  $('#pt-lin').classList.toggle('hidden', m === 'circle');
  $('#pt-circ').classList.toggle('hidden', m !== 'circle');
  $$('#pt-lin .pt-grid').forEach(el => el.classList.toggle('hidden', m !== 'grid'));
  $('#pt-note').textContent = m === 'circle' ? 'Die Kopien liegen auf einem Kreis, das Original ist eine davon (z. B. Lochkreis). Mitte des Kreises: Radius links vom Original.'
    : 'Abstand = von Mitte zu Mitte. Das Original bleibt, die Kopien kommen dazu.';
}
function makePattern() {
  const list = selShapes(), m = S.ptMode || 'row';
  const c = selCenter(list);
  if (!list.length || !c) return toast('Einen Moment – Formen werden noch geladen', true);
  const int = (id, lo, hi) => Math.max(lo, Math.min(hi, Math.round(+$(id).value || lo)));
  const num = id => parseFloat(String($(id).value).replace(',', '.')) || 0;
  const xf = [];  // Matrizen je Kopie (ohne das Original)
  if (m === 'circle') {
    const n = int('#pt-n', 2, 72), R = num('#pt-r'), rot = $('#pt-rot').checked;
    const ctr = new THREE.Vector3(c.x - R, c.y, 0);
    for (let k = 1; k < n; k++) {
      const a = k * 2 * Math.PI / n;
      if (rot) xf.push(new THREE.Matrix4().makeTranslation(ctr.x, ctr.y, 0).multiply(new THREE.Matrix4().makeRotationZ(a)).multiply(new THREE.Matrix4().makeTranslation(-ctr.x, -ctr.y, 0)));
      else xf.push(new THREE.Matrix4().makeTranslation(ctr.x + R * Math.cos(a) - c.x, ctr.y + R * Math.sin(a) - c.y, 0));
    }
  } else {
    const nx = int('#pt-nx', 1, 50), ny = m === 'grid' ? int('#pt-ny', 1, 50) : 1, dx = num('#pt-dx'), dy = num('#pt-dy');
    for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) if (i || j) xf.push(new THREE.Matrix4().makeTranslation(i * dx, j * dy, 0));
  }
  if (!xf.length) return toast('Anzahl größer als 1 wählen', true);
  if ((xf.length + 1) * list.length + S.design.shapes.length > 400) return toast('Das wären zu viele Teile (höchstens 400)', true);
  const copies = [];
  for (const M of xf) for (const s of list) {
    const k = withUids([JSON.parse(JSON.stringify(s))])[0];
    delete k.face;
    setMat(k, M.clone().multiply(mat(s)));
    copies.push(k);
  }
  change(() => S.design.shapes.push(...copies));
  closeModals();
  select([...list.map(x => x.uid), ...copies.map(x => x.uid)]);
  if (S.sel.length > 1) setMulti(true);
  toast(`${copies.length} Kopien erzeugt – mit ⊕ Gruppieren zusammenfassen`);
  setView(viewMode);
}
function mirrorSel(ax, copy) {
  const list = selShapes();
  const c = selCenter(list);
  if (!list.length || !c) return toast('Einen Moment – Formen werden noch geladen', true);
  const b = list.map(boxOf).reduce((a, x) => a.union(x), new THREE.Box3());
  const sc = [1, 1, 1]; sc[ax] = -1;
  const pc = c.clone(); if (copy) pc.setComponent(ax, b.max.getComponent(ax));  // Kopie: Spiegelebene an der Außenkante → direkt daneben
  const M = new THREE.Matrix4().makeTranslation(pc.x, pc.y, pc.z).multiply(new THREE.Matrix4().makeScale(...sc)).multiply(new THREE.Matrix4().makeTranslation(-pc.x, -pc.y, -pc.z));
  const out = list.map(s => (copy ? withUids([JSON.parse(JSON.stringify(s))])[0] : s));
  change(() => {
    out.forEach((k, i) => { delete k.face; setMat(k, M.clone().multiply(mat(list[i]))); });
    if (copy) S.design.shapes.push(...out);
  });
  closeModals();
  if (copy) { select([...list.map(x => x.uid), ...out.map(x => x.uid)]); setMulti(true); }
  toast(copy ? 'Gespiegelte Kopie erzeugt' : 'Gespiegelt');
}

// ---------------------------------------------------------------- Messen
let msObj = null;
function toggleMeasure(on = !S.measure) {
  S.measure = on ? { a: null } : null;
  $('#btn-measure').classList.toggle('on', on);
  $('#measure-bar').classList.toggle('hidden', !on);
  $('#ms-text').innerHTML = '📏 Tippe auf den <b>ersten Punkt</b> (Ecken rasten ein).';
  if (msObj) { scene.remove(msObj); msObj = null; }
  if (on) { setResult(false); select([]); }
}
function measurePoint(e) {
  const h = hitShape(e);
  let p = h ? h.point.clone() : planeHit(e, 0);
  if (!p) return;
  if (h?.face) { // nahe Ecke des getroffenen Dreiecks: einrasten
    const pos = h.object.geometry.attributes.position;
    const vs = [h.face.a, h.face.b, h.face.c].map(i => new THREE.Vector3().fromBufferAttribute(pos, i).applyMatrix4(h.object.matrixWorld));
    const near = vs.reduce((a, v) => (v.distanceTo(p) < a.distanceTo(p) ? v : a));
    if (near.distanceTo(p) < Math.max(1.5, camera.position.distanceTo(p) / 60)) p = near;
  }
  const m = S.measure;
  if (!m.a || m.b) { m.a = p; m.b = null; }
  else m.b = p;
  if (msObj) scene.remove(msObj);
  msObj = new THREE.Group();
  const dot = q => { const d = new THREE.Mesh(new THREE.SphereGeometry(Math.max(0.6, camera.position.distanceTo(q) / 200), 12, 8), new THREE.MeshBasicMaterial({ color: 0xf5c211, depthTest: false })); d.position.copy(q); d.renderOrder = 9; msObj.add(d); };
  dot(m.a);
  if (m.b) {
    dot(m.b);
    const ln = new THREE.Line(new THREE.BufferGeometry().setFromPoints([m.a, m.b]), new THREE.LineBasicMaterial({ color: 0xf5c211, depthTest: false }));
    ln.renderOrder = 9; msObj.add(ln);
    const d = m.b.clone().sub(m.a);
    S.measure.last = { d: d.length(), dx: Math.abs(d.x), dy: Math.abs(d.y), dz: Math.abs(d.z) };
    const f = v => fmt(v).replace('.', ',');
    $('#ms-text').innerHTML = `📏 <b>${f(d.length())} mm</b> &nbsp;<small>X ${f(Math.abs(d.x))} · Y ${f(Math.abs(d.y))} · Z ${f(Math.abs(d.z))}</small><br><small>Nochmal tippen = neue Messung</small>`;
  } else $('#ms-text').innerHTML = '📏 Jetzt den <b>zweiten Punkt</b> antippen.';
  scene.add(msObj);
}

// ---------------------------------------------------------------- Profil mit Maßen (Hochziehen oder Drehkörper)
function openProfile(mode) {
  if (sketch) stopSketch();
  setResult(false);
  renderProfile(mode);
  if (!$('#pf-pts').value.trim()) $('#pf-pts').value = mode === 'revolve' ? '0 ; 0\n15 ; 0\n15 ; 4\n6 ; 8\n6 ; 25\n0 ; 25' : '0 ; 0\n40 ; 0\n40 ; 10\n20 ; 25\n0 ; 10';
  openModal('m-prof');
}
function renderProfile(mode) {
  S.pfMode = mode;
  $$('#pf-mode button').forEach(b => b.classList.toggle('on', b.dataset.pf === mode));
  const rev = mode === 'revolve';
  $('#pf-lbl').firstChild.textContent = rev ? 'Profil, je Zeile ' : 'Punkte, je Zeile ';
  $('#pf-lbl b').textContent = rev ? 'Abstand zur Achse ; Höhe' : 'x ; y';
  $('#pf-hl').firstChild.textContent = rev ? 'Winkel °' : 'Höhe mm';
  if (rev && +$('#pf-h').value === 10) $('#pf-h').value = 360; else if (!rev && +$('#pf-h').value === 360) $('#pf-h').value = 10;
  $('#pf-note').textContent = rev ? 'Das Profil wird um die senkrechte Achse gedreht (z. B. Knopf, Rolle, Flansch, Vase). 360° = ganz herum.'
    : 'Der Umriss wird geschlossen (letzter Punkt zurück zum ersten) und hochgezogen.';
}
function finishProfile() {
  const pts = parsePts($('#pf-pts').value);
  if (pts.length < 3) return toast('Mindestens 3 Punkte, je Zeile „x ; y“', true);
  const v = parseFloat(String($('#pf-h').value).replace(',', '.'));
  let s;
  if (S.pfMode === 'revolve') {
    if (pts.some(([x]) => x < 0)) return toast('Beim Drehkörper darf der Abstand zur Achse nicht negativ sein', true);
    s = { uid: uid(), kind: 'revolve', hole: false, color: 1, pos: [0, 0, 0], rot: [0, 0, 0], p: { pts, angle: Math.min(360, Math.max(5, v || 360)) } };
  } else {
    const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
    const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2, h = Math.max(0.2, v || 10);
    s = { uid: uid(), kind: 'sketch', hole: false, color: 1, pos: [0, 0, h / 2], rot: [0, 0, 0], p: { sz: h, pts: pts.map(([x, y]) => [round(x - cx), round(y - cy)]) } };
  }
  closeModals();
  change(() => S.design.shapes.push(s));
  rt.get(s.uid).place = true;
  select([s.uid]);
}

// ---------------------------------------------------------------- Druckspiel
async function setFit() {
  closeModals();
  const v = await dialog('Druckspiel für Schraublöcher in mm (wird auf alle Durchmesser addiert, üblich 0,1–0,3):', { input: String(fitDefault()).replace('.', ','), okText: 'Übernehmen' });
  if (v === null) return;
  const f = parseFloat(String(v).replace(',', '.'));
  if (!(f >= 0 && f <= 2)) return toast('Bitte eine Zahl zwischen 0 und 2', true);
  try { localStorage.setItem('orca_cad_fit', String(f)); } catch (_) { /* egal */ }
  let n = 0;
  const walk = l => l.forEach(x => { if (x.kind === 'screw') { x.p.c = f; n++; } if (x.children) walk(x.children); });
  change(() => walk(S.design.shapes));
  toast(n ? `Druckspiel ${String(f).replace('.', ',')} mm für ${n} Schraubloch/-löcher übernommen` : `Druckspiel ${String(f).replace('.', ',')} mm gilt für neue Schraublöcher`);
}

// ---------------------------------------------------------------- Bild / Logo
async function addImage(f) {
  busy(true);
  let r;
  try {
    const fd = new FormData(); fd.append('file', f, f.name);
    r = await api('images', { method: 'POST', body: fd });
  } catch (err) { toast(err.message, true); return; } finally { busy(false); }
  const name = f.name.replace(/\.[^.]+$/, '').slice(0, 40) || 'Logo';
  const w = 40, sz = 1.5;
  let multi = false;
  if (r.colors.length > 1) multi = await chooseImageColors(r.colors);
  if (multi === null) return;
  let s;
  if (multi) {
    s = { uid: uid(), kind: 'group', name, img: r.ref, hole: false, color: 0, pos: [0, 0, sz / 2], rot: [0, 0, 0], p: { sx: w, sz },
      children: r.colors.map((c, i) => ({ uid: uid(), kind: 'image', hole: false, color: Math.min(i + 1, COLORS.length), pos: [0, 0, 0], rot: [0, 0, 0], p: { ref: r.ref, layer: i, sx: w, sz } })) };
  } else s = { uid: uid(), kind: 'image', name, hole: false, color: 1, pos: [0, 0, sz / 2], rot: [0, 0, 0], p: { ref: r.ref, layer: -1, sx: w, sz } };
  change(() => S.design.shapes.push(s));
  rt.get(s.uid).place = true;
  select([s.uid]);
  toast('Tipp: Mit 📌 setzt du das Logo an eine Wand.');
}
function chooseImageColors(colors) {
  return new Promise(res => {
    const m = $('#m-img');
    $('#img-sw').innerHTML = colors.map((c, i) => `<span class="sw" style="--c:${c.hex}">${i + 1}</span>`).join('');
    $('#img-multi').textContent = `Mehrfarbig (${colors.length} Farben)`;
    const done = v => { m.onclick = null; m.classList.add('hidden'); res(v); };
    m.onclick = e => { const b = e.target.closest('[data-img]'); if (b) done(b.dataset.img === 'multi' ? true : b.dataset.img === 'one' ? false : null); };
    openModal('m-img');
  });
}

function startSketch() {
  setResult(false); select([]);
  sketch = { pts: [], drawing: false };
  controls.enabled = false;
  setView('top');
  $('#sketch-bar').classList.remove('hidden');
  $('#bar').classList.add('hidden');
}
function stopSketch() {
  sketch = null;
  if (sketchLine) { scene.remove(sketchLine); sketchLine = null; }
  controls.enabled = true;
  $('#sketch-bar').classList.add('hidden');
  $('#bar').classList.remove('hidden');
}
function sketchPoint(e, start) {
  const p = planeHit(e, 0);
  if (!p) return;
  if (start) { sketch.pts = []; sketch.drawing = true; }
  const last = sketch.pts[sketch.pts.length - 1];
  if (last && Math.hypot(p.x - last[0], p.y - last[1]) < 0.8) return;
  sketch.pts.push([p.x, p.y]);
  if (sketchLine) scene.remove(sketchLine);
  const pts = sketch.pts.map(([x, y]) => new THREE.Vector3(x, y, 0.3));
  if (pts.length > 2) pts.push(pts[0]);
  sketchLine = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineBasicMaterial({ color: 0xf0a020 }));
  scene.add(sketchLine);
}
function rdp(pts, eps) { // Linie vereinfachen (Ramer-Douglas-Peucker)
  if (pts.length < 3) return pts;
  const [a, b] = [pts[0], pts[pts.length - 1]];
  let idx = 0, dmax = 0;
  const L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1e-9;
  for (let i = 1; i < pts.length - 1; i++) {
    const d = Math.abs((b[1] - a[1]) * pts[i][0] - (b[0] - a[0]) * pts[i][1] + b[0] * a[1] - b[1] * a[0]) / L;
    if (d > dmax) { dmax = d; idx = i; }
  }
  if (dmax <= eps) return [a, b];
  return [...rdp(pts.slice(0, idx + 1), eps).slice(0, -1), ...rdp(pts.slice(idx), eps)];
}
function finishSketch() {
  const pts = rdp(sketch?.pts || [], 0.4);
  if (pts.length < 3) return toast('Bitte einen Umriss zeichnen (Finger auf die Fläche und eine Form malen)', true);
  const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
  const cx = round(snapV((Math.min(...xs) + Math.max(...xs)) / 2)), cy = round(snapV((Math.min(...ys) + Math.max(...ys)) / 2));
  const h = Math.max(0.2, parseFloat($('#sk-h').value) || 10);
  stopSketch();
  const s = { uid: uid(), kind: 'sketch', hole: false, color: 1, pos: [cx, cy, h / 2], rot: [0, 0, 0],
    p: { sz: h, pts: pts.map(([x, y]) => [round(x - cx), round(y - cy)]) } };
  change(() => S.design.shapes.push(s));
  select([s.uid]);
  setView('iso');
}

// ---------------------------------------------------------------- Entwürfe, Senden, Export
async function openDesign(id) {
  const d = id ? await api('designs/' + id).catch(() => null) : null;
  S.design = d || await api('designs', { method: 'POST', json: { name: 'Neues Teil', shapes: [] } });
  // Rückgängig-Verlauf und der zuletzt an Orca gesendete Stand kommen vom Server: sie überstehen den Wechsel zu Orca
  const raw = JSON.stringify(S.design.shapes || []);
  const base = S.design.base ? JSON.stringify(S.design.base) : raw;
  S.design.shapes = withUidsKeep(S.design.shapes || []);
  S.openSnap = base === raw ? JSON.stringify(S.design.shapes) : base;
  hist.undo = (S.design.hist?.undo || []).map(x => JSON.stringify(x));
  hist.redo = (S.design.hist?.redo || []).map(x => JSON.stringify(x));
  delete S.design.hist; delete S.design.base;
  S.sel = [];
  try { localStorage.setItem('orca_cad_last', S.design.id); } catch (_) { /* egal */ }
  $('#d-name').textContent = S.design.name;
  for (const r of rt.values()) scene.remove(r.node);
  rt.clear();
  setResult(false);
  sync();
  setTimeout(() => setView('iso'), 600);
}
function withUidsKeep(list) { return list.map(s => ({ ...s, uid: s.uid || uid(), pos: s.pos || [0, 0, 0], rot: s.rot || [0, 0, 0], p: s.p || {}, children: s.children ? withUidsKeep(s.children) : undefined })); }

async function openDesigns() {
  const list = await api('designs').catch(() => []);
  $('#designs').innerHTML = list.map(d => `<div class="item" data-id="${esc(d.id)}"><span class="grow"><b>${esc(d.name)}</b><br><small class="note">${new Date(d.updated * 1000).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' })} · ${d.shapes} Formen</small></span>
    <button data-open>Öffnen</button><button class="ghost danger" data-del>🗑</button></div>`).join('') || '<div class="note">Noch keine Teile gespeichert.</div>';
  $$('#designs .item').forEach(el => {
    el.querySelector('[data-open]').onclick = async () => { await flushSave(); closeModals(); await openDesign(el.dataset.id); };
    el.querySelector('[data-del]').onclick = async () => {
      if (!(await dialog('Dieses Teil löschen?', { okText: 'Löschen' }))) return;
      await api('designs/' + el.dataset.id, { method: 'DELETE' });
      if (el.dataset.id === S.design.id) await openDesign(null);
      openDesigns();
    };
  });
  openModal('m-designs');
}

async function openSend() {
  if (!S.design.shapes.length) return toast('Noch nichts gebaut', true);
  $('#s-name').value = S.design.name;
  const sel = $('#s-target');
  if (ORCA) { sel.innerHTML = `<option value="${esc(ORCA)}">aus Orca geöffnet</option>`; $('#s-target-l').classList.add('hidden'); }
  else {
    sel.innerHTML = '<option value="">suche …</option>';
    $('#s-target-l').classList.remove('hidden');
    api('orca').then(list => {
      sel.innerHTML = list.map(o => `<option value="${esc(o.url)}">${esc(o.name || o.url)}</option>`).join('') || '<option value="">kein Orca Server gefunden</option>';
    }).catch(() => { sel.innerHTML = '<option value="">kein Orca Server gefunden</option>'; });
  }
  openModal('m-send');
}
async function sendGo() {
  const name = $('#s-name').value.trim() || S.design.name;
  const orca = $('#s-target').value;
  if (!orca && !ORCA) return toast('Kein Orca Server gefunden – „Als STL herunterladen“ geht immer.', true);
  busy(true);
  try {
    if (name !== S.design.name) { S.design.name = name; $('#d-name').textContent = name; }
    await flushSave();
    // ersetzt das Teil in Orca nur, wenn noch derselbe Entwurf offen ist, mit dem „Im CAD bearbeiten“ kam
    const replace = S.design.id === Q.get('design') ? REPLACE : '';
    const r = await api('send', { method: 'POST', json: { shapes: S.design.shapes, name, design: S.design.id, orca, replace } });
    // gesendet: dieser Stand ist jetzt in Orca – der Rückgängig-Verlauf beginnt beim nächsten Öffnen von vorne
    S.openSnap = JSON.stringify(S.design.shapes);
    hist.undo = []; hist.redo = [];
    $('#btn-undo').disabled = true; $('#btn-redo').disabled = true;
    await flushSave();
    closeModals();
    if (BACK) { toast('Gesendet – zurück zu Orca …'); setTimeout(goBack, 400); }
    else toast(`Gesendet${r.colors.length > 1 ? ` (${r.colors.length} Farben)` : ''} – liegt jetzt in Orca auf der Platte`);
  } catch (e) { toast(e.message, true); } finally { busy(false); }
}
// ---------------------------------------------------------------- Zurück zu Orca (Knopf und Zurück-Taste am Handy)
// Verlauf: Orca → CAD (+ ein eigener Eintrag, damit die Zurück-Taste erst fragt statt einfach zu gehen)
let atPushed = false;
const cameFromOrca = () => { try { return !!document.referrer && document.referrer.split('#')[0].split('?')[0] === BACK; } catch (_) { return false; } };
const dirty = () => JSON.stringify(S.design.shapes) !== S.openSnap;

function leave() {
  if (!BACK) return;
  if (!dirty()) return goBack();
  $('#lv-replace').classList.toggle('hidden', !(REPLACE && S.design.id === Q.get('design')));
  openModal('m-leave');
}
async function goBack() {
  await flushSave();
  if (cameFromOrca()) history.go(atPushed ? -2 : -1);  // dieselbe Orca-Seite wie vorher, kein Hin-und-her im Verlauf
  else location.replace(BACK);
}
function setupBack() {
  if (!BACK) return;
  history.pushState({ cad: 1 }, ''); atPushed = true;
  addEventListener('popstate', () => {
    atPushed = false;
    if (sketch) { stopSketch(); history.pushState({ cad: 1 }, ''); atPushed = true; return; }
    if ($$('.modal').some(m => !m.classList.contains('hidden'))) { closeModals(); history.pushState({ cad: 1 }, ''); atPushed = true; return; }
    leave();
  });
}

async function exportStl() {
  if (!S.design.shapes.length) return toast('Noch nichts gebaut', true);
  busy(true);
  try {
    const r = await api('export', { method: 'POST', json: { shapes: S.design.shapes, name: S.design.name } });
    location.href = r.url;
  } catch (e) { toast(e.message, true); } finally { busy(false); }
}

// ---------------------------------------------------------------- Bedienelemente
function openModal(id) { closeModals(); $('#' + id).classList.remove('hidden'); }
function closeModals() { $$('.modal').forEach(m => m.classList.add('hidden')); }

function bind() {
  const t = k => `<button data-kind="${k}"><b>${KIND[k].i}</b>${KIND[k].n}</button>`;
  const sec = (title, html) => `<div class="tiles-h">${title}</div>${html}`;
  $('#add-tiles').innerHTML =
    sec('Grundformen', ['box', 'cylinder', 'sphere', 'cone', 'halfsphere', 'tube', 'torus', 'wedge', 'pyramid', 'polygon', 'arc', 'shell', 'slot'].map(t).join('')) +
    sec('Schrift, Bild & Deko', t('text') + '<button data-kind="image"><b>🖼️</b>Bild/Logo</button>' + ['star', 'heart', 'arrow', 'gear'].map(t).join('')) +
    sec('Löcher & Schrauben', '<button data-kind="hole-cyl"><b>⊘</b>Bohrung</button><button data-kind="screw"><b>🔩</b>Schraubloch M2–M8</button><button data-kind="countersink"><b>⌵</b>Senkbohrung</button>') +
    sec('Mit Maßen zeichnen', '<button data-kind="prof"><b>📐</b>Profil hochziehen</button><button data-kind="revolve"><b>◍</b>Drehkörper</button>');
  $('#add-tiles').onclick = e => {
    const b = e.target.closest('[data-kind]'); if (!b) return;
    closeModals();
    if (b.dataset.kind === 'image') $('#imgfile').click();
    else if (b.dataset.kind === 'hole-cyl') addShape('cylinder', { hole: true, p: { sx: 5, sy: 5, sz: 30 } });
    else if (b.dataset.kind === 'countersink') addShape('countersink', { hole: true });
    else if (b.dataset.kind === 'screw') addShape('screw', { hole: true, p: { c: fitDefault() } });
    else if (b.dataset.kind === 'prof') openProfile('extrude');
    else if (b.dataset.kind === 'revolve') openProfile('revolve');
    else addShape(b.dataset.kind);
  };
  $('#tpl-tiles').onclick = e => {
    const f = e.target.closest('[data-folder]');
    if (f) { renderTplTiles(f.dataset.folder); return; }
    const b = e.target.closest('[data-tpl]'); if (!b) return;
    closeModals();
    addTemplate(S.templates.find(t => t.id === b.dataset.tpl));
  };
  document.addEventListener('click', async e => {
    const b = e.target.closest('[data-act]');
    if (!b) return;
    const a = b.dataset.act, s = selShapes()[0];
    if (a === 'close') closeModals();
    else if (a === 'add') { setResult(false); openModal('m-add'); }
    else if (a === 'templates') { setResult(false); renderTplTiles(''); openModal('m-tpl'); }
    else if (a === 'sketch') startSketch();
    else if (a === 'sk-cancel') stopSketch();
    else if (a === 'sk-clear') { if (sketch) { sketch.pts = []; if (sketchLine) { scene.remove(sketchLine); sketchLine = null; } } }
    else if (a === 'sk-done') finishSketch();
    else if (a === 'send') openSend();
    else if (a === 'send-go') sendGo();
    else if (a === 'menu') openModal('m-menu');
    else if (a === 'help') openModal('m-help');
    else if (a === 'new') { await flushSave(); closeModals(); await openDesign(null); }
    else if (a === 'designs') openDesigns();
    else if (a === 'stl-in') { closeModals(); $('#file').click(); }
    else if (a === 'stl-out') { closeModals(); exportStl(); }
    else if (a === 'back') leave();
    else if (a === 'lv-send') openSend();
    else if (a === 'lv-keep') { closeModals(); goBack(); }
    else if (a === 'lv-discard') { S.design.shapes = JSON.parse(S.openSnap); hist.undo = []; hist.redo = []; await flushSave(); closeModals(); goBack(); }
    else if (a === 'lv-stay') { closeModals(); if (BACK && !atPushed) { history.pushState({ cad: 1 }, ''); atPushed = true; } }
    else if (a === 'rename') { const n = await dialog('Name des Teils:', { input: S.design.name, okText: 'Umbenennen' }); if (n) { S.design.name = n.slice(0, 60); $('#d-name').textContent = S.design.name; save(); } }
    else if (a === 'undo') undoRedo(hist.undo, hist.redo);
    else if (a === 'redo') undoRedo(hist.redo, hist.undo);
    else if (a === 'multi') { setMulti(!S.multi); if (!S.multi && S.sel.length > 1) select([S.sel[S.sel.length - 1]]); }
    else if (a === 'view') setView(viewMode === 'iso' ? 'top' : 'iso');
    else if (a === 'fit') setView(viewMode);
    else if (a === 'snap') { const opts = [1, 0.5, 5, 10, 0]; S.snap = opts[(opts.indexOf(S.snap) + 1) % opts.length]; $('#snap-l').textContent = S.snap ? `${String(S.snap).replace('.', ',')} mm` : 'aus'; }
    else if (a === 'result') setResult(!S.result);
    else if (a === 'panel-toggle') $('#panel').classList.toggle('collapsed');
    else if (a === 'dup') duplicate();
    else if (a === 'del') del();
    else if (a === 'group') groupSel();
    else if (a === 'ungroup') ungroup();
    else if (a === 'align') openAlign(false);
    else if (a === 'pattern') { if (selShapes().length) { renderPattern(); openModal('m-pattern'); } }
    else if (a === 'pt-go') makePattern();
    else if (a === 'mirror') { if (selShapes().length) openModal('m-mirror'); }
    else if (a === 'measure') toggleMeasure();
    else if (a === 'ms-done') toggleMeasure(false);
    else if (a === 'prof') openProfile('extrude');
    else if (a === 'pf-go') finishProfile();
    else if (a === 'fit-set') setFit();
    else if (a === 'align1') openAlign(true);
    else if (a === 'tools') { const n = selShapes().length; $$('#m-tools .t1').forEach(b => b.classList.toggle('hidden', n !== 1)); openModal('m-tools'); }
    else if (a === 'align-t') openAlign(selShapes().length < 2);
    else if (s?.face && a === 'face-off') { change(() => { delete s.face; }); toast('Gelöst – das Teil bewegt sich wieder frei'); }
    else if (s?.face && (a === 'rot-l' || a === 'rot-r' || a === 'rot-90')) { // angepinnt: auf der Fläche drehen
      const d = a === 'rot-l' ? -15 : a === 'rot-r' ? 15 : 90;
      change(() => { s.face.spin = (((s.face.spin || 0) + d) % 360 + 360) % 360; orientOnFace(s); });
    }
    else if (s && (a === 'rot-l' || a === 'rot-r' || a === 'rot-90')) {
      const d = a === 'rot-l' ? -15 : a === 'rot-r' ? 15 : 90;
      const r = rt.get(s.uid); const b0 = bottom(s);
      change(() => { delete s.face; s.rot[2] = ((s.rot[2] + d) % 360 + 360) % 360; });
      if (b0 != null && r) { applyTransform(r.node, s); const b1 = bottom(s); if (b1 != null) { s.pos[2] = round(s.pos[2] + b0 - b1); applyTransform(r.node, s); renderPanel(); } }
    }
    else if (s && a === 'floor') { const b0 = bottom(s); if (b0 != null) change(() => { delete s.face; s.pos[2] = round(s.pos[2] - b0); }); }
    else if (s && a === 'face') { closeModals(); startFacePick(s); }
    else if (a === 'face-cancel') { S.facePick = null; $('#face-bar').classList.add('hidden'); renderPanel(); }
  });
  $('#pt-mode').addEventListener('click', e => { const b = e.target.closest('[data-pm]'); if (b) { S.ptMode = b.dataset.pm; renderPattern(); } });
  $('#pf-mode').addEventListener('click', e => { const b = e.target.closest('[data-pf]'); if (b) renderProfile(b.dataset.pf); });
  $('#m-mirror').addEventListener('click', e => { const b = e.target.closest('[data-mi]'); if (b) mirrorSel(+b.dataset.mi, $('#mi-copy').checked); });
  $('#m-align').addEventListener('click', e => {
    const r = e.target.closest('[data-ref]');
    if (r) { S.alRef = r.dataset.ref; renderAlign(); return; }
    const b = e.target.closest('[data-al]'); if (b) align(b.dataset.al);
  });
  $('#p-hr').addEventListener('input', () => heightInput(false));
  $('#p-hr').addEventListener('change', () => heightInput(true));
  $('#p-foff').addEventListener('change', e => {
    const s = selShapes()[0], v = parseFloat(e.target.value); if (!s?.face || isNaN(v)) return renderPanel();
    change(() => { s.face.off = Math.max(-100, Math.min(100, v)); orientOnFace(s); });
  });
  $$('#p-type button').forEach(b => b.addEventListener('click', () => {
    const s = selShapes()[0]; if (!s) return;
    change(() => { s.hole = b.dataset.type === 'hole'; if (s.face) orientOnFace(s); });
  }));
  $('#p-colors').addEventListener('click', e => {
    const b = e.target.closest('[data-col]'); const s = selShapes()[0]; if (!b || !s) return;
    change(() => { s.color = +b.dataset.col; });
  });
  $('#p-params').addEventListener('change', e => {
    const k = e.target.dataset.k; const s = selShapes()[0]; if (!k || !s) return;
    setParam(s, k, e.target.value);
  });
  const posField = (id, fn) => $(id).addEventListener('change', e => {
    const s = selShapes()[0]; const v = parseFloat(e.target.value); if (!s || isNaN(v)) return renderPanel();
    change(() => { delete s.face; fn(s, v); });
  });
  posField('#p-x', (s, v) => { s.pos[0] = v; });
  posField('#p-y', (s, v) => { s.pos[1] = v; });
  posField('#p-z', (s, v) => { const b = bottom(s); if (b != null) s.pos[2] = round(s.pos[2] + v - b); });
  ['rx', 'ry', 'rz'].forEach((k, i) => posField('#p-' + k, (s, v) => { s.rot[i] = ((v % 360) + 360) % 360; }));
  // Vorlagen-Regler
  const tpl = $('#p-tpl');
  tpl.addEventListener('input', e => {
    const s = selShapes()[0]; if (!s?.tpl) return;
    const k = e.target.dataset.tk || e.target.dataset.tn; if (!k) return;
    const d = S.templates.find(t => t.id === s.tpl.id).params.find(x => x.k === k);
    if (d.type === 'text') { templateInput(s, k, e.target.value, false); return; }
    if (d.type === 'check') { templateInput(s, k, e.target.checked ? 1 : 0, true); return; }
    const v = parseFloat(e.target.value); if (isNaN(v)) return;
    templateInput(s, k, Math.min(d.max, Math.max(d.min, v)), false);
  });
  tpl.addEventListener('click', e => {
    const b = e.target.closest('[data-tc]'); const s = selShapes()[0]; if (!b || !s?.tpl) return;
    tpl.querySelectorAll(`[data-tc="${b.dataset.tc}"]`).forEach(x => x.classList.toggle('on', x === b));
    templateInput(s, b.dataset.tc, +b.dataset.v, true);
  });
  $('#imgfile').addEventListener('change', e => { const f = e.target.files[0]; e.target.value = ''; if (f) addImage(f); });
  $('#file').addEventListener('change', async e => {
    const f = e.target.files[0]; e.target.value = '';
    if (!f) return;
    busy(true);
    try {
      const fd = new FormData(); fd.append('file', f, f.name);
      const r = await api('meshes', { method: 'POST', body: fd });
      const s = { ...r.shape, uid: uid(), name: f.name.replace(/\.stl$/i, '') };
      change(() => S.design.shapes.push(s));
      rt.get(s.uid).place = true;
      select([s.uid]);
    } catch (err) { toast(err.message, true); } finally { busy(false); }
  });
  addEventListener('keydown', e => {
    if (e.target.matches('input, textarea, select')) return;
    if ((e.ctrlKey || e.metaKey) && e.key === 'z') { e.preventDefault(); undoRedo(hist.undo, hist.redo); }
    else if ((e.ctrlKey || e.metaKey) && e.key === 'y') { e.preventDefault(); undoRedo(hist.redo, hist.undo); }
    else if (e.key === 'Delete' || e.key === 'Backspace') del();
  });
  if (!BACK) $('#btn-back').classList.add('hidden');
}

async function boot() {
  init3d();
  bind();
  setupPointer();
  setupBack();
  try {
    const [info, tpls] = await Promise.all([api('info'), api('templates')]);
    $('#ver').textContent = `Orca CAD ${info.version}`;
    S.templates = tpls;
    renderTplTiles('');
  } catch (e) { toast('Server nicht erreichbar: ' + e.message, true); return; }
  let last = null;
  try { last = localStorage.getItem('orca_cad_last'); } catch (_) { /* egal */ }
  await openDesign(Q.get('design') || last);
  try { if (!localStorage.getItem('orca_cad_seen')) { openModal('m-help'); localStorage.setItem('orca_cad_seen', '1'); } } catch (_) { /* egal */ }
}

boot();
