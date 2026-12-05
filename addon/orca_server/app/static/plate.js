// Vorbereiten: 3D-Druckplatte mit Modellen (verschieben, drehen, skalieren, anordnen)
import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';
import { STLLoader } from './vendor/STLLoader.js';
import { $, api, S, saveState, toast } from './core.js';

const DEG = Math.PI / 180;
let renderer, scene, camera, controls, bedGroup;
let bed = { w: 256, d: 256, h: 256, poly: [[0, 0], [256, 0], [256, 256], [0, 256]], exclude: [] };
export const objects = []; // {uid, id, name, mesh, x, y, rx, ry, rz, s, plate, extruder, settings}
let selected = null;
export const plates = { count: 1, active: 0 };
let slotColors = ['#00a896'];
const onPlate = () => objects.filter(o => o.plate === plates.active);
// Abstandsbereiche für "Objekt für Objekt" (wie OrcaSlicer: Freiraum-Radius und Höhe bis zur X-Achse)
const clear = { on: false, r: 65, rod: 36, lid: 120 };
let clearGroup = null;
const loader = new STLLoader();
const geoCache = new Map();
const matNormal = new THREE.MeshStandardMaterial({ color: 0x00a896, roughness: .55, metalness: .05 });
const matSel = new THREE.MeshStandardMaterial({ color: 0x3fe0c8, roughness: .45, emissive: 0x0a3a34 });
const matOut = new THREE.MeshStandardMaterial({ color: 0xd04a40, roughness: .55 });

export function initPlate() {
  const canvas = $('#plate-canvas');
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  scene = new THREE.Scene();
  scene.background = new THREE.Color(0x1b1e21);
  camera = new THREE.PerspectiveCamera(40, 1, 1, 5000);
  camera.up.set(0, 0, 1);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x404850, 1.6));
  const dl = new THREE.DirectionalLight(0xffffff, 1.6);
  dl.position.set(-200, -300, 500);
  scene.add(dl);
  controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true;
  controls.screenSpacePanning = true;
  bedGroup = new THREE.Group();
  scene.add(bedGroup);
  clearGroup = new THREE.Group();
  scene.add(clearGroup);
  buildBed();
  setView('iso');
  new ResizeObserver(resize).observe(canvas.parentElement);
  setupPointer(canvas);
  bindPanel();
  (function loop() {
    requestAnimationFrame(loop);
    if (!canvas.offsetParent) return;
    controls.update();
    renderer.render(scene, camera);
  })();
}

function resize() {
  const el = renderer.domElement.parentElement;
  const w = el.clientWidth, h = el.clientHeight;
  if (!w || !h) return;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}

const parsePts = v => (Array.isArray(v) ? v : String(v || '').split(','))
  .map(p => String(p).split('x').map(Number)).filter(p => p.length === 2 && !p.some(isNaN));

export function setMachine(values) {
  const poly = parsePts(values.printable_area);
  if (poly.length >= 3) {
    const xs = poly.map(p => p[0]), ys = poly.map(p => p[1]);
    bed = { poly, w: Math.max(...xs) - Math.min(...xs), d: Math.max(...ys) - Math.min(...ys),
      minx: Math.min(...xs), miny: Math.min(...ys), h: Number(values.printable_height) || 250,
      exclude: parsePts(values.bed_exclude_area) };
  }
  buildBed();
  objects.forEach(updateObject);
}

function buildBed() {
  bedGroup.clear();
  const minx = bed.minx || 0, miny = bed.miny || 0;
  const shape = new THREE.Shape(bed.poly.map(p => new THREE.Vector2(p[0], p[1])));
  const plate = new THREE.Mesh(new THREE.ShapeGeometry(shape), new THREE.MeshStandardMaterial({ color: 0x30363c, roughness: .9 }));
  plate.position.z = -0.3;
  bedGroup.add(plate);
  const grid = [];
  for (let x = Math.ceil(minx / 10) * 10; x <= minx + bed.w; x += 10) grid.push(x, miny, 0, x, miny + bed.d, 0);
  for (let y = Math.ceil(miny / 10) * 10; y <= miny + bed.d; y += 10) grid.push(minx, y, 0, minx + bed.w, y, 0);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(grid, 3));
  bedGroup.add(new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0x454d55 })));
  if (bed.exclude.length >= 3) {
    const ex = new THREE.Mesh(new THREE.ShapeGeometry(new THREE.Shape(bed.exclude.map(p => new THREE.Vector2(p[0], p[1])))),
      new THREE.MeshBasicMaterial({ color: 0x7a3030, transparent: true, opacity: .7 }));
    ex.position.z = 0.05;
    bedGroup.add(ex);
  }
  const box = new THREE.Box3(new THREE.Vector3(minx, miny, 0), new THREE.Vector3(minx + bed.w, miny + bed.d, bed.h));
  bedGroup.add(new THREE.Box3Helper(box, 0x3a4248));
  const ax = new THREE.AxesHelper(20);
  ax.position.set(minx, miny, 0.1);
  bedGroup.add(ax);
}

export function setView(v) {
  const cx = (bed.minx || 0) + bed.w / 2, cy = (bed.miny || 0) + bed.d / 2;
  controls.target.set(cx, cy, 0);
  const r = Math.max(bed.w, bed.d);
  if (v === 'top') camera.position.set(cx, cy - 0.01, r * 1.9);
  else camera.position.set(cx - r * 0.15, cy - r * 1.35, r * 1.05);
  controls.update();
}

// ---------------------------------------------------------------- Objekte
async function geometry(id) {
  if (!geoCache.has(id)) {
    geoCache.set(id, (async () => {
      const r = await fetch('api/models/' + id + '/mesh');
      if (!r.ok) throw new Error('Modell fehlt auf dem Server');
      const g = loader.parse(await r.arrayBuffer());
      g.computeVertexNormals();
      g.computeBoundingBox();
      g.userData.faceExt = null;
      try {
        const info = await (await fetch('api/models/' + id + '/info')).json();
        if (info.painted) g.userData.faceExt = new Uint8Array(await (await fetch('api/models/' + id + '/colors')).arrayBuffer());
      } catch (_) { /* ohne Farben */ }
      return g;
    })());
  }
  return geoCache.get(id);
}

function paintGeometry(geo, objExt) {
  // Vertex-Farben je Dreieck aus der Bemalung (0 = Objekt-Filament)
  const fe = geo.userData.faceExt;
  if (!fe) return false;
  const n = geo.attributes.position.count;
  const col = new Float32Array(n * 3);
  const c = new THREE.Color();
  for (let f = 0; f < n / 3; f++) {
    const e = fe[f] || objExt;
    c.set(slotColors[(e - 1) % slotColors.length] || '#00a896');
    for (let k = 0; k < 3; k++) col.set([c.r, c.g, c.b], (f * 3 + k) * 3);
  }
  geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
  return true;
}

function colorObject(o) {
  const painted = !!o.mesh.geometry.userData.faceExt;
  if (painted) paintGeometry(o.mesh.geometry, o.extruder);
  const base = painted ? '#ffffff' : (slotColors[(o.extruder - 1) % slotColors.length] || '#00a896');
  const m = o.mesh.material;
  m.vertexColors = painted;
  m.color.set(base);
  m.emissive.set(!o.inside ? 0x7a1010 : (o === selected ? 0x1d6b60 : 0x000000));
  m.needsUpdate = true;
}

export function setSlots(colors) {
  slotColors = colors.length ? colors : ['#00a896'];
  objects.forEach(o => { if (o.extruder > slotColors.length) o.extruder = 1; colorObject(o); });
  if (selected) fillPanel();
}

export async function addObject(info, place = null) {
  const geo = await geometry(info.id);
  const mesh = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: 0x00a896, roughness: .55, metalness: .05 }));
  const o = { uid: crypto.randomUUID ? crypto.randomUUID() : String(Math.random()), id: info.id, name: info.name, mesh,
    x: (bed.minx || 0) + bed.w / 2, y: (bed.miny || 0) + bed.d / 2, rx: 0, ry: 0, rz: 0, s: 100,
    plate: plates.active, extruder: info.extruder || 1, settings: {}, ...(place || {}) };
  if (o.plate >= plates.count) plates.count = o.plate + 1;
  mesh.userData.obj = o;
  scene.add(mesh);
  objects.push(o);
  updateObject(o);
  $('#drop-hint').classList.toggle('hidden', objects.length > 0);
  if (!place) { findFreeSpot(o); persist(); }
  showPlate();
  return o;
}

function updateObject(o) {
  const m = o.mesh;
  m.rotation.set(o.rx * DEG, o.ry * DEG, o.rz * DEG, 'XYZ');
  m.scale.setScalar(o.s / 100);
  m.position.set(o.x, o.y, 0);
  m.updateMatrixWorld(true);
  const bb = new THREE.Box3().setFromObject(m);
  m.position.z = -bb.min.z; // immer auf der Platte
  m.updateMatrixWorld(true);
  bb.setFromObject(m);
  o.bbox = bb;
  const inside = bb.min.x >= (bed.minx || 0) - 0.01 && bb.min.y >= (bed.miny || 0) - 0.01 &&
    bb.max.x <= (bed.minx || 0) + bed.w + 0.01 && bb.max.y <= (bed.miny || 0) + bed.d + 0.01 && bb.max.z <= bed.h + 0.01;
  o.inside = inside;
  colorObject(o);
  refreshClearance();
  if (o === selected) fillPanel();
}

export function setClearance(c) {
  Object.assign(clear, c);
  refreshClearance();
  if (selected) fillPanel();
}

function roundedRect(x0, y0, x1, y1, r, z) {
  const pts = [];
  const c = [[x1 - r, y1 - r, 0], [x0 + r, y1 - r, 90], [x0 + r, y0 + r, 180], [x1 - r, y0 + r, 270]];
  for (const [cx, cy, a0] of c)
    for (let a = 0; a <= 90; a += 10) pts.push(new THREE.Vector3(cx + r * Math.cos((a0 + a) * DEG), cy + r * Math.sin((a0 + a) * DEG), z));
  pts.push(pts[0].clone());
  return new THREE.BufferGeometry().setFromPoints(pts);
}

function refreshClearance() {
  if (!clearGroup) return;
  clearGroup.clear();
  objects.forEach(o => (o.conflict = ''));
  const objects_ = objects;
  { const objects = objects_.filter(o => o.plate === plates.active);
  const note = $('#clear-note');
  if (!clear.on) { note && note.classList.add('hidden'); if (selected && selected.bbox) fillPanel(); return; }
  const h = clear.r / 2;
  // Abstand: jedes Teil bekommt einen Bereich von Radius/2 um seine Grundfläche – überschneiden sich zwei Bereiche, kollidiert der Kopf
  for (let i = 0; i < objects.length; i++)
    for (let j = i + 1; j < objects.length; j++) {
      const a = objects[i].bbox, b = objects[j].bbox;
      const dx = Math.max(0, Math.max(a.min.x, b.min.x) - Math.min(a.max.x, b.max.x));
      const dy = Math.max(0, Math.max(a.min.y, b.min.y) - Math.min(a.max.y, b.max.y));
      if (Math.hypot(dx, dy) < clear.r) { objects[i].conflict = objects[j].conflict = 'zu nah an einem anderen Teil'; }
    }
  // Höhe: nur ein Teil darf höher sein als der Freiraum bis zur X-Achse (es wird zuletzt gedruckt)
  const tall = objects.filter(o => o.bbox.max.z > clear.rod + 0.01);
  if (tall.length > 1) tall.forEach(o => (o.conflict = o.conflict || `höher als ${clear.rod} mm (nur ein Teil darf so hoch sein)`));
  objects.forEach(o => { if (o.bbox.max.z > clear.lid) o.conflict = `höher als ${clear.lid} mm`; });
  for (const o of objects) {
    const b = o.bbox;
    const col = o.conflict ? 0xe5534b : 0xf0a020;
    const g = roundedRect(b.min.x - h, b.min.y - h, b.max.x + h, b.max.y + h, h, 0.4);
    clearGroup.add(new THREE.Line(g, new THREE.LineBasicMaterial({ color: col })));
    const fill = new THREE.Mesh(new THREE.ShapeGeometry(new THREE.Shape(g.attributes.position.array.length
      ? [...Array(g.attributes.position.count).keys()].map(k => new THREE.Vector2(g.attributes.position.getX(k), g.attributes.position.getY(k))) : [])),
      new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: 0.12, depthWrite: false }));
    fill.position.z = 0.2;
    clearGroup.add(fill);
  }
  // Ebene der X-Achse (Freiraumhöhe)
  const plane = new THREE.Mesh(new THREE.PlaneGeometry(bed.w, bed.d),
    new THREE.MeshBasicMaterial({ color: tall.length > 1 ? 0xe5534b : 0xf0a020, transparent: true, opacity: 0.07, side: THREE.DoubleSide, depthWrite: false }));
  plane.position.set((bed.minx || 0) + bed.w / 2, (bed.miny || 0) + bed.d / 2, clear.rod);
  clearGroup.add(plane);
  const n = objects.filter(o => o.conflict).length;
  if (selected && selected.bbox) fillPanel();
  noteClear(n, tall_count(objects));
  }
}

function tall_count(list) { return list.filter(o => o.bbox.max.z > clear.rod + 0.01).length; }

function noteClear(n) {
  const note = $('#clear-note');
  if (note) {
    note.classList.remove('hidden');
    note.className = 'note ' + (n ? 'err' : 'ok');
    note.textContent = `„Objekt für Objekt“ aktiv: Abstandsbereich ${clear.r} mm, X-Achse bei ${clear.rod} mm. ` +
      (n ? `⚠ ${n} Teil(e) kollidieren (rot markiert).` : 'Keine Kollision erkannt ✔');
  }
}

function findFreeSpot(o) {
  // erstes freies Rasterfeld neben vorhandenen Objekten
  const size = o.bbox.getSize(new THREE.Vector3());
  const step = Math.max(size.x, size.y) + 6;
  const minx = (bed.minx || 0) + size.x / 2 + 3, miny = (bed.miny || 0) + size.y / 2 + 3;
  const cands = [[(bed.minx || 0) + bed.w / 2, (bed.miny || 0) + bed.d / 2]];
  for (let y = miny; y <= (bed.miny || 0) + bed.d - size.y / 2; y += step)
    for (let x = minx; x <= (bed.minx || 0) + bed.w - size.x / 2; x += step) cands.push([x, y]);
  for (const [x, y] of cands) {
    o.x = x; o.y = y;
    updateObject(o);
    if (!objects.some(p => p !== o && p.plate === o.plate && p.bbox.intersectsBox(o.bbox))) return;
  }
}

export function arrange() {
  if (!objects.length) return;
  const gap = clear.on ? clear.r + 2 : 4;
  const bx = bed.minx || 0, by = bed.miny || 0;
  // freie Flächen; die Sperrfläche (bed_exclude_area) wird als Hindernis behandelt
  let free = [[bx, by, bed.w, bed.d]];
  const cut = (x, y, w, h) => {
    const nf = [];
    for (const f of free) {
      const [fx, fy, fw, fh] = f;
      if (x >= fx + fw || x + w <= fx || y >= fy + fh || y + h <= fy) { nf.push(f); continue; }
      if (x > fx) nf.push([fx, fy, x - fx, fh]);
      if (x + w < fx + fw) nf.push([x + w, fy, fx + fw - x - w, fh]);
      if (y > fy) nf.push([fx, fy, fw, y - fy]);
      if (y + h < fy + fh) nf.push([fx, y + h, fw, fy + fh - y - h]);
    }
    free = nf.filter((p, i) => !nf.some((q, j) => j !== i && p[0] >= q[0] && p[1] >= q[1] &&
      p[0] + p[2] <= q[0] + q[2] && p[1] + p[3] <= q[1] + q[3] && (j < i || p.join() !== q.join())));
  };
  if (bed.exclude.length >= 3) {
    const xs = bed.exclude.map(p => p[0]), ys = bed.exclude.map(p => p[1]);
    cut(Math.min(...xs) - gap / 2, Math.min(...ys) - gap / 2, Math.max(...xs) - Math.min(...xs) + gap, Math.max(...ys) - Math.min(...ys) + gap);
  }
  const items = onPlate().map(o => ({ o, s: o.bbox.getSize(new THREE.Vector3()) }))
    .sort((p, q) => Math.max(q.s.x, q.s.y) * Math.min(q.s.x, q.s.y) - Math.max(p.s.x, p.s.y) * Math.min(p.s.x, p.s.y));
  const rest = [];
  for (const it of items) {
    let best = null;
    for (const rot of [0, 1]) {
      const w = (rot ? it.s.y : it.s.x) + gap, h = (rot ? it.s.x : it.s.y) + gap;
      for (const f of free) {
        if (w <= f[2] + gap + 0.01 && h <= f[3] + gap + 0.01) {
          const sc = Math.min(f[2] - w, f[3] - h);
          if (!best || sc < best.sc) best = { sc, f, w, h, rot };
        }
      }
    }
    if (!best) { rest.push(it); continue; }
    if (best.rot) { it.o.rz = (it.o.rz + 90) % 360; updateObject(it.o); }
    const s2 = it.o.bbox.getSize(new THREE.Vector3()), c = it.o.bbox.getCenter(new THREE.Vector3());
    it.o.x += best.f[0] + s2.x / 2 - c.x;
    it.o.y += best.f[1] + s2.y / 2 - c.y;
    updateObject(it.o);
    cut(best.f[0], best.f[1], best.w, best.h);
  }
  // was nicht passt: auf die nächste Platte (wird dort ebenfalls angeordnet)
  const placed = items.length - rest.length;
  if (rest.length && placed === 0) {
    toast('Ein Teil ist größer als die Druckplatte', true);
    persist();
    return;
  }
  if (rest.length) {
    const cur = plates.active;
    for (const it of rest) it.o.plate = cur + 1;
    plates.count = Math.max(plates.count, cur + 2);
    plates.active = cur + 1;
    arrange(true);
    plates.active = cur;
  }
  showPlate();
  persist();
  if (!arguments[0]) toast(rest.length ? `Verteilt auf ${plates.count} Platten` : `${placed} Teile angeordnet`);
}

export function showPlate(idx = plates.active) {
  plates.active = Math.max(0, Math.min(idx, plates.count - 1));
  objects.forEach(o => (o.mesh.visible = o.plate === plates.active));
  if (selected && selected.plate !== plates.active) select(null);
  refreshClearance();
  const tabs = $('#plate-tabs');
  if (!tabs) return;
  const counts = Array.from({ length: plates.count }, (_, i) => objects.filter(o => o.plate === i).length);
  tabs.innerHTML = counts.map((n, i) => `<button data-plate="${i}" class="${i === plates.active ? 'on' : ''}">Platte ${i + 1}<small>${n} Teile</small></button>`).join('') +
    '<button data-plate="new" title="Neue Platte">＋</button>' +
    (plates.count > 1 && counts[plates.active] === 0 ? '<button data-plate="del" title="Leere Platte entfernen">🗑</button>' : '');
  tabs.querySelectorAll('button').forEach(b => b.onclick = () => {
    const v = b.dataset.plate;
    if (v === 'new') { plates.count++; showPlate(plates.count - 1); }
    else if (v === 'del') {
      objects.forEach(o => { if (o.plate > plates.active) o.plate--; });
      plates.count--; showPlate(plates.active - 1 < 0 ? 0 : plates.active - 1); persist();
    } else showPlate(+v);
  });
}

export function select(o) {
  const prev = selected;
  selected = o;
  if (prev) updateObject(prev);
  if (o) updateObject(o);
  $('#object-panel').classList.toggle('hidden', !o);
  if (o) fillPanel();
}

function fillPanel() {
  const o = selected;
  $('#obj-name').textContent = o.name;
  $('#obj-x').value = o.x.toFixed(1); $('#obj-y').value = o.y.toFixed(1); $('#obj-s').value = Math.round(o.s * 10) / 10;
  $('#obj-rx').value = o.rx; $('#obj-ry').value = o.ry; $('#obj-rz').value = o.rz;
  const s = o.bbox.getSize(new THREE.Vector3());
  const fs = $('#obj-ext');
  if (fs) {
    fs.innerHTML = slotColors.map((c, i) => `<button data-ext="${i + 1}" class="${o.extruder === i + 1 ? 'on' : ''}" style="--c:${c}"><i></i>${i + 1}</button>`).join('');
    fs.querySelectorAll('button').forEach(b => b.onclick = () => { o.extruder = +b.dataset.ext; colorObject(o); fillPanel(); persist(); });
    $('#obj-painted').classList.toggle('hidden', !o.mesh.geometry.userData.faceExt);
  }
  for (const el of document.querySelectorAll('[data-oset]')) {
    const k = el.dataset.oset;
    el.value = o.settings[k] ?? '';
  }
  const ps = $('#obj-plate');
  if (ps) {
    ps.innerHTML = Array.from({ length: plates.count + 1 }, (_, i) => `<option value="${i}">${i < plates.count ? 'Platte ' + (i + 1) : 'Neue Platte'}</option>`).join('');
    ps.value = o.plate;
  }
  $('#obj-size').textContent = `Größe: ${s.x.toFixed(1)} × ${s.y.toFixed(1)} × ${s.z.toFixed(1)} mm` + (o.inside ? '' : '  ⚠ außerhalb der Platte') +
    (o.conflict ? `  ⚠ Kollision: ${o.conflict}` : '');
}

function bindPanel() {
  for (const el of document.querySelectorAll('[data-oset]')) {
    el.addEventListener('change', () => {
      if (!selected) return;
      const k = el.dataset.oset;
      if (el.value === '') delete selected.settings[k]; else selected.settings[k] = el.value;
      persist();
      fillPanel();
    });
  }
  const ps = $('#obj-plate');
  if (ps) ps.addEventListener('change', () => {
    if (!selected) return;
    const p = +ps.value;
    selected.plate = p;
    if (p >= plates.count) plates.count = p + 1;
    const o = selected;
    findFreeSpot(o);
    select(null);
    showPlate(p);
    persist();
  });
  const map = { 'obj-x': 'x', 'obj-y': 'y', 'obj-s': 's', 'obj-rx': 'rx', 'obj-ry': 'ry', 'obj-rz': 'rz' };
  for (const [id, k] of Object.entries(map)) {
    $('#' + id).addEventListener('change', e => {
      if (!selected) return;
      const v = parseFloat(e.target.value);
      if (isNaN(v) || (k === 's' && v <= 0)) return fillPanel();
      selected[k] = v;
      updateObject(selected);
      persist();
    });
  }
}

export async function objectAction(act) {
  const o = selected;
  if (!o) return;
  if (act === 'rot-z') { o.rz = (o.rz + 90) % 360; updateObject(o); }
  if (act === 'lay-flat') layFlat(o);
  if (act === 'del') { scene.remove(o.mesh); objects.splice(objects.indexOf(o), 1); select(null); refreshClearance(); showPlate(); }
  if (act === 'dup') { const c = await addObject({ id: o.id, name: o.name, extruder: o.extruder }, { rx: o.rx, ry: o.ry, rz: o.rz, s: o.s, x: o.x, y: o.y, plate: o.plate, extruder: o.extruder, settings: { ...o.settings } }); findFreeSpot(c); select(c); showPlate(); }
  if (act === 'cut') {
    const h = parseFloat($('#obj-cut').value);
    if (isNaN(h) || h <= 0) return toast('Schnitthöhe in mm eingeben (von der Platte aus)', true);
    try {
      toast('Schneide …');
      const res = await api(`models/${o.id}/cut`, { method: 'POST', json: { matrix: o.mesh.matrixWorld.elements.slice(), axis: 'z', value: h, flip: $('#obj-cut-flip').checked } });
      scene.remove(o.mesh); objects.splice(objects.indexOf(o), 1); select(null);
      for (const info of res) {
        const c = await addObject(info, { x: info.center[0], y: info.center[1], plate: o.plate, extruder: o.extruder, settings: { ...o.settings } });
        findFreeSpot(c);
      }
      toast(`In ${res.length} Teile geschnitten`);
    } catch (e) { toast(e.message, true); }
  }
  $('#drop-hint').classList.toggle('hidden', objects.length > 0);
  persist();
}

function layFlat(o) {
  // größte zusammenhängende Fläche (gleiche Normale) nach unten drehen
  const pos = o.mesh.geometry.attributes.position;
  const areas = new Map();
  const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), n = new THREE.Vector3();
  for (let i = 0; i < pos.count; i += 3) {
    a.fromBufferAttribute(pos, i); b.fromBufferAttribute(pos, i + 1); c.fromBufferAttribute(pos, i + 2);
    n.subVectors(c, b).cross(new THREE.Vector3().subVectors(a, b));
    const area = n.length() / 2;
    if (area < 1e-6) continue;
    n.normalize();
    const key = `${n.x.toFixed(2)},${n.y.toFixed(2)},${n.z.toFixed(2)}`;
    const e = areas.get(key) || { n: n.clone(), area: 0 };
    e.area += area;
    areas.set(key, e);
  }
  let best = null;
  for (const e of areas.values()) if (!best || e.area > best.area) best = e;
  if (!best) return;
  const q = new THREE.Quaternion().setFromUnitVectors(best.n, new THREE.Vector3(0, 0, -1));
  const eu = new THREE.Euler().setFromQuaternion(q, 'XYZ');
  o.rx = Math.round(eu.x / DEG * 100) / 100; o.ry = Math.round(eu.y / DEG * 100) / 100; o.rz = Math.round(eu.z / DEG * 100) / 100;
  updateObject(o);
}

function setupPointer(canvas) {
  const ray = new THREE.Raycaster();
  const plane = new THREE.Plane(new THREE.Vector3(0, 0, 1), 0);
  let drag = null, downAt = null, touches = 0;
  const ndc = e => {
    const r = canvas.getBoundingClientRect();
    return new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  };
  canvas.addEventListener('pointerdown', e => {
    touches++;
    downAt = { x: e.clientX, y: e.clientY };
    if (touches > 1) { drag = null; controls.enabled = true; return; }
    ray.setFromCamera(ndc(e), camera);
    const hit = ray.intersectObjects(onPlate().map(o => o.mesh))[0];
    if (hit) {
      const o = hit.object.userData.obj;
      select(o);
      const p = new THREE.Vector3();
      ray.ray.intersectPlane(plane, p);
      drag = { o, dx: o.x - p.x, dy: o.y - p.y, moved: false };
      controls.enabled = false;
    }
  }, { capture: true });
  canvas.addEventListener('pointermove', e => {
    if (!drag) return;
    ray.setFromCamera(ndc(e), camera);
    const p = new THREE.Vector3();
    if (!ray.ray.intersectPlane(plane, p)) return;
    drag.o.x = p.x + drag.dx; drag.o.y = p.y + drag.dy; drag.moved = true;
    updateObject(drag.o);
  });
  const up = e => {
    touches = Math.max(0, touches - 1);
    if (drag && drag.moved) persist();
    const wasDrag = !!drag;
    drag = null;
    controls.enabled = true;
    if (!wasDrag && downAt && Math.hypot(e.clientX - downAt.x, e.clientY - downAt.y) < 6 && e.type === 'pointerup') select(null);
  };
  canvas.addEventListener('pointerup', up);
  canvas.addEventListener('pointercancel', up);
}

// ---------------------------------------------------------------- Speichern / Laden
let persistT;
export function persist() {
  clearTimeout(persistT);
  persistT = setTimeout(() => saveState({ plates: plates.count, plate: objects.map(({ id, name, x, y, rx, ry, rz, s, plate, extruder, settings }) => ({ id, name, x, y, rx, ry, rz, s, plate, extruder, settings })) })
    .catch(() => {}), 600);
}

export async function restorePlate(list, count = 1) {
  plates.count = Math.max(1, count || 1);
  for (const p of list || []) {
    try { await addObject({ id: p.id, name: p.name }, p); } catch (_) { /* Modell gelöscht */ }
  }
}

export async function uploadFiles(files) {
  for (const f of files) {
    toast(`Lade ${f.name} …`);
    const fd = new FormData();
    fd.append('file', f, f.name);
    try {
      const res = await api('models', { method: 'POST', body: fd });
      let last;
      for (const info of res) last = await addObject(info);
      if (last) select(last);
    } catch (e) { toast(`${f.name}: ${e.message}`, true); }
  }
}

export function plateForSlicing(idx = plates.active) {
  // nur Teile dieser Platte, die ganz auf der Platte liegen
  return objects.filter(o => o.plate === idx && o.inside).map(o => ({ id: o.id, matrix: o.mesh.matrixWorld.elements.slice(),
    extruder: Math.min(o.extruder || 1, slotColors.length), settings: o.settings }));
}

export function plateCount(idx) { return objects.filter(o => o.plate === idx).length; }
