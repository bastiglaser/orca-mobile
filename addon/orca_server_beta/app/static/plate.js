// Vorbereiten: 3D-Druckplatte mit Modellen (verschieben, drehen, skalieren, anordnen)
import { analyze } from './analyze.js';
import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';
import { STLLoader } from './vendor/STLLoader.js';
import { esc, $, api, S, saveState, toast, dialog, onDemand, disposeGroup, emit } from './core.js';

const DEG = Math.PI / 180;
let renderer, scene, camera, controls, bedGroup;
let redraw = () => {};  // nach jeder sichtbaren Änderung aufrufen (gezeichnet wird nur bei Bedarf)
let bed = { w: 256, d: 256, h: 256, poly: [[0, 0], [256, 0], [256, 256], [0, 256]], exclude: [] };
export const objects = []; // {uid, id, name, mesh, x, y, rx, ry, rz, s, plate, extruder, settings}
let selected = null;
export const plates = { count: 1, active: 0 };
let slotColors = ['#00a896'];
const onPlate = () => objects.filter(o => o.plate === plates.active);
// Abstandsbereiche für "Objekt für Objekt" (wie OrcaSlicer: Freiraum-Radius und Höhe bis zur X-Achse)
const clear = { on: false, r: 65, rod: 36, lid: 120, support: '0', supportType: '' }; // support*: aus dem Prozess (für Anordnen)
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
  redraw = onDemand(canvas, controls, () => renderer.render(scene, camera));
  scene.addEventListener('childadded', redraw);
  scene.addEventListener('childremoved', redraw);
  bedGroup = new THREE.Group();
  scene.add(bedGroup);
  clearGroup = new THREE.Group();
  scene.add(clearGroup);
  buildBed();
  setView('iso');
  new ResizeObserver(resize).observe(canvas.parentElement);
  setupPointer(canvas);
  bindPanel();
  hist.cur = JSON.stringify(plateSnapshot());
}

function resize() {
  const el = renderer.domElement.parentElement;
  const w = el.clientWidth, h = el.clientHeight;
  if (!w || !h) return;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  renderer.render(scene, camera);  // sofort: setSize leert das Bild (sonst Flackern)
}

const parsePts = v => (Array.isArray(v) ? v : String(v || '').split(','))
  .map(p => String(p).split('x').map(Number)).filter(p => p.length === 2 && !p.some(isNaN));

// Sperrfläche in Rechtecke zerlegen. Sie kann ein Rahmen sein (Anycubic Kobra 3: nur der Rand ist gesperrt) oder aus
// mehreren Streifen bestehen (Kobra 3 Max, Qidi X-Plus 4); das Rechteck um alles herum wäre dann die ganze Platte.
function areaRects(poly) {
  if (poly.length < 3) return [];
  const ys = [...new Set(poly.map(p => p[1]))].sort((a, b) => a - b), rects = [];
  for (let i = 0; i + 1 < ys.length; i++) {
    const y = (ys[i] + ys[i + 1]) / 2, xs = [];
    poly.forEach((p, k) => {
      const q = poly[(k + 1) % poly.length];
      if ((p[1] > y) !== (q[1] > y)) xs.push(p[0] + (q[0] - p[0]) * (y - p[1]) / (q[1] - p[1]));
    });
    xs.sort((a, b) => a - b);
    for (let k = 0; k + 1 < xs.length; k += 2) {
      if (xs[k + 1] - xs[k] <= 0.05) continue;
      const up = rects.find(r => Math.abs(r[0] - xs[k]) < 1e-6 && Math.abs(r[0] + r[2] - xs[k + 1]) < 1e-6 && Math.abs(r[1] + r[3] - ys[i]) < 1e-6);
      if (up) up[3] = ys[i + 1] - up[1];   // gleiche Spalte, direkt darüber: ein Rechteck (wie im Server)
      else rects.push([xs[k], ys[i], xs[k + 1] - xs[k], ys[i + 1] - ys[i]]);
    }
  }
  return rects;
}

export function setMachine(values) {
  const poly = parsePts(values.printable_area);
  if (poly.length >= 3) {
    const xs = poly.map(p => p[0]), ys = poly.map(p => p[1]);
    bed = { poly, w: Math.max(...xs) - Math.min(...xs), d: Math.max(...ys) - Math.min(...ys),
      minx: Math.min(...xs), miny: Math.min(...ys), h: Number(values.printable_height) || 250,
      exclude: areaRects(parsePts(values.bed_exclude_area)) };
  }
  buildBed();
  objects.forEach(updateObject);
}

function buildBed() {
  redraw();
  disposeGroup(bedGroup);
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
  for (const [x, y, w, h] of bed.exclude) {
    const ex = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: 0x7a3030, transparent: true, opacity: .7 }));
    ex.position.set(x + w / 2, y + h / 2, 0.05);
    bedGroup.add(ex);
  }
  const box = new THREE.Box3(new THREE.Vector3(minx, miny, 0), new THREE.Vector3(minx + bed.w, miny + bed.d, bed.h));
  bedGroup.add(new THREE.Box3Helper(box, 0x3a4248));
  // Vorderseite (Y-Minimum, dort ist beim Drucker vorne): farbige Kante + Beschriftung vor der Platte
  const fy = miny, fw = Math.min(bed.w, 120);
  const fg = new THREE.BufferGeometry();
  fg.setAttribute('position', new THREE.Float32BufferAttribute([minx, fy, 0.15, minx + bed.w, fy, 0.15], 3));
  bedGroup.add(new THREE.Line(fg, new THREE.LineBasicMaterial({ color: 0xffb74d })));
  const cv = document.createElement('canvas');
  cv.width = 512; cv.height = 96;
  const cx2 = cv.getContext('2d');
  cx2.fillStyle = '#ffb74d'; cx2.font = 'bold 56px sans-serif'; cx2.textAlign = 'center'; cx2.textBaseline = 'middle';
  cx2.fillText('▲ VORNE ▲', 256, 50);
  const tex = new THREE.CanvasTexture(cv);
  const lab = new THREE.Mesh(new THREE.PlaneGeometry(fw, fw * 96 / 512), new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false }));
  lab.position.set(minx + bed.w / 2, fy - 2 - fw * 96 / 512 / 2, 0.1);
  bedGroup.add(lab);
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
        for (const [layer, key] of [['supports', 'faceSup'], ['seam', 'faceSeam']])
          g.userData[key] = info['painted_' + layer] ? new Uint8Array(await (await fetch(`api/models/${id}/colors?layer=${layer}`)).arrayBuffer()) : null;
      } catch (_) { /* ohne Farben */ }
      return g;
    })());
  }
  return geoCache.get(id);
}

// Mal-Ebenen wie in Orca: Farbe, Stützen (erzwingen/blockieren), Naht (erzwingen/blockieren)
const LAYER_KEY = { color: 'faceExt', supports: 'faceSup', seam: 'faceSeam' };
const OVERLAY = { supports: ['#2f7cf6', '#e5534b'], seam: ['#f5c211', '#b04ce0'] };  // 1 = erzwingen, 2 = blockieren

function faceRGB(geo, f, objExt, c) {
  const fe = geo.userData.faceExt;
  const e = (fe && fe[f]) || objExt;
  c.set(slotColors[(e - 1) % slotColors.length] || '#00a896');
  const layer = paint.on && paint.obj && paint.obj.mesh.geometry === geo ? paint.layer : 'color';
  if (layer !== 'color') {
    c.lerp(new THREE.Color('#9aa3ab'), 0.55);  // Grundfarbe abgeschwächt, damit die Markierung auffällt
    const v = geo.userData[LAYER_KEY[layer]]?.[f];
    if (v) c.set(OVERLAY[layer][v - 1]);
  }
  return c;
}

function paintGeometry(geo, objExt) {
  // Vertex-Farben je Dreieck aus der Bemalung (0 = Objekt-Filament)
  const fe = geo.userData.faceExt;
  const overlay = paint.on && paint.obj && paint.obj.mesh.geometry === geo && paint.layer !== 'color';
  if (!fe && !overlay) return false;
  // Schon genau so eingefärbt (z. B. beim Verschieben)? Dann nicht jedes Dreieck neu rechnen
  const key = [objExt, slotColors.join(), overlay ? paint.layer : ''].join('|');
  if (geo.userData.colorKey === key && geo.attributes.color) return true;
  geo.userData.colorKey = key;
  const n = geo.attributes.position.count;
  const col = new Float32Array(n * 3);
  const c = new THREE.Color();
  for (let f = 0; f < n / 3; f++) {
    faceRGB(geo, f, objExt, c);
    for (let k = 0; k < 3; k++) col.set([c.r, c.g, c.b], (f * 3 + k) * 3);
  }
  geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
  return true;
}

function colorObject(o) {
  const painted = !!o.mesh.geometry.userData.faceExt || (paint.on && paint.obj === o);
  if (painted) paintGeometry(o.mesh.geometry, o.extruder);
  const base = painted ? '#ffffff' : (slotColors[(o.extruder - 1) % slotColors.length] || '#00a896');
  const m = o.mesh.material;
  if (m.vertexColors !== painted) m.needsUpdate = true;  // nur dann muss der Shader neu geprüft werden
  m.vertexColors = painted;
  m.color.set(base);
  // Beim Bemalen keine Auswahl-Tönung, damit die Farben echt aussehen
  const painting = paint.on && paint.obj === o;
  m.emissive.set(!o.inside || o.inZone ? 0x7a1010 : (o === selected && !painting ? 0x1d6b60 : 0x000000));
  redraw();
}

// ---------------------------------------------------------------- Malmodus (Bemalen wie in Orca)
export const paint = { on: false, obj: null, ext: 1, tool: 'brush', size: 4, dirty: false, backup: null, layer: 'color', mark: 1,
  pen: false,        // Stift erkannt → nur der Stift malt, Finger drehen/zoomen (Handballen wird ignoriert)
  pressure: true };  // Druckempfindlichkeit des Stifts für die Pinselgröße
try { paint.pressure = localStorage.getItem('orca_pen_pressure') !== '0'; } catch (_) { /* ohne Speicher */ }

function ensurePaintData(geo, objExt) {
  const nf = geo.attributes.position.count / 3;
  const key = LAYER_KEY[paint.layer];
  if (!geo.userData[key]) geo.userData[key] = new Uint8Array(nf);
  if (!geo.userData.centroids) {
    const p = geo.attributes.position.array, c = new Float32Array(nf * 3);
    for (let f = 0; f < nf; f++)
      for (let k = 0; k < 3; k++) c[f * 3 + k] = (p[f * 9 + k] + p[f * 9 + 3 + k] + p[f * 9 + 6 + k]) / 3;
    geo.userData.centroids = c;
  }
  geo.userData.colorKey = null;
  paintGeometry(geo, objExt);
}

function faceColor(geo, f, objExt) {
  const col = geo.attributes.color, c = faceRGB(geo, f, objExt, new THREE.Color());
  for (let k = 0; k < 3; k++) col.setXYZ(f * 3 + k, c.r, c.g, c.b);
}

function adjacency(geo) {
  if (geo.userData.adj) return geo.userData.adj;
  const p = geo.attributes.position.array, nf = p.length / 9;
  const key = i => `${Math.round(p[i] * 1e3)},${Math.round(p[i + 1] * 1e3)},${Math.round(p[i + 2] * 1e3)}`;
  const edges = new Map(), adj = Array.from({ length: nf }, () => []);
  for (let f = 0; f < nf; f++) {
    const ks = [key(f * 9), key(f * 9 + 3), key(f * 9 + 6)];
    for (let k = 0; k < 3; k++) {
      const a = ks[k], b = ks[(k + 1) % 3], e = a < b ? a + '|' + b : b + '|' + a;
      const o = edges.get(e);
      if (o === undefined) edges.set(e, f); else { adj[f].push(o); adj[o].push(f); }
    }
  }
  const n = new Float32Array(nf * 3), A = new THREE.Vector3(), B = new THREE.Vector3(), C = new THREE.Vector3();
  for (let f = 0; f < nf; f++) {
    A.fromArray(p, f * 9); B.fromArray(p, f * 9 + 3); C.fromArray(p, f * 9 + 6);
    C.sub(B).cross(A.sub(B)).normalize();
    n.set([C.x, C.y, C.z], f * 3);
  }
  geo.userData.adj = adj;
  geo.userData.fnorm = n;
  return adj;
}

export function startPaint(o = selected, layer = paint.layer) {
  if (!o) return;
  paint.on = true; paint.obj = o; paint.dirty = false; paint.layer = layer;
  ensurePaintData(o.mesh.geometry, o.extruder);
  paint.backup = o.mesh.geometry.userData[LAYER_KEY[paint.layer]].slice();
  o.mesh.material.vertexColors = true; o.mesh.material.color.set('#ffffff'); o.mesh.material.emissive.set(0x000000); o.mesh.material.needsUpdate = true;
  objects.forEach(x => { if (x !== o) x.mesh.visible = false; });
  clearGroup.visible = false;
  redraw();
  // Kamera auf das Objekt
  const c = o.bbox.getCenter(new THREE.Vector3()), sz = o.bbox.getSize(new THREE.Vector3()).length();
  controls.target.copy(c);
  camera.position.set(c.x - sz * 0.6, c.y - sz * 1.4, c.z + sz * 0.9);
  controls.update();
  renderPaintBar();
  document.body.classList.add('painting');
  $('#paint-bar').classList.remove('hidden');
  setTimeout(() => { resize(); }, 50);
  $('#object-panel').classList.add('hidden');
}

export async function stopPaint(save) {
  const o = paint.obj;
  if (!o) return;
  const geo = o.mesh.geometry, key = LAYER_KEY[paint.layer];
  if (save && paint.dirty) {
    try {
      await fetch(`api/models/${o.id}/paint?layer=${paint.layer}`, { method: 'PUT', body: geo.userData[key], headers: { 'Content-Type': 'application/octet-stream' } })
        .then(r => { if (!r.ok) throw new Error('Speichern fehlgeschlagen'); });
      toast({ color: 'Bemalung', supports: 'Stützen-Markierung', seam: 'Naht-Markierung' }[paint.layer] + ' gespeichert');
    } catch (e) { toast(e.message, true); return; }
  } else if (!save && paint.backup) {
    geo.userData[key] = paint.backup;
  }
  if (geo.userData[key] && !geo.userData[key].some(v => v)) geo.userData[key] = null;
  paint.on = false; paint.obj = null;
  geo.userData.colorKey = null;  // Bemalung evtl. verworfen → Farben neu berechnen
  if (!geo.userData.faceExt) geo.deleteAttribute('color');
  $('#paint-bar').classList.add('hidden');
  document.body.classList.remove('painting');
  setTimeout(() => { resize(); }, 50);
  clearGroup.visible = true;
  objects.forEach(colorObject);
  showPlate();
  setView('iso');
  select(o);
}

function renderPaintBar() {
  const bar = $('#paint-bar');
  bar.querySelectorAll('[data-player]').forEach(b => {
    b.classList.toggle('on', b.dataset.player === paint.layer);
    b.onclick = async () => {
      if (b.dataset.player === paint.layer) return;
      const o = paint.obj;
      if (paint.dirty) await stopPaint(true); else await stopPaint(false);
      startPaint(o, b.dataset.player);
    };
  });
  if (paint.layer === 'color') {
    bar.querySelector('.p-slots').innerHTML = slotColors.map((c, i) =>
      `<button data-pext="${i + 1}" class="${paint.ext === i + 1 && paint.tool !== 'erase' ? 'on' : ''}" style="--c:${esc(c)}"><i></i>${i + 1}</button>`).join('');
  } else {
    const [ce, cb] = OVERLAY[paint.layer];
    bar.querySelector('.p-slots').innerHTML =
      `<button data-pmark="1" class="${paint.mark === 1 && paint.tool !== 'erase' ? 'on' : ''}" style="--c:${ce}"><i></i>Erzwingen</button>` +
      `<button data-pmark="2" class="${paint.mark === 2 && paint.tool !== 'erase' ? 'on' : ''}" style="--c:${cb}"><i></i>Blockieren</button>`;
  }
  bar.querySelectorAll('[data-pmark]').forEach(b => b.onclick = () => { paint.mark = +b.dataset.pmark; if (paint.tool === 'erase') paint.tool = 'brush'; renderPaintBar(); });
  $('#p-pen').classList.toggle('hidden', !paint.pen);
  $('#p-pressure').checked = paint.pressure;
  if (paint.pen) {
    $('#p-hint').textContent = '✏️ Stift erkannt: Der Stift malt (fester Druck = breiter), Stifttaste radiert · Finger drehen und zoomen';
  } else $('#p-hint').textContent = { color: '🖌 malen · 🪣 Fläche füllen · ⌫ radieren · 2 Finger drehen/zoomen',
    supports: 'Blau = hier Stützen erzwingen · Rot = hier keine Stützen (auch wenn Stützen an sind) · 2 Finger drehen/zoomen',
    seam: 'Gelb = Naht bevorzugt hierhin · Lila = hier keine Naht · 2 Finger drehen/zoomen' }[paint.layer];
  bar.querySelectorAll('[data-pext]').forEach(b => b.onclick = () => { paint.ext = +b.dataset.pext; if (paint.tool === 'erase') paint.tool = 'brush'; renderPaintBar(); });
  bar.querySelectorAll('[data-ptool]').forEach(b => {
    b.classList.toggle('on', b.dataset.ptool === paint.tool);
    b.onclick = () => { paint.tool = b.dataset.ptool; renderPaintBar(); };
  });
  $('#p-size').value = paint.size;
  $('#p-size-l').textContent = `${paint.size} mm`;
}

function paintAt(hit, sizeScale = 1, erase = false) {
  const o = paint.obj, geo = o.mesh.geometry, fe = geo.userData[LAYER_KEY[paint.layer]];
  const val = (erase || paint.tool === 'erase') ? 0 : (paint.layer === 'color' ? paint.ext : paint.mark);
  const changed = [];
  const set = f => { if (fe[f] !== val) { fe[f] = val; changed.push(f); } };
  if (paint.tool === 'fill' && !erase) {
    // zusammenhängende Fläche mit ähnlicher Ausrichtung füllen (wie „Intelligentes Füllen“)
    const adj = adjacency(geo), n = geo.userData.fnorm, cos = Math.cos(30 * DEG);
    const seen = new Uint8Array(fe.length), stack = [hit.faceIndex];
    seen[hit.faceIndex] = 1;
    while (stack.length) {
      const f = stack.pop();
      set(f);
      for (const g of adj[f]) {
        if (seen[g]) continue;
        const d = n[f * 3] * n[g * 3] + n[f * 3 + 1] * n[g * 3 + 1] + n[f * 3 + 2] * n[g * 3 + 2];
        if (d >= cos) { seen[g] = 1; stack.push(g); }
      }
    }
  } else {
    const lp = o.mesh.worldToLocal(hit.point.clone());
    const r = paint.size * sizeScale / 2 / (o.s / 100), r2 = r * r, c = geo.userData.centroids;
    set(hit.faceIndex);
    for (let f = 0; f < fe.length; f++) {
      const dx = c[f * 3] - lp.x, dy = c[f * 3 + 1] - lp.y, dz = c[f * 3 + 2] - lp.z;
      if (dx * dx + dy * dy + dz * dz <= r2) set(f);
    }
  }
  if (!changed.length) return;
  for (const f of changed) faceColor(geo, f, o.extruder);
  geo.attributes.color.needsUpdate = true;
  paint.dirty = true;
  redraw();
}

export async function subdividePaintObj() {
  const o = paint.obj;
  if (!o) return;
  if (paint.dirty) await stopPaint(true);
  toast('Unterteile …');
  try {
    const info = await api(`models/${o.id}/subdivide`, { method: 'POST', json: { max_edge: Math.max(0.8, paint.size / 2) } });
    o.id = info.id;
    o.mesh.geometry = await geometry(info.id);
    updateObject(o);
    persist();
    toast(`Feiner unterteilt: ${info.triangles.toLocaleString('de-DE')} Dreiecke`);
    startPaint(o);
  } catch (e) { toast(e.message, true); if (!paint.on) startPaint(o); }
}

export function setPaintSize(v) { paint.size = v; $('#p-size-l').textContent = `${v} mm`; }
export function setPenPressure(on) { paint.pressure = on; try { localStorage.setItem('orca_pen_pressure', on ? '1' : '0'); } catch (_) { /* egal */ } }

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
  // Umriss nur neu berechnen, wenn sich Form, Drehung oder Größe geändert hat – beim Verschieben bleibt er gleich
  // (geht über alle Eckpunkte und bremste sonst jede Mausbewegung)
  const shape = [m.geometry.uuid, o.rx, o.ry, o.rz, o.s, o.sx, o.sy, o.sz].join();
  if (o._box?.key !== shape) {
    m.rotation.set(o.rx * DEG, o.ry * DEG, o.rz * DEG, 'XYZ');
    m.scale.set(o.s / 100 * (o.sx ?? 1), o.s / 100 * (o.sy ?? 1), o.s / 100 * (o.sz ?? 1));
    m.position.set(0, 0, 0);
    m.updateMatrixWorld(true);
    o._box = { key: shape, bb: new THREE.Box3().setFromObject(m, true) }; // genau über die Eckpunkte (sonst bei schräger Drehung viel zu groß)
  }
  m.position.set(o.x, o.y, -o._box.bb.min.z); // immer auf der Platte
  m.updateMatrixWorld(true);
  const bb = o._box.bb.clone().translate(m.position);
  o.bbox = bb;
  const inside = bb.min.x >= (bed.minx || 0) - 0.01 && bb.min.y >= (bed.miny || 0) - 0.01 &&
    bb.max.x <= (bed.minx || 0) + bed.w + 0.01 && bb.max.y <= (bed.miny || 0) + bed.d + 0.01 && bb.max.z <= bed.h + 0.01;
  o.inside = inside;
  o.inZone = zonesFor(o.plate).some(z => bb.min.x < z.x1 + ZONE_MARGIN && bb.max.x > z.x0 - ZONE_MARGIN &&
    bb.min.y < z.y1 + ZONE_MARGIN && bb.max.y > z.y0 - ZONE_MARGIN);
  colorObject(o);
  refreshClearance();
  if (o.modifiers?.length) drawModifiers();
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
  if (clearGroup.children.length) redraw();
  disposeGroup(clearGroup);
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
  redraw();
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

const overlaps = o => !o.inside || o.inZone || objects.some(p => p !== o && p.plate === o.plate && p.bbox.intersectsBox(o.bbox));

function findFreeSpot(o, near = null) {
  // freier Platz möglichst nah an der Plattenmitte (Rand braucht Platz, in den Ecken haftet es am schlechtesten)
  // oder nah an der bisherigen Stelle. Gerechnet mit dem Umriss, nicht mit o.x/o.y: Bei gekippten Teilen liegt der Ursprung nicht in der Mitte.
  const bx = bed.minx || 0, by = bed.miny || 0, c = o.bbox.getCenter(new THREE.Vector3()), s = o.bbox.getSize(new THREE.Vector3());
  const hx = s.x / 2, hy = s.y / 2, mid = [bx + bed.w / 2, by + bed.d / 2], [nx, ny] = near || mid;
  const others = objects.filter(p => p !== o && p.plate === o.plate && p.bbox).map(p => p.bbox);
  const zones = zonesFor(o.plate);
  const free = (x, y, gap) => !others.some(b => b.min.x < x + hx + gap && b.max.x > x - hx - gap && b.min.y < y + hy + gap && b.max.y > y - hy - gap)
    && !zones.some(z => x - hx < z.x1 + ZONE_MARGIN && x + hx > z.x0 - ZONE_MARGIN && y - hy < z.y1 + ZONE_MARGIN && y + hy > z.y0 - ZONE_MARGIN);
  const cands = [[nx, ny], mid], step = 6;
  for (let y = by + hy + 3; y <= by + bed.d - hy - 3; y += step) for (let x = bx + hx + 3; x <= bx + bed.w - hx - 3; x += step) cands.push([x, y]);
  const fits = ([x, y]) => x - hx >= bx && x + hx <= bx + bed.w && y - hy >= by && y + hy <= by + bed.d;
  const list = cands.filter(fits).sort((a, b) => Math.hypot(a[0] - nx, a[1] - ny) - Math.hypot(b[0] - nx, b[1] - ny));
  const [x, y] = list.find(p => free(...p, 6)) || list.find(p => free(...p, 1)) || mid;
  o.x += x - c.x; o.y += y - c.y;
  updateObject(o);
}
const centerOf = o => { const c = o.bbox.getCenter(new THREE.Vector3()); return [c.x, c.y]; };

// Um die senkrechte Achse der Platte drehen (Welt-Z). Nicht einfach rz ändern: Bei Euler 'XYZ' dreht rz um die
// eigene Achse des Teils – ist es gekippt (rx/ry ≠ 0, z. B. nach „Auf Fläche legen“/„Beste Lage“), kippt es sonst auf eine andere Seite.
// Drehen/Kippen soll das Teil an seinem Platz lassen: Mitte der Grundfläche bleibt, notfalls zurück auf die Platte
function keepPlace(o, turn) {
  const was = o.bbox.getCenter(new THREE.Vector3());
  const r = turn();
  updateObject(o);
  const c = o.bbox.getCenter(new THREE.Vector3()), s = o.bbox.getSize(new THREE.Vector3());
  const fit = (v, lo, len, half) => (2 * half > len ? lo + len / 2 : Math.min(Math.max(v, lo + half), lo + len - half));
  o.x += fit(was.x, bed.minx || 0, bed.w, s.x / 2) - c.x;
  o.y += fit(was.y, bed.miny || 0, bed.d, s.y / 2) - c.y;
  updateObject(o);
  return r;
}

// Angezeigte Drehwinkel: erst um X und Y kippen, zuletzt um die Hochachse. So dreht „Drehen Z“ immer auf dem Bett,
// auch bei hingelegten Teilen. Gespeichert (und an den Server geschickt) wird weiter in der Reihenfolge 'XYZ'.
const deg2 = a => Math.round(a / DEG * 100) / 100 || 0;
function shownAngles(o) {
  const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(o.rx * DEG, o.ry * DEG, o.rz * DEG, 'XYZ'));
  const e = new THREE.Euler().setFromQuaternion(q, 'ZYX');
  if (Math.abs(Math.abs(e.y) - Math.PI / 2) < 0.002) {   // genau auf der Seite: X und Z sind dieselbe Achse, alles in Z zeigen
    const m = new THREE.Matrix4().makeRotationFromQuaternion(q).elements;
    e.set(0, e.y, Math.atan2(-m[4], m[5]));
  }
  return [deg2(e.x), deg2(e.y), deg2(e.z)];
}
function setAngles(o, [x, y, z]) {
  const e = new THREE.Euler().setFromQuaternion(new THREE.Quaternion().setFromEuler(new THREE.Euler(x * DEG, y * DEG, z * DEG, 'ZYX')), 'XYZ');
  o.rx = deg2(e.x); o.ry = deg2(e.y); o.rz = deg2(e.z);
}

function rotateWorldZ(o, deg) {
  const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(o.rx * DEG, o.ry * DEG, o.rz * DEG, 'XYZ'));
  q.premultiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), deg * DEG));
  const eu = new THREE.Euler().setFromQuaternion(q, 'XYZ');
  const r = v => { const d = Math.round(v / DEG * 100) / 100; return Object.is(d, -0) ? 0 : d; };
  o.rx = r(eu.x); o.ry = r(eu.y); o.rz = r(eu.z);
  updateObject(o);
}

// Hat das Teil (so wie es gerade liegt) Überhänge, unter die Stützen kommen? Flächen, die stärker als 30° nach unten
// zeigen und nicht auf der Platte liegen. Ergebnis je Lage zwischengespeichert.
function hasOverhang(o) {
  const key = [o.rx, o.ry, o.rz, o.s, o.sx, o.sy, o.sz].join();
  if (o._ov && o._ov.key === key) return o._ov.v;
  const pos = o.mesh.geometry.attributes.position, idx = o.mesh.geometry.index, m = o.mesh.matrixWorld;
  const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), n = new THREE.Vector3(), e = new THREE.Vector3();
  const z0 = o.bbox.min.z + 1, cnt = idx ? idx.count : pos.count;
  let v = false;
  for (let i = 0; i < cnt && !v; i += 3) {
    const g = k => (idx ? idx.getX(i + k) : i + k);
    a.fromBufferAttribute(pos, g(0)).applyMatrix4(m); b.fromBufferAttribute(pos, g(1)).applyMatrix4(m); c.fromBufferAttribute(pos, g(2)).applyMatrix4(m);
    if (Math.min(a.z, b.z, c.z) < z0) continue;
    n.subVectors(b, a).cross(e.subVectors(c, a));
    const len = n.length();
    if (len > 1e-9 && n.z < -0.5 * len) v = true;  // Normale mehr als 30° unter der Waagrechten → Überhang
  }
  o._ov = { key, v };
  return v;
}

// Zusatzabstand je Teil: Baumstützen wachsen nicht nur senkrecht nach unten, sondern wandern zur Seite – Orca prüft
// die Stützen eines Teils gegen die Wände der anderen und bricht sonst mit „G-code conflicts“ ab. Gemessen mit
// Orca 2.5.3 (hohe Teile mit Überhang oben): nötig sind etwa 20 % der Teilhöhe.
function supportExtra(o) {
  const st = o.settings || {};
  const on = String(st.enable_support ?? clear.support) === '1';
  const tree = String(st.support_type ?? clear.supportType).startsWith('tree');
  if (!on || !tree || !hasOverhang(o)) return 0;
  return 0.2 * (o.bbox.max.z - o.bbox.min.z);
}

// ---------------------------------------------------------------- Sperrfläche gegen die echte Grundfläche
// Geprüft wird die konvexe Hülle der XY-Punkte (nach Drehung und Größe), nicht das Umriss-Rechteck: Ein Teil mit
// abgeschnittener Ecke darf nah an eine Sperrfläche, solange es sie nicht berührt. Gleiche Rechnung wie in_area() im Server.
const EXCL_TOL = 0.3;  // mm, so tief darf die Hülle hineinragen (wie im Server)

function hullOf(o) {
  if (o._hull?.key === o._box.key) return o._hull;
  const pos = o.mesh.geometry.attributes.position, e = o.mesh.matrixWorld.elements, bb = o._box.bb;
  const res = Math.max(0.05, (bb.max.x - bb.min.x) / 8000), nb = Math.ceil((bb.max.x - bb.min.x) / res) + 2;
  const lo = new Float64Array(nb).fill(Infinity), hi = new Float64Array(nb).fill(-Infinity), xl = new Float64Array(nb), xh = new Float64Array(nb);
  for (let i = 0; i < pos.count; i++) {   // Verschiebung weglassen (e[12], e[13]): die Hülle gilt für Position 0
    const px = pos.getX(i), py = pos.getY(i), pz = pos.getZ(i);
    const x = e[0] * px + e[4] * py + e[8] * pz, y = e[1] * px + e[5] * py + e[9] * pz, b = Math.max(0, Math.min(nb - 1, Math.floor((x - bb.min.x) / res)));
    if (y < lo[b]) { lo[b] = y; xl[b] = x; }
    if (y > hi[b]) { hi[b] = y; xh[b] = x; }
  }
  const pts = [];
  for (let b = 0; b < nb; b++) if (lo[b] <= hi[b]) { pts.push([xl[b], lo[b]]); if (hi[b] > lo[b]) pts.push([xh[b], hi[b]]); }
  pts.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const half = seq => {
    const h = [];
    for (const p of seq) {
      while (h.length >= 2 && (h[h.length - 1][0] - h[h.length - 2][0]) * (p[1] - h[h.length - 2][1]) - (h[h.length - 1][1] - h[h.length - 2][1]) * (p[0] - h[h.length - 2][0]) <= 0) h.pop();
      h.push(p);
    }
    return h.slice(0, -1);
  };
  const h = pts.length < 3 ? pts : [...half(pts), ...half(pts.slice().reverse())];
  const xs = h.map(p => p[0]), ys = h.map(p => p[1]);
  return (o._hull = { key: o._box.key, h, x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys) });
}

/** Eindringtiefe der Hülle (um ox, oy verschoben) in ein Rechteck [x, y, w, h]: positiv = überlappt, negativ = Abstand (mindestens). */
function hullDepth(H, ox, oy, [rx, ry, rw, rh], floor = -1e9) {
  const rx1 = rx + rw, ry1 = ry + rh;
  let d = Math.min(Math.min(H.x1 + ox, rx1) - Math.max(H.x0 + ox, rx), Math.min(H.y1 + oy, ry1) - Math.max(H.y0 + oy, ry));
  if (d <= floor || H.h.length < 3) return d;
  const cs = [[rx, ry], [rx1, ry], [rx1, ry1], [rx, ry1]];
  for (let i = 0; i < H.h.length; i++) {
    const [ax, ay] = H.h[i], [bx, by] = H.h[(i + 1) % H.h.length], n = Math.hypot(bx - ax, by - ay);
    if (n < 1e-9) continue;
    const nx = (by - ay) / n, ny = (ax - bx) / n;   // nach außen (Hülle gegen den Uhrzeigersinn)
    d = Math.min(d, (nx * (ax + ox) + ny * (ay + oy)) - Math.min(...cs.map(c => nx * c[0] + ny * c[1])));
    if (d <= floor) return d;
  }
  return d;
}

/** Tiefste Überlappung des Teils mit der gesperrten Fläche der Platte in mm (negativ = so viel Abstand; -Infinity = keine Sperrfläche). */
export function exclDepth(o, dx = 0, dy = 0, floor = -1e9) {
  let d = -Infinity;
  if (!bed.exclude.length) return d;
  const H = hullOf(o);
  for (const r of bed.exclude) d = Math.max(d, hullDepth(H, o.x + dx, o.y + dy, r, floor));
  return d;
}

/** Nächste Stelle, an der das Teil mit „margin“ mm Luft (Rand) auf der Platte liegt, die Sperrfläche nicht berührt, keine Sperrzone
 *  und kein anderes Teil trifft. Gesucht wird in 2-mm-Schritten möglichst nah an „near“. Liefert die Verschiebung [dx, dy] oder null. */
function findSpot(o, margin, near) {
  const bx = bed.minx || 0, by = bed.miny || 0, c = o.bbox.getCenter(new THREE.Vector3()), s = o.bbox.getSize(new THREE.Vector3());
  const hx = s.x / 2, hy = s.y / 2, [nx, ny] = near || [c.x, c.y];
  const xa = bx + margin + hx, xb = bx + bed.w - margin - hx, ya = by + margin + hy, yb = by + bed.d - margin - hy;
  if (xa > xb + 0.01 || ya > yb + 0.01 || s.z > bed.h) return null;
  const axis = (a, b, n) => {
    const v = new Set([Math.min(Math.max(n, a), Math.max(a, b))]);
    for (let t = a; t < b; t += 2) v.add(t);
    v.add(Math.max(a, b));
    return [...v];
  };
  const others = objects.filter(p => p !== o && p.plate === o.plate && p.bbox).map(p => p.bbox), zones = zonesFor(o.plate);
  const limit = margin > 0 ? -margin : EXCL_TOL;
  const cands = [];
  for (const y of axis(ya, yb, ny)) for (const x of axis(xa, xb, nx)) cands.push([x, y]);
  cands.sort((p, q) => Math.hypot(p[0] - nx, p[1] - ny) - Math.hypot(q[0] - nx, q[1] - ny));
  for (const [x, y] of cands) {
    if (others.some(b => b.min.x < x + hx + 2 && b.max.x > x - hx - 2 && b.min.y < y + hy + 2 && b.max.y > y - hy - 2)) continue;
    if (zones.some(z => x - hx < z.x1 + ZONE_MARGIN && x + hx > z.x0 - ZONE_MARGIN && y - hy < z.y1 + ZONE_MARGIN && y + hy > z.y0 - ZONE_MARGIN)) continue;
    if (bed.exclude.length && exclDepth(o, x - c.x, y - c.y, limit) > limit) continue;
    return [x - c.x, y - c.y];
  }
  return null;
}

/** Teil auf eine Stelle legen (zuerst so, wie es liegt, sonst um 90° gedreht), an der es „margin“ mm Luft hat. Mit apply = false
 *  wird nur geprüft, ob das geht. near: Zielpunkt, sonst die jetzige Mitte. Skalierung bleibt immer. */
function placeSpot(o, margin, apply, near = null) {
  const was = { rx: o.rx, ry: o.ry, rz: o.rz, x: o.x, y: o.y };
  for (const turn of [false, true]) {
    if (turn) rotateWorldZ(o, 90);
    const d = findSpot(o, margin, near);
    if (d) {
      if (apply) { o.x += d[0]; o.y += d[1]; updateObject(o); return true; }
      Object.assign(o, was); updateObject(o);
      return true;
    }
  }
  Object.assign(o, was); updateObject(o);
  return false;
}
export function placeAway(uid, margin = 0) {
  const o = objects.find(x => x.uid === uid);
  if (!o) return false;
  const ok = placeSpot(o, margin, true);
  if (ok) { persist(); redraw(); }
  return ok;
}
export function canPlace(uid, margin = 0) {
  const o = objects.find(x => x.uid === uid);
  return !!o && placeSpot(o, margin, false);
}
/** „In die Mitte legen“: nur verschieben, nie Größe oder Drehung ändern. */
export function centerPart(uid) {
  const o = objects.find(x => x.uid === uid);
  if (!o) return;
  const c = o.bbox.getCenter(new THREE.Vector3());
  o.x += (bed.minx || 0) + bed.w / 2 - c.x; o.y += (bed.miny || 0) + bed.d / 2 - c.y;
  updateObject(o); persist(); redraw();
}
/** Auf 100 % zurück, die Mitte bleibt. */
export function resetScale(uid) {
  const o = objects.find(x => x.uid === uid);
  if (!o) return;
  const c = o.bbox.getCenter(new THREE.Vector3());
  o.s = 100;
  updateObject(o);
  const c2 = o.bbox.getCenter(new THREE.Vector3());
  o.x += c.x - c2.x; o.y += c.y - c2.y;
  updateObject(o); persist(); redraw();
}

export function arrange() {
  if (!objects.length) return;
  const gap = clear.on ? clear.r + 2 : 4;
  const edge = 5; // Abstand zum Plattenrand, damit Rand (Brim) und Skirt nicht über die Platte ragen
  const bx = (bed.minx || 0) + edge, by = (bed.miny || 0) + edge;
  // freie Flächen; die Sperrfläche (bed_exclude_area) wird als Hindernis behandelt
  let free = [[bx, by, bed.w - 2 * edge, bed.d - 2 * edge]];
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
  for (const [x, y, w, h] of bed.exclude) cut(x - gap / 2, y - gap / 2, w + gap, h + gap);
  // Sperrzonen dieser Platte (liegendes Teil) samt Sicherheitsabstand freihalten
  for (const z of zonesFor(plates.active)) {
    const m = ZONE_MARGIN + 1 + gap / 2;
    cut(z.x0 - m, z.y0 - m, z.x1 - z.x0 + 2 * m, z.y1 - z.y0 + 2 * m);
  }
  const items = onPlate().map(o => ({ o, s: o.bbox.getSize(new THREE.Vector3()), ex: supportExtra(o) }))
    .sort((p, q) => Math.max(q.s.x, q.s.y) * Math.min(q.s.x, q.s.y) - Math.max(p.s.x, p.s.y) * Math.min(p.s.x, p.s.y));
  const rest = [];
  for (const it of items) {
    let best = null;
    // Zusatzabstand (Stützen) vor und hinter dem Teil; am Plattenrand braucht es davor keinen
    const ex = it.ex;
    // Ein einzelnes Teil bleibt, wie es liegt; gedreht wird nur, wenn es sonst nicht passt (die Sperrfläche ist schon als Hindernis drin)
    for (const rots of items.length === 1 ? [[0], [1]] : [[0, 1]]) {
      for (const rot of rots) {
        for (const f of free) {
          const lx = f[0] <= bx + 0.01 ? 0 : ex, ly = f[1] <= by + 0.01 ? 0 : ex;
          const sx = rot ? it.s.y : it.s.x, sy = rot ? it.s.x : it.s.y;
          const w = lx + sx + gap + ex, h = ly + sy + gap + ex;
          if (lx + sx <= f[2] + 0.01 && ly + sy <= f[3] + 0.01) {
            const sc = Math.min(f[2] - w, f[3] - h);
            if (!best || sc < best.sc) best = { sc, f, w, h, rot, lx, ly };
          }
        }
      }
      if (best) break;
    }
    if (!best) { rest.push(it); continue; }
    if (best.rot) rotateWorldZ(it.o, 90);
    const s2 = it.o.bbox.getSize(new THREE.Vector3()), c = it.o.bbox.getCenter(new THREE.Vector3());
    it.o.x += best.f[0] + best.lx + s2.x / 2 - c.x;
    it.o.y += best.f[1] + best.ly + s2.y / 2 - c.y;
    updateObject(it.o);
    // tatsächliche Grundfläche freigeben (nicht die geplante), damit sich nie etwas überlappt
    cut(best.f[0], best.f[1], Math.max(best.w, best.lx + s2.x + gap + ex), Math.max(best.h, best.ly + s2.y + gap + ex));
  }
  // Gruppe in die Plattenmitte schieben (dort haftet es am besten) – nicht, wenn sie dort eine Sperrfläche träfe
  const done = items.filter(it => !rest.includes(it)).map(it => it.o);
  if (done.length && !zonesFor(plates.active).length) {
    const all = done.reduce((b, o) => b.union(o.bbox), new THREE.Box3()), c = all.getCenter(new THREE.Vector3());
    const dx = (bed.minx || 0) + bed.w / 2 - c.x, dy = (bed.miny || 0) + bed.d / 2 - c.y;
    const hit = done.some(o => bed.exclude.some(([x, y, w, h]) => o.bbox.min.x + dx < x + w + gap / 2 && o.bbox.max.x + dx > x - gap / 2 &&
      o.bbox.min.y + dy < y + h + gap / 2 && o.bbox.max.y + dy > y - gap / 2));
    if (!hit) for (const o of done) { o.x += dx; o.y += dy; updateObject(o); }
  }
  // was nicht passt: auf die nächste Platte (wird dort ebenfalls angeordnet)
  // Ein einzelnes Teil, das nur ohne die 5 mm Abstand auf die Platte passt: mittig legen (Größe bleibt, gedreht wird nur wenn nötig;
  // die Sperrfläche zählt mit ihrer echten Hülle, nicht mit dem Umriss-Rechteck)
  if (items.length === 1 && rest.length === 1 && placeSpot(items[0].o, 0, true, [(bed.minx || 0) + bed.w / 2, (bed.miny || 0) + bed.d / 2])) {
    showPlate(); persist();
    if (!arguments[0]) toast('Teil mittig gelegt (ohne Randabstand, es passt nur so)');
    return;
  }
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
  redraw();
  if (selected && selected.plate !== plates.active) select(null);
  refreshClearance();
  drawModifiers();
  drawZones();
  document.dispatchEvent(new Event('plate-shown'));
  const tabs = $('#plate-tabs');
  if (!tabs) return;
  const counts = Array.from({ length: plates.count }, (_, i) => objects.filter(o => o.plate === i).length);
  const names = S.state.plate_names || {};
  tabs.innerHTML = counts.map((n, i) => {
    const nm = (names[i] || '').trim();
    const zn = zonesFor(i).length;
    return `<button data-plate="${i}" class="${i === plates.active ? 'on' : ''}" title="Platte ${i + 1}${nm ? ': ' + esc(nm) : ''} · ${n} Teile${zn ? ' · Sperrzone' : ''}">Platte ${i + 1}${zn ? ' 🚧' : ''}<small class="pname${nm ? '' : ' hidden'}">${esc(nm)}</small><small>${n} ${n === 1 ? 'Teil' : 'Teile'}</small></button>`;
  }).join('') +
    '<button data-plate="new" title="Neue Platte">＋</button>' +
    (plates.count > 1 || counts[plates.active] > 0 ? `<button data-plate="del" title="Platte ${plates.active + 1} löschen">🗑</button>` : '');
  $('#plate-empty')?.classList.toggle('hidden', counts[plates.active] > 0);
  $('#tools-prep')?.classList.toggle('no-parts', !counts[plates.active]);
  tabs.querySelectorAll('button').forEach(b => b.onclick = () => {
    const v = b.dataset.plate;
    if (v === 'new') { plates.count++; showPlate(plates.count - 1); persist(); }
    else if (v === 'del') deletePlate(plates.active, counts[plates.active]);
    else { showPlate(+v); persist(); }
  });
}

async function deletePlate(idx, n) {
  // Nur eine Platte: die Teile entfernen, die Platte selbst bleibt
  const only = plates.count === 1;
  if (n > 0 && !await dialog(only ? n === 1 ? 'Das Teil von der Platte entfernen?' : `Alle ${n} Teile von der Platte entfernen?` : `Platte ${idx + 1} mit ${n} ${n === 1 ? 'Teil' : 'Teilen'} löschen?`, { okText: '🗑 Löschen' })) return;
  for (const o of objects.filter(x => x.plate === idx)) { scene.remove(o.mesh); objects.splice(objects.indexOf(o), 1); }
  if (selected && !objects.includes(selected)) select(null);
  if (!only) {
    objects.forEach(o => { if (o.plate > idx) o.plate--; });
    plates.count--;
  }
  shiftZones(idx, only);
  refreshClearance();
  showPlate(only ? 0 : Math.max(0, idx - 1));
  persist();
  toast(only ? 'Platte geleert' : `Platte ${idx + 1} gelöscht`);
}

export function select(o) {
  const prev = selected;
  selected = o;
  if (prev) updateObject(prev);
  if (o) updateObject(o);
  $('#object-panel').classList.toggle('hidden', !o);
  if (o) fillPanel();
}

const meshInfo = new Map();  // Modell-ID → Netzinfo (Dreiecke, geschlossen, Volumen)

function localSize(o) {
  const g = o.mesh.geometry.boundingBox.getSize(new THREE.Vector3());
  return [g.x * Math.abs(o.mesh.scale.x), g.y * Math.abs(o.mesh.scale.y), g.z * Math.abs(o.mesh.scale.z)];
}

function fillPanel() {
  const o = selected;
  const ls = localSize(o);
  ['mx', 'my', 'mz'].forEach((k, i) => { $('#obj-' + k).value = ls[i].toFixed(1); });
  renderExtras(o);
  const bs = $('#obj-bool-b');
  if (bs) bs.innerHTML = objects.filter(x => x !== o && x.plate === o.plate).map(x => `<option value="${x.uid}">${esc(x.name)}</option>`).join('') || '<option value="">– kein weiteres Teil –</option>';
  const mi = meshInfo.get(o.id);
  if (mi) $('#obj-mesh').textContent = `Netz: ${mi.triangles.toLocaleString('de-DE')} Dreiecke · ${mi.closed ? 'geschlossen ✓' : `⚠ ${mi.open_edges + mi.non_manifold_edges} offene/fehlerhafte Kanten – ${noFix.has(o.id) ? 'Orca füllt sie beim Slicen, bitte Vorschau ansehen' : '„Netz reparieren“'}`} · ${(Math.round(mi.volume_cm3 * Math.abs(o.mesh.scale.x * o.mesh.scale.y * o.mesh.scale.z) * 100) / 100).toLocaleString('de-DE')} cm³`;
  else {
    $('#obj-mesh').textContent = '';
    api(`models/${o.id}/check`).then(r => { meshInfo.set(o.id, r); if (selected === o) fillPanel(); }).catch(() => {});
  }
  $('#obj-name').textContent = o.name;
  const [cx, cy] = centerOf(o);   // Mitte des Teils, auch wenn es gekippt ist (o.x/o.y ist der Drehpunkt)
  $('#obj-x').value = cx.toFixed(1); $('#obj-y').value = cy.toFixed(1); $('#obj-s').value = Math.round(o.s * 10) / 10;
  shownAngles(o).forEach((v, i) => { $('#obj-r' + 'xyz'[i]).value = v; });
  const s = o.bbox.getSize(new THREE.Vector3());
  const fs = $('#obj-ext');
  if (fs) {
    fs.innerHTML = slotColors.map((c, i) => `<button data-ext="${i + 1}" class="${o.extruder === i + 1 ? 'on' : ''}" style="--c:${esc(c)}"><i></i>${i + 1}</button>`).join('');
    fs.querySelectorAll('button').forEach(b => b.onclick = () => { o.extruder = +b.dataset.ext; colorObject(o); fillPanel(); persist(); });
    const ud = o.mesh.geometry.userData;
    $('#obj-painted').classList.toggle('hidden', !ud.faceExt);
    $('#obj-painted-sup').classList.toggle('hidden', !ud.faceSup);
    $('#obj-painted-seam').classList.toggle('hidden', !ud.faceSeam);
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
  ['mx', 'my', 'mz'].forEach((k, i) => $('#obj-' + k).addEventListener('change', e => {
    if (!selected) return;
    const o = selected, v = parseFloat(e.target.value), cur = localSize(o)[i];
    if (!(v > 0) || !(cur > 0)) return fillPanel();
    if ($('#obj-lock').checked) o.s = o.s * v / cur;
    else { const key = 's' + 'xyz'[i]; o[key] = (o[key] ?? 1) * v / cur; }
    updateObject(o);
    persist();
  }));
  const map = { 'obj-x': 'x', 'obj-y': 'y', 'obj-s': 's', 'obj-rx': 'rx', 'obj-ry': 'ry', 'obj-rz': 'rz' };
  for (const [id, k] of Object.entries(map)) {
    $('#' + id).addEventListener('change', e => {
      if (!selected) return;
      const v = parseFloat(e.target.value);
      if (isNaN(v) || (k === 's' && v <= 0)) return fillPanel();
      if (k[0] === 'r') { const o = selected, a = shownAngles(o); a['xyz'.indexOf(k[1])] = v; keepPlace(o, () => setAngles(o, a)); } else if (k === 's') selected.s = v; else selected[k] += v - centerOf(selected)[k === 'x' ? 0 : 1];
      updateObject(selected);
      persist();
    });
  }
}

export async function objectAction(act) {
  const o = selected;
  if (!o) return;
  if (act === 'rot-z') keepPlace(o, () => rotateWorldZ(o, 90));
  if (act === 'lay-flat') { keepPlace(o, () => layFlat(o)); if (overlaps(o)) findFreeSpot(o, centerOf(o)); toast(`„${o.name}“ liegt jetzt auf der größten flachen Seite`); }
  if (act === 'orient') { if (!keepPlace(o, () => autoOrient(o))) toast('Keine passende Lage gefunden', true); else { if (overlaps(o)) findFreeSpot(o, centerOf(o)); toast('Beste Lage gewählt, deine Drehung bleibt erhalten'); } }
  if (act === 'del') { scene.remove(o.mesh); objects.splice(objects.indexOf(o), 1); select(null); refreshClearance(); showPlate(); }
  if (act === 'dup') { const c = await addObject({ id: o.id, name: o.name, extruder: o.extruder }, { rx: o.rx, ry: o.ry, rz: o.rz, s: o.s, sx: o.sx, sy: o.sy, sz: o.sz, x: o.x, y: o.y, plate: o.plate, extruder: o.extruder, settings: { ...o.settings },
    modifiers: structuredClone(o.modifiers || []), ranges: structuredClone(o.ranges || []), variable_layer: o.variable_layer }); findFreeSpot(c); select(c); showPlate(); }
  if (act.startsWith('mirror-')) { const k = 's' + act.slice(-1); o[k] = -(o[k] ?? 1); updateObject(o); toast('Gespiegelt'); }
  if (act === 'scale-reset') { o.s = 100; o.sx = Math.sign(o.sx ?? 1); o.sy = Math.sign(o.sy ?? 1); o.sz = Math.sign(o.sz ?? 1); updateObject(o); }
  if (act === 'split' || act === 'boolean') {
    try {
      let res, other = null;
      if (act === 'split') {
        toast('Trenne …');
        res = await api(`models/${o.id}/split`, { method: 'POST', json: { matrix: o.mesh.matrixWorld.elements.slice() } });
      } else {
        other = objects.find(x => x.uid === $('#obj-bool-b').value);
        if (!other) return toast('Bitte ein zweites Teil auf derselben Platte wählen', true);
        toast('Rechne …');
        res = [await api('models/boolean', { method: 'POST', json: { op: $('#obj-bool-op').value, align: $('#obj-bool-align').value,
          a: { id: o.id, matrix: o.mesh.matrixWorld.elements.slice() }, b: { id: other.id, matrix: other.mesh.matrixWorld.elements.slice() } } })];
      }
      scene.remove(o.mesh); objects.splice(objects.indexOf(o), 1); select(null);
      if (other && !$('#obj-bool-keep').checked) { scene.remove(other.mesh); objects.splice(objects.indexOf(other), 1); }
      let last = null;
      for (const info of res) {
        last = await addObject(info, { x: info.center[0], y: info.center[1], plate: o.plate, extruder: o.extruder, settings: { ...o.settings } });
        if (act === 'split') findFreeSpot(last);
      }
      toast(act === 'split' ? `In ${res.length} Teile getrennt` : 'Fertig');
      if (last && act === 'boolean') select(last);
    } catch (e) { toast(e.message, true); }
  }
  if (act === 'simplify' || act === 'repair') {
    try {
      const how = act === 'repair' ? await askOpening(o) : 'close';
      if (how !== 'close') { if (how) toast(vaseMode()); return; }
      toast(act === 'simplify' ? 'Vereinfache …' : 'Prüfe und repariere …');
      const info = act === 'simplify'
        ? await api(`models/${o.id}/simplify`, { method: 'POST', json: { tolerance: +$('#obj-simp').value } })
        : await api(`models/${o.id}/repair`, { method: 'POST', json: {} });
      o.id = info.id;
      o.mesh.geometry = await geometry(info.id);
      updateObject(o);
      meshInfo.delete(info.id);
      if (act === 'repair') fixed(info.id);
      if (act === 'simplify') toast(`Vereinfacht: ${info.before.toLocaleString('de-DE')} → ${info.triangles.toLocaleString('de-DE')} Dreiecke (Bemalung entfernt)`);
      else {
        const b = info.report.before, a = info.report.after;
        toast(`Netz: ${b.open_edges + b.non_manifold_edges} Fehler vorher → ${a.open_edges + a.non_manifold_edges} nachher${a.closed ? ' – geschlossen ✓' : '. Größere Löcher lassen sich hier nicht schließen. Oft druckt es trotzdem richtig: Vorschau ansehen oder das Modell neu exportieren.'}`, !a.closed);
      }
      fillPanel();
    } catch (e) { toast(e.message, true); }
  }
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

// ---------------------------------------------------------------- Auto-Ausrichtung (wie Orca, aber vor dem Anordnen)
// Bewertet Lagen nach Überhang (schlecht), Auflagefläche (gut), Grundfläche und Höhe; nur Lagen, die auf die Platte passen.
function orientScore(tri, q, scale) {
  const v = new THREE.Vector3(), n = new THREE.Vector3();
  let zmin = Infinity, zmax = -Infinity, xmin = Infinity, xmax = -Infinity, ymin = Infinity, ymax = -Infinity;
  const rot = [];
  for (const t of tri) {
    const pts = t.p.map(p => v.copy(p).applyQuaternion(q).multiplyScalar(scale).clone());
    for (const p of pts) {
      zmin = Math.min(zmin, p.z); zmax = Math.max(zmax, p.z); xmin = Math.min(xmin, p.x); xmax = Math.max(xmax, p.x);
      ymin = Math.min(ymin, p.y); ymax = Math.max(ymax, p.y);
    }
    rot.push({ pts, nz: n.copy(t.n).applyQuaternion(q).z, a: t.a * scale * scale });
  }
  let over = 0, contact = 0, total = 0;
  for (const r of rot) {
    total += r.a;
    const cz = (r.pts[0].z + r.pts[1].z + r.pts[2].z) / 3;
    if (r.nz < -0.97 && cz - zmin < 0.3) contact += r.a;          // liegt auf der Platte
    else if (r.nz < -0.707 && cz - zmin > 0.3) over += r.a * (-r.nz); // Überhang steiler als 45° → braucht Stützen
  }
  const w = xmax - xmin, d = ymax - ymin, h = zmax - zmin;
  const fits = (w <= bed.w - 10 && d <= bed.d - 10) || (d <= bed.w - 10 && w <= bed.d - 10);
  if (!fits || h > bed.h) return { score: Infinity };
  const T = Math.max(total, 1e-6);
  return { score: over / T * 1.0 - contact / T * 0.6 + (w * d) / (bed.w * bed.d) * 0.15 + h / bed.h * 0.1 };
}

function triangles(o, maxTri = 20000) {
  const pos = o.mesh.geometry.attributes.position;
  const step = Math.max(1, Math.floor(pos.count / 3 / maxTri));
  const out = [], own = new THREE.Vector3(o.sx ?? 1, o.sy ?? 1, o.sz ?? 1);   // einzeln gestreckte Achsen mitrechnen
  for (let i = 0; i + 2 < pos.count; i += 3 * step) {
    const p = [0, 1, 2].map(k => new THREE.Vector3().fromBufferAttribute(pos, i + k).multiply(own));
    if (own.x * own.y * own.z < 0) p.reverse();   // gespiegelt: Außenseite bleibt außen
    const n = new THREE.Vector3().subVectors(p[2], p[1]).cross(new THREE.Vector3().subVectors(p[0], p[1]));
    const a = n.length() / 2;
    if (a < 1e-9) continue;
    out.push({ p, n: n.normalize(), a: a * step });
  }
  return out;
}

/** Lage, in der die Seite mit der Normalen d unten liegt, mit möglichst wenig Drehung aus der Lage cur */
function layOn(d, cur, down) {
  const n = d.clone().applyQuaternion(cur).normalize();
  return new THREE.Quaternion().setFromUnitVectors(n, down).multiply(cur);
}

/** Hohes, schmales Teil: Höhe, die es liegend hätte. null, wenn Hinlegen nicht klar besser ist (z. B. mehr Überhang).
 *  Nur für wenige Teile gedacht, das Ergebnis wird je Lage gemerkt. */
export function lyingHeight(uid) {
  const o = objects.find(x => x.uid === uid);
  if (!o) return null;
  const key = [o.id, o.rx, o.ry, o.rz, o.s, o.sx, o.sy, o.sz].join();
  if (o._lie?.key === key) return o._lie.h;
  const box = o.bbox.getSize(new THREE.Vector3()), copy = { ...o, mesh: new THREE.Mesh(o.mesh.geometry, o.mesh.material.clone()) };   // eigenes Material: die Probelage darf das echte Teil nicht umfärben
  copy.mesh.updateMatrixWorld();
  let h = null;
  const before = scanFaces(o);
  if (autoOrient(copy, false, 3000)) {   // grob genügt für den Hinweis
    const now = copy.bbox.getSize(new THREE.Vector3()), after = scanFaces(copy);
    if (now.z < box.z * 0.6 && after.contact > before.contact * 2 && after.ceiling <= before.ceiling + 150) h = Math.round(now.z);
  }
  copy.mesh.material.dispose();
  o._lie = { key, h };
  return h;
}

/** Käme das Teil anders gelegt ohne Stützen aus? ok(Messung) entscheidet. Je Lage nur einmal gerechnet. */
export function freeLay(uid, ok) {
  const o = objects.find(x => x.uid === uid); if (!o) return false;
  const key = [o.id, o.rx, o.ry, o.rz, o.s, o.sx, o.sy, o.sz].join();
  if (o._free?.key === key) return o._free.yes;
  const copy = { ...o, _deep: null, _pi: null, mesh: new THREE.Mesh(o.mesh.geometry, o.mesh.material.clone()) };
  copy.mesh.updateMatrixWorld();
  const sz = () => copy.bbox.getSize(new THREE.Vector3());
  const yes = autoOrient(copy) && scanFaces(copy).contact > 100 && sz().z <= bed.h && sz().x <= bed.w - 12 && sz().y <= bed.d - 12 && ok(deep(copy));
  copy.mesh.material.dispose();
  o._free = { key, yes: !!yes };
  return o._free.yes;
}

// keepTilt = true: Lage (stehend/liegend) bleibt, nur Drehung um die Hochachse → gleiche Oberflächen wie gewählt
export function autoOrient(o, keepTilt = false, maxTri = 20000) {
  const tri = triangles(o, maxTri);
  if (!tri.length) return false;
  const scale = o.s / 100, down = new THREE.Vector3(0, 0, -1);
  // Kandidaten: aktuelle Lage, die 6 Achsrichtungen und die größten ebenen Flächen
  const areas = new Map();
  for (const t of tri) {
    const key = `${t.n.x.toFixed(2)},${t.n.y.toFixed(2)},${t.n.z.toFixed(2)}`;
    const e = areas.get(key) || { n: t.n.clone(), a: 0 };
    e.a += t.a;
    areas.set(key, e);
  }
  const cur = new THREE.Quaternion().setFromEuler(new THREE.Euler(o.rx * DEG, o.ry * DEG, o.rz * DEG, 'XYZ'));
  const cands = [cur];
  const dirs = [...[...areas.values()].sort((p, q) => q.a - p.a).slice(0, 14).map(e => e.n),
    ...[[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]].map(a => new THREE.Vector3(...a))];
  // auf kürzestem Weg aus der jetzigen Lage kippen, damit die eigene Drehung um die Hochachse erhalten bleibt
  if (!keepTilt) for (const d of dirs) cands.push(layOn(d, cur, down));
  let best = null;
  for (const q of cands) {
    const r = orientScore(tri, q, scale);
    if (!best || r.score < best.score - 1e-4) best = { ...r, q };
  }
  if (!best) return false;
  if (best.score === Infinity && !keepTilt) return false;
  if (!keepTilt && best.q === cur) return true;               // liegt schon am besten: nichts verdrehen
  const turned = !o.rx && !o.ry && Math.abs(o.rz % 90) > 0.5;  // selbst schräg gedreht: so lassen
  // um die Hochachse drehen, bis die Grundfläche (Bounding-Box) am kleinsten ist → mehr Teile pro Platte
  const pts = tri.flatMap(t => t.p).filter((_, i) => i % 3 === 0 || tri.length < 4000).map(p => p.clone().applyQuaternion(best.q));
  let bestZ = 0, bestA = Infinity;
  const area = ang => {
    const c = Math.cos(ang * DEG), sn = Math.sin(ang * DEG);
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (const p of pts) {
      const x = p.x * c - p.y * sn, y = p.x * sn + p.y * c;
      if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
    }
    return (x1 - x0) * (y1 - y0);
  };
  for (let ang = 0; ang < 180; ang += 3) { const a = area(ang); if (a < bestA - 1e-6) { bestA = a; bestZ = ang; } }
  for (let ang = bestZ - 3; ang <= bestZ + 3; ang += 0.25) { const a = area(ang); if (a < bestA - 1e-6) { bestA = a; bestZ = ang; } } // fein
  if (!keepTilt) bestZ = turned ? 0 : bestZ - 90 * Math.round(bestZ / 90);   // höchstens 45° drehen, nur um gerade zu liegen
  const qz = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), bestZ * DEG);
  const eu = new THREE.Euler().setFromQuaternion(qz.multiply(best.q), 'XYZ');
  o.rx = Math.round(eu.x / DEG * 100) / 100; o.ry = Math.round(eu.y / DEG * 100) / 100; o.rz = Math.round(eu.z / DEG * 100) / 100;
  updateObject(o);
  return true;
}

// Alle Teile der aktuellen Platte platzsparend drehen (Lage bleibt!) und danach anordnen (Überzählige → nächste Platte)
export async function orientAll() {
  const list = onPlate();
  if (!list.length) return toast('Keine Teile auf der Platte', true);
  toast(`Richte ${list.length} Teil(e) aus …`);
  await new Promise(r => setTimeout(r, 30));
  let n = 0;
  for (const o of list) { if (autoOrient(o, true)) n++; await new Promise(r => setTimeout(r, 0)); }
  arrange();
  const extra = plates.count > 1 ? ` – verteilt auf ${plates.count} Platten` : '';
  toast(`${n} Teil(e) platzsparend gedreht und angeordnet${extra} – Lage (stehend/liegend) unverändert`);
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
  const cur = new THREE.Quaternion().setFromEuler(new THREE.Euler(o.rx * DEG, o.ry * DEG, o.rz * DEG, 'XYZ'));
  const q = layOn(best.n, cur, new THREE.Vector3(0, 0, -1));   // eigene Drehung um die Hochachse bleibt
  const eu = new THREE.Euler().setFromQuaternion(q, 'XYZ');
  o.rx = Math.round(eu.x / DEG * 100) / 100; o.ry = Math.round(eu.y / DEG * 100) / 100; o.rz = Math.round(eu.z / DEG * 100) / 100;
  updateObject(o);
}

function setupPointer(canvas) {
  const ray = new THREE.Raycaster();
  const plane = new THREE.Plane(new THREE.Vector3(0, 0, 1), 0);
  let drag = null, downAt = null, touches = 0;
  const active = new Set(); // aktive Finger/Stifte (Zähler allein blieb bei pointercancel hängen)
  const dragPlane = new THREE.Plane(new THREE.Vector3(0, 0, 1), 0);
  const ndc = e => {
    const r = canvas.getBoundingClientRect();
    return new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  };
  let painting = false, paintId = null;
  const paintHit = e => {
    ray.setFromCamera(ndc(e), camera);
    return ray.intersectObject(paint.obj.mesh)[0];
  };
  // Stift: Druck → Pinselgröße, Stifttaste/Radierer-Ende → radieren
  const penScale = e => (e.pointerType === 'pen' && paint.pressure && e.pressure > 0) ? 0.3 + 1.2 * e.pressure : 1;
  const penErase = e => e.pointerType === 'pen' && (e.button === 5 || e.button === 2 || (e.buttons & 32) || (e.buttons & 2));
  // Vorschaukreis für die Pinselgröße (Stift schwebt über dem Modell)
  const ring = new THREE.Mesh(new THREE.RingGeometry(0.42, 0.5, 40), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.85, depthTest: false }));
  ring.renderOrder = 999; ring.visible = false; scene.add(ring);
  const showRing = (h, e) => {
    redraw();
    if (!h || paint.tool === 'fill') { ring.visible = false; return; }
    const n = h.face.normal.clone().transformDirection(h.object.matrixWorld);
    ring.position.copy(h.point).addScaledVector(n, 0.05);
    ring.lookAt(h.point.clone().add(n));
    ring.scale.setScalar(paint.size * penScale(e));
    ring.material.color.set(penErase(e) || paint.tool === 'erase' ? 0xff6b6b : 0xffffff);
    ring.visible = true;
  };
  canvas.addEventListener('pointerleave', () => { if (ring.visible) redraw(); ring.visible = false; });
  canvas.addEventListener('pointerdown', e => {
    active.add(e.pointerId); touches = active.size;
    downAt = { x: e.clientX, y: e.clientY };
    if (zone.on) {
      if (touches > 1) { zone.draft = null; drawZones(); controls.enabled = true; return; }
      ray.setFromCamera(ndc(e), camera);
      const p = new THREE.Vector3();
      if (ray.ray.intersectPlane(plane, p)) { zone.draft = { x0: p.x, y0: p.y, x1: p.x, y1: p.y, id: e.pointerId }; controls.enabled = false; }
      return;
    }
    if (paint.on) {
      if (e.pointerType === 'pen' && !paint.pen) { paint.pen = true; renderPaintBar(); }
      // mit Stift: Finger/Handballen malen nie, sie drehen und zoomen nur
      if (paint.pen && e.pointerType !== 'pen') { if (!painting) controls.enabled = true; return; }
      if (touches > 1 && e.pointerType !== 'pen') { painting = false; controls.enabled = true; return; }
      const h = paintHit(e);
      if (h) { painting = true; paintId = e.pointerId; controls.enabled = false; paintAt(h, penScale(e), penErase(e)); }
      return;
    }
    if (touches > 1) { if (drag && drag.moved) persist(); drag = null; controls.enabled = true; return; }
    ray.setFromCamera(ndc(e), camera);
    const hit = ray.intersectObjects(onPlate().map(o => o.mesh))[0];
    if (hit) {
      const o = hit.object.userData.obj;
      select(o);
      // Greifpunkt liegt auf der Oberfläche (Höhe z), nicht auf der Platte – sonst springt das Teil beim Anfassen
      dragPlane.constant = -hit.point.z;
      const p = new THREE.Vector3();
      if (!ray.ray.intersectPlane(dragPlane, p)) p.copy(hit.point);
      drag = { o, id: e.pointerId, sx: e.clientX, sy: e.clientY, dx: o.x - p.x, dy: o.y - p.y, moved: false, armed: false };
      controls.enabled = false;
      // Beim Auswählen klappt am PC die Spalte auf und die Ansicht wird schmaler: Loslassen trotzdem mitbekommen
      try { canvas.setPointerCapture(e.pointerId); } catch (_) { /* Zeiger schon weg */ }
    }
  }, { capture: true });
  canvas.addEventListener('pointermove', e => {
    if (e.pointerType === 'mouse' && !e.buttons && active.has(e.pointerId)) up(e);  // Loslassen verpasst: Ziehen beenden
    if (zone.on) {
      if (!zone.draft || e.pointerId !== zone.draft.id) return;
      ray.setFromCamera(ndc(e), camera);
      const p = new THREE.Vector3();
      if (ray.ray.intersectPlane(plane, p)) { zone.draft.x1 = p.x; zone.draft.y1 = p.y; drawZones(); }
      return;
    }
    if (paint.on) {
      if (painting && e.pointerId === paintId && paint.tool !== 'fill') {
        // Stift liefert viele Zwischenpunkte – alle nutzen, damit die Linie lückenlos wird
        const evs = e.getCoalescedEvents ? e.getCoalescedEvents() : [e];
        let h;
        for (const ev of (evs.length ? evs : [e])) { h = paintHit(ev); if (h) paintAt(h, penScale(ev), penErase(ev)); }
        showRing(h, e);  // letzter Treffer genügt (die Suche im Modell ist teuer)
      } else if (e.pointerType === 'pen' || e.pointerType === 'mouse') showRing(paintHit(e), e);
      return;
    }
    if (!drag || e.pointerId !== drag.id || active.size > 1) return;
    // erst ab ~8 px Fingerweg verschieben, damit ein Tippen das Teil nicht verrutscht
    if (!drag.armed) { if (Math.hypot(e.clientX - drag.sx, e.clientY - drag.sy) < 8) return; drag.armed = true; }
    ray.setFromCamera(ndc(e), camera);
    const p = new THREE.Vector3();
    if (!ray.ray.intersectPlane(dragPlane, p)) return;
    // Mittelpunkt bleibt auf der Platte (kein Springen ins „tote Feld“, auch bei flachem Blickwinkel)
    const minx = bed.minx || 0, miny = bed.miny || 0;
    drag.o.x = Math.min(minx + bed.w, Math.max(minx, p.x + drag.dx));
    drag.o.y = Math.min(miny + bed.d, Math.max(miny, p.y + drag.dy));
    drag.moved = true;
    updateObject(drag.o);
  });
  const up = e => {
    active.delete(e.pointerId); touches = active.size;
    if (zone.on) {
      const d = zone.draft;
      if (d && e.pointerId === d.id) finishZoneDraft(d);
      zone.draft = null;
      controls.enabled = true;
      drawZones();
      return;
    }
    if (paint.on) {
      if (e.pointerId === paintId || !painting) { painting = false; paintId = null; controls.enabled = true; }
      if (e.pointerType !== 'pen' && e.pointerType !== 'mouse') { ring.visible = false; redraw(); }
      return;
    }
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
const plateSnapshot = () => ({ plates: plates.count, plate_active: plates.active, plate: objects.map(({ uid, id, name, x, y, rx, ry, rz, s, sx, sy, sz, plate, extruder, settings, modifiers, ranges, variable_layer }) => ({ uid, id, name, x, y, rx, ry, rz, s, sx, sy, sz, plate, extruder, settings, modifiers, ranges, variable_layer })) });

// Teile einer Platte so, wie sie gespeichert werden (für „Auftrag neu bearbeiten“)
export const snapshotPlate = idx => plateSnapshot().plate.filter(o => o.plate === idx).map(o => ({ ...o, plate: 0 }));

// Rückgängig/Wiederholen: Schnappschüsse (JSON) des Platten-Zustands, aufgenommen bei jedem persist()
const hist = { cur: null, undo: [], redo: [], t: 0 };
const HIST_MAX = 60;
function histRecord() {
  const js = JSON.stringify(plateSnapshot());
  if (hist.cur === null) hist.cur = js;
  if (js === hist.cur) return;
  const now = Date.now();
  if (now - hist.t > 700 || !hist.undo.length) { hist.undo.push(hist.cur); if (hist.undo.length > HIST_MAX) hist.undo.shift(); } // schnelle Folgeänderungen (Regler) = ein Schritt
  hist.t = now;
  hist.cur = js;
  hist.redo = [];
  histButtons();
}
function histButtons() {
  const u = document.querySelector('[data-act="undo"]'), r = document.querySelector('[data-act="redo"]');
  if (u) u.disabled = !hist.undo.length;
  if (r) r.disabled = !hist.redo.length;
}
const SNAP_KEYS = ['name', 'x', 'y', 'rx', 'ry', 'rz', 's', 'sx', 'sy', 'sz', 'plate', 'extruder', 'settings', 'modifiers', 'ranges', 'variable_layer'];
async function applySnap(js) {
  const snap = JSON.parse(js);
  const want = new Map(snap.plate.map(p => [p.uid, p]));
  for (const o of [...objects]) if (!want.has(o.uid)) { scene.remove(o.mesh); objects.splice(objects.indexOf(o), 1); if (selected === o) select(null); }
  plates.count = Math.max(1, snap.plates || 1);
  for (const [uid, p] of want) {
    const o = objects.find(x => x.uid === uid);
    if (o) {
      if (o.id !== p.id) try { o.mesh.geometry = await geometry(p.id); o.id = p.id; } catch (_) { /* Modell gelöscht: Netz bleibt */ }   // z. B. nach „Netz reparieren“ oder „Vereinfachen“
      for (const k of SNAP_KEYS) o[k] = p[k]; updateObject(o);
    }
    else { try { await addObject({ id: p.id, name: p.name }, p); } catch (_) { /* Modell gelöscht */ } }
  }
  plates.active = Math.max(0, Math.min(snap.plate_active || 0, plates.count - 1));
  showPlate();
  if (selected) fillPanel();
  hist.cur = JSON.stringify(plateSnapshot());   // so, wie es jetzt wirklich ist: sonst zählte jede Abweichung als neuer Schritt
  histButtons();
  persist();
}
export async function undo() {
  if (!hist.undo.length) return toast('Nichts zum Rückgängigmachen');
  hist.redo.push(hist.cur);
  await applySnap(hist.undo.pop());
}
export async function redo() {
  if (!hist.redo.length) return toast('Nichts zum Wiederholen');
  hist.undo.push(hist.cur);
  await applySnap(hist.redo.pop());
}
document.addEventListener('keydown', e => {
  if (!(e.ctrlKey || e.metaKey) || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || !$('#plate-canvas')?.offsetParent) return;
  const k = e.key.toLowerCase();
  if (k === 'z' && !e.shiftKey) { e.preventDefault(); undo(); }
  else if (k === 'y' || (k === 'z' && e.shiftKey)) { e.preventDefault(); redo(); }
});

export function persist() {
  histRecord();
  emit('plate-changed');
  clearTimeout(persistT);
  persistT = setTimeout(() => {
    persistT = null;
    // WLAN kurz weg: nicht verwerfen, sondern in 3 s erneut versuchen (bis es klappt)
    saveState(plateSnapshot()).catch(() => { if (!persistT) persistT = setTimeout(() => { persistT = null; persist(); }, 3000); });
  }, 600);
}

// Seite wird neu geladen, geschlossen oder geht in den Hintergrund (Android): ausstehende Änderung sofort sichern
function flushPersist() {
  if (!persistT) return;
  clearTimeout(persistT);
  persistT = null;
  const snap = plateSnapshot();
  Object.assign(S.state, snap);
  try {
    fetch('api/state', { method: 'PUT', keepalive: true, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(snap) });
  } catch (_) { saveState(snap).catch(() => {}); }
}
window.addEventListener('pagehide', flushPersist);
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') flushPersist(); });

export async function restorePlate(list, count = 1, active = 0) {
  plates.count = Math.max(1, count || 1);
  plates.active = Math.max(0, Math.min(+active || 0, plates.count - 1));  // z. B. zurück aus Orca CAD: auf derselben Platte weiter
  for (const p of list || []) geometry(p.id).catch(() => {});  // alle gleichzeitig laden statt nacheinander
  for (const p of list || []) {
    try { await addObject({ id: p.id, name: p.name }, p); } catch (_) { /* Modell gelöscht */ }
  }
  hist.cur = JSON.stringify(plateSnapshot()); hist.undo = []; hist.redo = []; histButtons();
}

export async function addShape(body) {
  const info = await api(body.kind === 'text' ? 'models/text' : 'models/primitive', { method: 'POST', json: body });
  const o = await addObject(info);
  select(o);
  return o;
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
      // Am Handy bleibt der Blick auf Platte, Filament und „Slicen“ frei; ein Tipp aufs Teil öffnet sein Fenster
      if (last && innerWidth >= 900) select(last);
      else if (last) { select(null); toast(`${last.name} liegt auf der Platte. Antippen zum Drehen oder Ändern.`); }
    } catch (e) { toast(`${f.name}: ${e.message}`, true); }
  }
}

export function plateForSlicing(idx = plates.active) {
  // nur Teile dieser Platte, die ganz auf der Platte liegen
  return objects.filter(o => o.plate === idx && o.inside).map(o => ({ id: o.id, uid: o.uid, name: o.name, matrix: o.mesh.matrixWorld.elements.slice(),
    extruder: Math.min(o.extruder || 1, slotColors.length), settings: o.settings,
    modifiers: (o.modifiers || []).map(m => ({ shape: m.shape, size: [m.sx, m.sy, m.sz], center: modCenter(o, m), settings: cleanSet(m.settings), name: m.name })),
    ranges: (o.ranges || []).map(r => ({ min_z: r.min_z, max_z: r.max_z, settings: cleanSet(r.settings) })).filter(r => r.max_z > r.min_z && Object.keys(r.settings).length),
    variable_layer: autoLayer(o, idx) }));
}
// Variable Schichthöhe: eigene Wahl am Teil gilt immer ({off} = ausdrücklich gleich hoch). Ohne Wahl und mit „Max. Qualität“
// (autoVl) bekommen Teile mit Schrägen und Rundungen feinere Schichten. Ausnahme: mehrere Teile mit mehreren Filamenten,
// denn verschieden hohe Schichten würden dort die Zahl der Filamentwechsel etwa verdoppeln.
let autoVl = () => false;
export const setAutoLayer = f => { autoVl = f; };
const ROUND = 60;                                             // mm² Schräge, ab der es sich lohnt
export function autoLayer(o, idx = o.plate) {
  if (o.variable_layer) return o.variable_layer.off ? null : o.variable_layer;
  if (!autoVl() || o.settings?.layer_height || (o.ranges || []).some(r => r.settings?.layer_height) || faces(o).slope < ROUND) return null;
  const on = objects.filter(x => x.plate === idx && x.inside);
  if (on.length > 1 && (new Set(on.map(x => x.extruder || 1)).size > 1 || on.some(x => x.mesh.geometry.userData.faceExt))) return null;
  return { quality: 0.8, auto: true };
}

const cleanSet = st => Object.fromEntries(Object.entries(st || {}).filter(([, v]) => v !== '' && v != null));
// Modifier-Mitte in Plattenkoordinaten: Position relativ zur Objektmitte (X/Y) bzw. zur Unterseite (Z)
function modCenter(o, m) {
  const c = o.bbox.getCenter(new THREE.Vector3());
  return [c.x + (m.px || 0), c.y + (m.py || 0), o.bbox.min.z + (m.pz ?? m.sz / 2)];
}

// Modifier halbtransparent anzeigen
const modGroup = new THREE.Group();
function drawModifiers() {
  if (!scene) return;
  if (!modGroup.parent) scene.add(modGroup);
  if (modGroup.children.length) redraw();
  disposeGroup(modGroup);
  for (const o of objects) {
    if (o.plate !== plates.active || !o.modifiers?.length) continue;
    for (const m of o.modifiers) {
      const g = m.shape === 'cylinder' ? new THREE.CylinderGeometry(m.sx / 2, m.sx / 2, m.sz, 32).rotateX(Math.PI / 2).scale(1, m.sy / m.sx, 1)
        : m.shape === 'sphere' ? new THREE.SphereGeometry(0.5, 24, 16).scale(m.sx, m.sy, m.sz) : new THREE.BoxGeometry(m.sx, m.sy, m.sz);
      const mesh = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: 0xf0a020, transparent: true, opacity: 0.22, depthWrite: false, depthTest: false }));
      mesh.renderOrder = 10;  // liegt meist im Teil → durch das Teil hindurch zeichnen
      mesh.position.set(...modCenter(o, m));
      const edges = new THREE.LineSegments(new THREE.EdgesGeometry(g), new THREE.LineBasicMaterial({ color: 0xf0a020, depthTest: false, transparent: true, opacity: 0.9 }));
      edges.renderOrder = 11;
      edges.position.copy(mesh.position);
      modGroup.add(mesh, edges);
      redraw();
    }
  }
}

const RANGE_FIELDS = [['layer_height', 'Schichthöhe mm', '0.01'], ['sparse_infill_density', 'Füllung %', ''], ['wall_loops', 'Wände', '1']];
const MOD_FIELDS = [['sparse_infill_density', 'Füllung %', ''], ['wall_loops', 'Wände', '1'], ['top_shell_layers', 'Obere Schichten', '1']];
const PATTERNS = '<option value="">Füllmuster: Profil</option><option value="gyroid">Gyroid</option><option value="grid">Gitter</option><option value="cubic">Kubisch</option><option value="honeycomb">Wabe</option><option value="concentric">Konzentrisch</option><option value="rectilinear">Geradlinig</option>';

function renderExtras(o) {
  $('#obj-vlh').value = o.variable_layer ? (o.variable_layer.off ? 'off' : String(o.variable_layer.quality)) : '';
  const h = o.bbox.getSize(new THREE.Vector3()).z;
  $('#obj-ranges').innerHTML = (o.ranges || []).map((r, i) => `<div class="item range-item" data-i="${i}">
      <div class="row space" style="margin:0"><b class="small">Bereich ${i + 1}: ${esc(r.min_z)}–${esc(r.max_z)} mm</b><button class="ghost danger small-btn" data-del>✕</button></div>
      <div class="mini-grid"><label>von mm<input type="number" step="0.5" data-k="min_z" value="${esc(r.min_z)}"></label><label>bis mm<input type="number" step="0.5" data-k="max_z" value="${esc(r.max_z)}"></label><span></span>
      ${RANGE_FIELDS.map(([k, l, st]) => `<label>${l}<input data-s="${k}" ${st ? `type="number" step="${st}"` : 'type="text" inputmode="decimal"'} placeholder="Profil" value="${esc(r.settings?.[k])}"></label>`).join('')}</div></div>`).join('');
  $('#obj-ranges').querySelectorAll('.range-item').forEach(el => {
    const r = o.ranges[+el.dataset.i];
    el.querySelector('[data-del]').onclick = () => { o.ranges.splice(+el.dataset.i, 1); persist(); renderExtras(o); };
    el.querySelectorAll('[data-k]').forEach(inp => inp.onchange = () => { r[inp.dataset.k] = Math.max(0, Math.min(h, parseFloat(inp.value) || 0)); persist(); renderExtras(o); });
    el.querySelectorAll('[data-s]').forEach(inp => inp.onchange = () => { let v = inp.value.trim(); if (inp.dataset.s === 'sparse_infill_density' && v && !v.endsWith('%')) v += '%'; r.settings[inp.dataset.s] = v; persist(); });
  });
  $('#obj-mods').innerHTML = (o.modifiers || []).map((m, i) => `<div class="item mod-item" data-i="${i}">
      <div class="row space" style="margin:0"><select data-k="shape"><option value="cube">Quader</option><option value="cylinder">Zylinder</option><option value="sphere">Kugel</option></select><button class="ghost danger small-btn" data-del>✕</button></div>
      <div class="mini-grid">
        <label>Größe X<input type="number" step="1" data-k="sx" value="${esc(m.sx)}"></label><label>Größe Y<input type="number" step="1" data-k="sy" value="${esc(m.sy)}"></label><label>Größe Z<input type="number" step="1" data-k="sz" value="${esc(m.sz)}"></label>
        <label>Versatz X<input type="number" step="1" data-k="px" value="${esc(m.px || 0)}"></label><label>Versatz Y<input type="number" step="1" data-k="py" value="${esc(m.py || 0)}"></label><label>Mitte Z ab unten<input type="number" step="1" data-k="pz" value="${esc(m.pz ?? m.sz / 2)}"></label>
        ${MOD_FIELDS.map(([k, l, st]) => `<label>${l}<input data-s="${k}" ${st ? `type="number" step="${st}"` : 'type="text" inputmode="decimal"'} placeholder="Profil" value="${esc(m.settings?.[k])}"></label>`).join('')}
      </div><select data-s="sparse_infill_pattern">${PATTERNS}</select></div>`).join('');
  $('#obj-mods').querySelectorAll('.mod-item').forEach(el => {
    const m = o.modifiers[+el.dataset.i];
    el.querySelector('[data-k=shape]').value = m.shape;
    el.querySelector('[data-s=sparse_infill_pattern]').value = m.settings?.sparse_infill_pattern || '';
    el.querySelector('[data-del]').onclick = () => { o.modifiers.splice(+el.dataset.i, 1); persist(); renderExtras(o); drawModifiers(); };
    el.querySelectorAll('[data-k]').forEach(inp => inp.onchange = () => { m[inp.dataset.k] = inp.dataset.k === 'shape' ? inp.value : (parseFloat(inp.value) || 0); persist(); drawModifiers(); });
    el.querySelectorAll('[data-s]').forEach(inp => inp.onchange = () => { let v = inp.value.trim(); if (inp.dataset.s === 'sparse_infill_density' && v && !v.endsWith('%')) v += '%'; m.settings[inp.dataset.s] = v; persist(); });
  });
}

export function addRange() {
  const o = selected; if (!o) return;
  const h = +o.bbox.getSize(new THREE.Vector3()).z.toFixed(1);
  (o.ranges = o.ranges || []).push({ min_z: +(h / 2).toFixed(1), max_z: h, settings: {} });
  persist(); renderExtras(o);
}

export function addModifier() {
  const o = selected; if (!o) return;
  const s = o.bbox.getSize(new THREE.Vector3());
  const d = Math.max(4, Math.round(Math.min(s.x, s.y) / 3));
  (o.modifiers = o.modifiers || []).push({ shape: 'cylinder', sx: d, sy: d, sz: +s.z.toFixed(1), px: 0, py: 0, pz: +(s.z / 2).toFixed(1), settings: { sparse_infill_density: '80%' }, name: 'Modifier' });
  persist(); renderExtras(o); drawModifiers();
}

export function setVariableLayer(v) {
  if (!selected) return;
  selected.variable_layer = v === 'off' ? { off: true } : v ? { quality: +v } : null;
  persist();
}

export function plateCount(idx) { return objects.filter(o => o.plate === idx).length; }

// ---------------------------------------------------------------- Orca CAD (Verknüpfung)
export const selectedObject = () => selected;
export function setExtruder(uid, n) {
  const o = objects.find(x => x.uid === uid); if (!o) return;
  o.extruder = n; colorObject(o); if (o === selected) fillPanel(); persist(); redraw();
}
/** Einstellung eines Teils setzen (Import aus Text/KI). '' entfernt sie wieder. */
export function setObjectSetting(uid, key, value) {
  const o = objects.find(x => x.uid === uid);
  if (!o) return false;
  o.settings = o.settings || {};
  if (value === '' || value == null) delete o.settings[key]; else o.settings[key] = String(value);
  if (o === selected) fillPanel();
  persist();
  return true;
}
const lage = o => [o.id, o.rx, o.ry, o.rz, o.s, o.sx, o.sy, o.sz].join();
function faces(o) {
  const key = lage(o);
  if (!o._pi || o._pi.key !== key) o._pi = { key, ...scanFaces(o) };
  return o._pi;
}
/** Teil in seiner Lage genau vermessen (analyze.js): Überhänge, Brücken, dünne Wände, Standfestigkeit. null = keine Aussage möglich. */
export function measure(uid) {
  const o = objects.find(x => x.uid === uid); if (!o) return null;
  return deep(o);
}
function deep(o) {
  const key = lage(o);
  if (o._deep?.key === key) return o._deep.a;
  const pos = o.mesh.geometry.attributes.position, ix = o.mesh.geometry.index, e = o.mesh.matrixWorld.elements, n = ix ? ix.count : pos.count;
  let a = null;
  if (n <= 4.5e6) {                                           // riesige Netze (über 1,5 Mio. Dreiecke) würden die App spürbar anhalten
    const p = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      const g = ix ? ix.getX(i) : i, x = pos.getX(g), y = pos.getY(g), z = pos.getZ(g);
      p[i * 3] = e[0] * x + e[4] * y + e[8] * z; p[i * 3 + 1] = e[1] * x + e[5] * y + e[9] * z; p[i * 3 + 2] = e[2] * x + e[6] * y + e[10] * z;
    }
    try { a = analyze(p); } catch (err) { console.error(err); }
  }
  o._deep = { key, a };
  return a;
}
// Kennwerte der Teile für den Vorab-Check: Auflagefläche und flache Unterseiten (mm²), je Lage zwischengespeichert.
const centerOff = o => { const c = o.bbox.getCenter(new THREE.Vector3()); return [c.x - ((bed.minx || 0) + bed.w / 2), c.y - ((bed.miny || 0) + bed.d / 2)]; };
export function partInfo(idx = plates.active) {
  return objects.filter(o => o.plate === idx && o.bbox).map(o => {
    faces(o);
    const s = o.settings || {};
    const sz = o.bbox.getSize(new THREE.Vector3()), fit = m => ((sz.x <= bed.w - m && sz.y <= bed.d - m) || (sz.y <= bed.w - m && sz.x <= bed.d - m)) && sz.z <= bed.h;
    return { uid: o.uid, name: o.name, fine: !!autoLayer(o)?.auto, big: !fit(0), tight: !fit(10) && Math.hypot(...centerOff(o)) > 1, scale: o.s, excl: exclDepth(o), size: [sz.x, sz.y, sz.z].map(Math.round), inside: o.inside, inZone: o.inZone, ranges: o.ranges || [], varLayer: autoLayer(o, idx) ? [autoLayer(o, idx), o.id] : null, settings: s, extruder: o.extruder || 1,
      height: o.bbox.max.z - o.bbox.min.z,
      edge: Math.min(o.bbox.min.x - (bed.minx || 0), o.bbox.min.y - (bed.miny || 0), (bed.minx || 0) + bed.w - o.bbox.max.x, (bed.miny || 0) + bed.d - o.bbox.max.y), contact: o._pi.contact, ceiling: o._pi.ceiling, volume: Math.abs(o._pi.volume), surface: o._pi.surface,
      length: Math.max(o.bbox.max.x - o.bbox.min.x, o.bbox.max.y - o.bbox.min.y, o.bbox.max.z - o.bbox.min.z), supPaint: !!o.mesh.geometry.userData.faceSup };
  });
}
function scanFaces(o) {
  const pos = o.mesh.geometry.attributes.position, idx = o.mesh.geometry.index, e = o.mesh.matrixWorld.elements;
  const n = idx ? idx.count : pos.count, z0 = o.bbox.min.z, p = new Float64Array(9);
  let contact = 0, ceiling = 0, volume = 0, surface = 0, slope = 0;
  for (let i = 0; i < n; i += 3) {
    for (let k = 0; k < 3; k++) {
      const g = idx ? idx.getX(i + k) : i + k, x = pos.getX(g), y = pos.getY(g), z = pos.getZ(g);
      p[k * 3] = e[0] * x + e[4] * y + e[8] * z + e[12];
      p[k * 3 + 1] = e[1] * x + e[5] * y + e[9] * z + e[13];
      p[k * 3 + 2] = e[2] * x + e[6] * y + e[10] * z + e[14];
    }
    const lo = Math.min(p[2], p[5], p[8]), hi = Math.max(p[2], p[5], p[8]);
    const ax = p[3] - p[0], ay = p[4] - p[1], az = p[5] - p[2], bx = p[6] - p[0], by = p[7] - p[1], bz = p[8] - p[2];
    const nx = ay * bz - az * by, ny = az * bx - ax * bz, nz = ax * by - ay * bx, len = Math.sqrt(nx * nx + ny * ny + nz * nz);
    surface += len / 2;
    volume += (p[0] * nx + p[1] * ny + (p[2] - z0) * nz) / 6;
    if (hi - z0 <= 0.05) { contact += Math.abs(nz) / 2; continue; }
    if (lo - z0 >= 1 && nz < -0.9 * len) ceiling -= nz / 2;
    if (hi - z0 > 0.6 && Math.abs(nz) > 0.42 * len && Math.abs(nz) < 0.999 * len) slope += len / 2;   // Rundungen und flache Schrägen
  }
  return { contact, ceiling, volume, surface, slope };
}
/** Paare von Teilen, die wirklich ineinander stehen: Säulenproben im gemeinsamen Bereich, damit Teile in Ringen oder unter Brücken nicht stören. */
export function collisions(idx = plates.active) {
  const l = objects.filter(o => o.plate === idx && o.bbox), out = [];
  for (let i = 0; i < l.length; i++) for (let j = i + 1; j < l.length; j++) {
    const a = l[i], b = l[j];
    if (!a.bbox.intersectsBox(b.bbox)) continue;
    const key = a.mesh.matrixWorld.elements.join() + '|' + b.id + b.mesh.matrixWorld.elements.join();
    a._hit ||= {};
    if (a._hit[b.uid]?.key !== key) a._hit[b.uid] = { key, hit: intersects(a, b) };
    if (a._hit[b.uid].hit) out.push([a.name, b.name]);
  }
  return out;
}
const GRID = 24;
function intersects(a, b) {
  const x0 = Math.max(a.bbox.min.x, b.bbox.min.x), y0 = Math.max(a.bbox.min.y, b.bbox.min.y);
  const dx = (Math.min(a.bbox.max.x, b.bbox.max.x) - x0) / GRID, dy = (Math.min(a.bbox.max.y, b.bbox.max.y) - y0) / GRID;
  if (Math.min(dx, dy) * GRID < 0.2) return false;           // berühren sich höchstens
  const ca = columns(a, x0, y0, dx, dy), cb = columns(b, x0, y0, dx, dy);
  for (let c = 0; c < ca.length; c++) {
    const p = ca[c], q = cb[c];
    if (!p || !q || p.length % 2 || q.length % 2) continue;  // offenes Netz an dieser Stelle: keine Aussage
    p.sort((m, n) => m - n); q.sort((m, n) => m - n);
    for (let i = 0; i < p.length; i += 2) for (let j = 0; j < q.length; j += 2) if (Math.min(p[i + 1], q[j + 1]) - Math.max(p[i], q[j]) > 0.2) return true;
  }
  return false;
}
/** Höhen, in denen senkrechte Linien durch das Raster die Oberfläche schneiden (leicht versetzt, damit keine Kante getroffen wird). */
function columns(o, x0, y0, dx, dy) {
  const pos = o.mesh.geometry.attributes.position, ix = o.mesh.geometry.index, e = o.mesh.matrixWorld.elements, n = ix ? ix.count : pos.count;
  const out = new Array(GRID * GRID), px = [0, 0, 0], py = [0, 0, 0], pz = [0, 0, 0], ox = x0 + dx * 0.4871, oy = y0 + dy * 0.5237;
  for (let i = 0; i < n; i += 3) {
    for (let k = 0; k < 3; k++) {
      const g = ix ? ix.getX(i + k) : i + k, x = pos.getX(g), y = pos.getY(g), z = pos.getZ(g);
      px[k] = (e[0] * x + e[4] * y + e[8] * z + e[12] - ox) / dx; py[k] = (e[1] * x + e[5] * y + e[9] * z + e[13] - oy) / dy;
      pz[k] = e[2] * x + e[6] * y + e[10] * z + e[14];
    }
    const c0 = Math.max(0, Math.ceil(Math.min(px[0], px[1], px[2]))), c1 = Math.min(GRID - 1, Math.floor(Math.max(px[0], px[1], px[2])));
    if (c0 > c1) continue;
    const r0 = Math.max(0, Math.ceil(Math.min(py[0], py[1], py[2]))), r1 = Math.min(GRID - 1, Math.floor(Math.max(py[0], py[1], py[2])));
    if (r0 > r1) continue;
    const d = (py[1] - py[2]) * (px[0] - px[2]) + (px[2] - px[1]) * (py[0] - py[2]);
    if (Math.abs(d) < 1e-12) continue;
    for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) {
      const u = ((py[1] - py[2]) * (c - px[2]) + (px[2] - px[1]) * (r - py[2])) / d, v = ((py[2] - py[0]) * (c - px[2]) + (px[0] - px[2]) * (r - py[2])) / d;
      if (u >= 0 && v >= 0 && u + v < 1) (out[r * GRID + c] ||= []).push(u * pz[0] + v * pz[1] + (1 - u - v) * pz[2]);
    }
  }
  return out;
}
/** Gibt es für dieses Teil eine Lage mit richtiger Auflage? (Kugel: nein) Je Teil gemerkt, dreht nichts. */
export function canLay(uid) {
  const o = objects.find(x => x.uid === uid); if (!o) return false;
  const key = lage(o);
  if (o._lay?.key === key) return o._lay.ok;
  const copy = { ...o, _pi: null, mesh: new THREE.Mesh(o.mesh.geometry, o.mesh.material.clone()) };
  copy.mesh.updateMatrixWorld();
  const ok = !!autoOrient(copy, false, 3000) && scanFaces(copy).contact >= 5;
  copy.mesh.material.dispose();
  o._lay = { key, ok };
  return ok;
}
/** Löcher im Netz? {open} vom Server, je Modell nur einmal gefragt. null = unbekannt */
export async function meshCheck(uid) {
  const o = objects.find(x => x.uid === uid); if (!o) return null;
  if (!meshInfo.has(o.id)) try { meshInfo.set(o.id, await api(`models/${o.id}/check`)); } catch (_) { return null; }
  return meshInfo.get(o.id);
}
/** Oben offen, z. B. eine Vase nur aus Außenhaut? Liefert die Größe der Öffnung in mm, sonst 0. Zählt so, wie das Teil gerade liegt. */
async function openTop(o) {
  const list = (await meshCheck(o.uid))?.openings || [], h = o.bbox.max.z - o.bbox.min.z, m = o.mesh.matrixWorld;
  if (h < 5) return 0;
  const hit = list.find(x => x.size >= 5 && Math.abs(new THREE.Vector3(...x.n).transformDirection(m).z) > 0.7
    && new THREE.Vector3(...x.p).applyMatrix4(m).z > o.bbox.max.z - h * 0.15);
  return hit ? Math.round(hit.size) : 0;
}
/** Vor dem Reparieren: Soll die Öffnung oben bleiben? 'close' = Netz schließen, 'vase' = Vasenmodus, null = nichts tun. */
async function askOpening(o) {
  const mm = await openTop(o);
  if (!mm) return 'close';
  // Ohne Wandstärke füllt Orca das Teil beim Slicen immer aus. Offen bleibt es nur im Vasenmodus, und der gilt für die ganze Platte.
  const text = `„${o.name}“ ist oben offen (etwa ${mm} mm) und besteht nur aus einer Außenhaut ohne Wandstärke. So druckt Orca es gefüllt und oben zu.`;
  if (objects.filter(x => x.plate === o.plate).length > 1)
    return await dialog(`${text}\n\nOffen bleibt es nur im Vasenmodus. Dafür muss es allein auf der Platte liegen.`, { okText: 'Oben schließen' }) ? 'close' : null;
  const a = await dialog(`${text}\n\nIst es eine Vase oder ein Behälter? Im Vasenmodus bleibt es oben offen und bekommt eine einzige Wand.`, { okText: 'Offen lassen (Vasenmodus)', extraText: 'Oben schließen' });
  return a === 'extra' ? 'close' : a ? 'vase' : null;
}
function vaseMode() { S.edits.process.spiral_mode = '1'; emit('edits-changed'); return 'Vasenmodus ist an: eine Wand, oben offen'; }
/** Netz reparieren (Vorab-Check). Liefert die Meldung für den Bediener, '' = abgebrochen. */
export async function repairPart(uid) {
  const o = objects.find(x => x.uid === uid), how = await askOpening(o);
  if (how !== 'close') return how ? vaseMode() : '';
  const info = await api(`models/${o.id}/repair`, { method: 'POST', json: {} });
  o.id = info.id; o.mesh.geometry = await geometry(info.id);
  updateObject(o); meshInfo.set(info.id, info.report.after); fixed(info.id); persist(); redraw();
  return info.report.after.open_edges ? 'Netz geprüft, größere Löcher füllt Orca beim Slicen' : 'Löcher sind geschlossen';
}
const FIXED = 'om_fixed', noFix = new Set();   // schon repariert: nicht noch einmal anbieten, auch nach dem Neuladen
try { for (const id of JSON.parse(localStorage.getItem(FIXED)) || []) noFix.add(id); } catch (_) { /* nichts gemerkt */ }
function fixed(id) {
  noFix.add(id);
  try { localStorage.setItem(FIXED, JSON.stringify([...noFix].slice(-50))); } catch (_) { /* Speicher voll oder gesperrt */ }
}
export const repaired = uid => noFix.has(objects.find(x => x.uid === uid)?.id);
/** „Beste Lage“ für mehrere Teile (Vorab-Check). Liefert die uids, für die es keine Lage mit richtiger Auflage gibt, z. B. Kugeln. */
export function orientParts(uids) {
  const left = [];
  for (const o of objects.filter(x => uids.includes(x.uid))) {
    keepPlace(o, () => autoOrient(o));
    if (overlaps(o)) findFreeSpot(o, centerOf(o));
    if (scanFaces(o).contact < 5) left.push(o.uid);
  }
  persist(); redraw();
  return left;
}
/** Zu großes Teil auf Plattengröße verkleinern (mit etwas Luft) und in die Mitte legen. Liefert die neue Größe in %. */
export function shrinkToFit(uid) {
  const o = objects.find(x => x.uid === uid), sz = o.bbox.getSize(new THREE.Vector3());
  const f = Math.min((bed.w - 12) / sz.x, (bed.d - 12) / sz.y, bed.h / sz.z, 1);
  o.s = Math.floor(o.s * f * 10) / 10;
  updateObject(o); findFreeSpot(o); persist(); redraw();
  return o.s;
}
export const bedSize = () => [Math.round(bed.w), Math.round(bed.d)];
export const colors = () => slotColors.slice();

// Teil aus Orca CAD zurück: bearbeitetes Modell ersetzt das alte (Lage, Drehung, Größe bleiben)
export async function replaceModel(uid, info) {
  const o = objects.find(x => x.uid === uid);
  if (!o) return null;
  o.id = info.id; o.name = info.name;
  if (info.extruder) o.extruder = info.extruder;
  o.mesh.geometry = await geometry(info.id);
  updateObject(o);
  persist();
  return o;
}

// ---------------------------------------------------------------- Sperrzonen (Teil liegt noch auf der Platte)
// Je Platte Rechtecke + Höhe des liegenden Teils. Der Server gibt sie Orca als Kollisionsvolumen: keine Teile, kein
// Rand und keine Leerfahrten dort. Gespeichert in S.state.keepout { plattenNr: [{x0,y0,x1,y1,h}] }.
const ZONE_MARGIN = 5;  // wie KEEPOUT_MARGIN im Server
export const zone = { on: false, draft: null, h: 20 };
const zoneGroup = new THREE.Group();

export function zonesFor(idx = plates.active) {
  return ((S.state && S.state.keepout) || {})[idx] || [];
}

function saveZones(idx, list) {
  const all = { ...((S.state && S.state.keepout) || {}) };
  if (list.length) all[idx] = list; else delete all[idx];
  S.state.keepout = all;  // sofort anzeigen, Server folgt
  saveState({ keepout: all }).catch(e => toast('Sperrzone nicht gespeichert: ' + e.message, true));
  objects.forEach(o => { if (o.plate === idx) updateObject(o); });
  drawZones();
  showPlateTabsOnly();
}

function shiftZones(idx, only) {
  const old = (S.state && S.state.keepout) || {};
  if (!Object.keys(old).length) return;
  const all = {};
  for (const [k, v] of Object.entries(old)) {
    const i = +k;
    if (i === idx) continue;  // gelöschte/geleerte Platte: Zone weg
    all[only || i < idx ? i : i - 1] = v;
  }
  S.state.keepout = all;
  saveState({ keepout: all }).catch(() => {});
}

function showPlateTabsOnly() { showPlate(plates.active); }

function zoneMesh(z, draft) {
  const g = new THREE.Group();
  const w = Math.abs(z.x1 - z.x0), d = Math.abs(z.y1 - z.y0), h = z.h > 0 ? z.h : 8;
  const cx = (z.x0 + z.x1) / 2, cy = (z.y0 + z.y1) / 2;
  const box = new THREE.Mesh(new THREE.BoxGeometry(w, d, h),
    new THREE.MeshBasicMaterial({ color: 0xff9800, transparent: true, opacity: draft ? .25 : .35, depthWrite: false }));
  box.position.set(cx, cy, h / 2);
  g.add(box);
  const edges = new THREE.LineSegments(new THREE.EdgesGeometry(box.geometry), new THREE.LineBasicMaterial({ color: 0xffb74d }));
  edges.position.copy(box.position);
  g.add(edges);
  // Sicherheitsabstand gestrichelt auf der Platte
  const m = ZONE_MARGIN, x0 = Math.min(z.x0, z.x1) - m, x1 = Math.max(z.x0, z.x1) + m, y0 = Math.min(z.y0, z.y1) - m, y1 = Math.max(z.y0, z.y1) + m;
  const pts = [x0, y0, .2, x1, y0, .2, x1, y0, .2, x1, y1, .2, x1, y1, .2, x0, y1, .2, x0, y1, .2, x0, y0, .2];
  const lg = new THREE.BufferGeometry();
  lg.setAttribute('position', new THREE.Float32BufferAttribute(pts, 3));
  const dash = new THREE.LineSegments(lg, new THREE.LineDashedMaterial({ color: 0xff9800, dashSize: 3, gapSize: 2 }));
  dash.computeLineDistances();
  g.add(dash);
  return g;
}

function drawZones() {
  if (!scene) return;
  if (!zoneGroup.parent) scene.add(zoneGroup);
  redraw();
  disposeGroup(zoneGroup);
  zonesFor(plates.active).forEach(z => zoneGroup.add(zoneMesh(z)));
  if (zone.draft) zoneGroup.add(zoneMesh({ ...zone.draft, h: zone.h }, true));
}

function finishZoneDraft(d) {
  const minx = bed.minx || 0, miny = bed.miny || 0;
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const z = { x0: clamp(Math.min(d.x0, d.x1), minx, minx + bed.w), y0: clamp(Math.min(d.y0, d.y1), miny, miny + bed.d),
    x1: clamp(Math.max(d.x0, d.x1), minx, minx + bed.w), y1: clamp(Math.max(d.y0, d.y1), miny, miny + bed.d), h: zone.h };
  const list = zonesFor(plates.active);
  if (z.x1 - z.x0 < 3 || z.y1 - z.y0 < 3) {
    // nur angetippt: Zone unter dem Finger löschen
    const k = list.findIndex(q => d.x0 >= q.x0 && d.x0 <= q.x1 && d.y0 >= q.y0 && d.y0 <= q.y1);
    if (k >= 0) { saveZones(plates.active, list.filter((_, i) => i !== k)); toast(`Sperrzone ${k + 1} entfernt`); }
    return;
  }
  if (list.length >= 10) return toast('Höchstens 10 Sperrzonen je Platte', true);
  const r = v => Math.round(v * 10) / 10;
  saveZones(plates.active, [...list, { x0: r(z.x0), y0: r(z.y0), x1: r(z.x1), y1: r(z.y1), h: r(z.h) }]);
  const bad = objects.filter(o => o.plate === plates.active && o.inZone).length;
  toast(bad ? `Sperrzone ${list.length + 1} gesetzt – ${bad} Teil(e) liegen darin (rot): „Anordnen“ tippen` : `Sperrzone ${list.length + 1} gesetzt`);
}

export function startZones() {
  if (paint.on) return;
  select(null);
  zone.on = true;
  document.body.classList.add('zoning');
  $('#zone-bar').classList.remove('hidden');
  $('#zone-h').value = zone.h;
  setView('top');
  drawZones();
}

export function stopZones() {
  zone.on = false;
  zone.draft = null;
  document.body.classList.remove('zoning');
  $('#zone-bar').classList.add('hidden');
  drawZones();
}

export function clearZones() {
  if (!zonesFor().length) return;
  saveZones(plates.active, []);
  toast('Sperrzonen dieser Platte entfernt');
}

export function setZoneHeight(v) {
  const h = Math.max(0, Math.min(bed.h || 250, Number(v) || 0));
  zone.h = h;
  // Höhe gilt auch für die zuletzt gezeichnete Zone (meist will man genau die anpassen)
  const list = zonesFor();
  if (list.length) saveZones(plates.active, list.map((z, i) => i === list.length - 1 ? { ...z, h } : z));
}
