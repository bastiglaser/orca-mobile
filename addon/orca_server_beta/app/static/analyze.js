// Druck-Vorschau ohne Slicen: vermisst ein Teil in seiner Lage und findet Stellen, die beim Druck typischerweise schiefgehen.
// Reine Rechnung auf Dreiecken (kein three.js, kein DOM), deshalb auch in Node testbar (tests/analyze_test.mjs).
//
// 1. Säulen: Von unten nach oben wird je Rasterpunkt notiert, wo Material beginnt und endet. Beginnt es in der Luft, zeigt der
//    Vergleich mit den Nachbarn, ob die Stelle schwebt, übersteht (nur eine Seite hält) oder eine Brücke ist (beide Seiten halten).
// 2. Schnitte: In mehreren Höhen wird die Wandstärke entlang von Linien gemessen.

const SLOPE = 0.33;        // Anstieg je mm zur Seite, ab dem eine Schräge ohne Stütze hält (70° zur Senkrechten = 0,36, mit Luft fürs Raster)
const GROUND = 0.6;        // darunter zählt Material als „auf der Platte“ (Fasen und Rundungen am Fuß)

/**
 * pos: Float32/64Array mit x,y,z je Ecke (9 Werte je Dreieck, Plattenlage, mm).
 * → null, wenn das Netz offen/fehlerhaft ist, sonst
 *   { steep:{angle,area} = Unterseiten zwischen 45 und 70°, floating:{area,z}, overhang:{reach,area,z}, bridge:{span,z}, model:bool, feet:{count,smallest}, com:{out}, flatTop, thin:{t,len,z} }
 */
export function analyze(pos, { cells = 220, minCell = 0.4 } = {}) {
  const n = pos.length;
  if (n < 36) return null;
  let x0 = Infinity, y0 = Infinity, z0 = Infinity, x1 = -Infinity, y1 = -Infinity, z1 = -Infinity;
  for (let i = 0; i < n; i += 3) {
    if (pos[i] < x0) x0 = pos[i]; if (pos[i] > x1) x1 = pos[i];
    if (pos[i + 1] < y0) y0 = pos[i + 1]; if (pos[i + 1] > y1) y1 = pos[i + 1];
    if (pos[i + 2] < z0) z0 = pos[i + 2]; if (pos[i + 2] > z1) z1 = pos[i + 2];
  }
  const c = Math.max(minCell, (x1 - x0) / cells, (y1 - y0) / cells);
  const W = Math.max(1, Math.ceil((x1 - x0) / c)), D = Math.max(1, Math.ceil((y1 - y0) / c));
  // Messpunkte liegen leicht neben der Zellmitte, damit sie keine Kanten genau treffen
  const ox = x0 + c * 0.5037, oy = y0 + c * 0.4971;
  const cols = new Array(W * D);
  let vol = 0, mx = 0, my = 0;
  const lean = new Float64Array(72);                         // Fläche der schrägen Unterseiten je Grad zur Senkrechten
  for (let i = 0; i < n; i += 9) {
    const ax = pos[i], ay = pos[i + 1], az = pos[i + 2], bx = pos[i + 3], by = pos[i + 4], bz = pos[i + 5], gx = pos[i + 6], gy = pos[i + 7], gz = pos[i + 8];
    const nz = (bx - ax) * (gy - ay) - (by - ay) * (gx - ax);
    if (nz !== 0) {
      if (nz < 0 && (az + bz + gz) / 3 - z0 > GROUND) {
        const h = Math.hypot((by - ay) * (gz - az) - (bz - az) * (gy - ay), (bz - az) * (gx - ax) - (bx - ax) * (gz - az)), g = Math.round(Math.atan2(-nz, h) * 180 / Math.PI);
        if (g > 45 && g < 72) lean[g] += Math.hypot(nz, h) / 2;
      }
      // Schwerpunkt: Säulen unter dem Dreieck (Vorzeichen über nz)
      const h = (az + bz + gz) / 3 - z0, v = nz * h / 2;
      vol += v;
      const s = (az - z0) + (bz - z0) + (gz - z0);
      if (s > 0) {
        mx += nz / 24 * ((ax + bx + gx) * s + ax * (az - z0) + bx * (bz - z0) + gx * (gz - z0));
        my += nz / 24 * ((ay + by + gy) * s + ay * (az - z0) + by * (bz - z0) + gy * (gz - z0));
      }
    } else continue;
    const c0 = Math.max(0, Math.ceil((Math.min(ax, bx, gx) - ox) / c)), c1 = Math.min(W - 1, Math.floor((Math.max(ax, bx, gx) - ox) / c));
    if (c0 > c1) continue;
    const r0 = Math.max(0, Math.ceil((Math.min(ay, by, gy) - oy) / c)), r1 = Math.min(D - 1, Math.floor((Math.max(ay, by, gy) - oy) / c));
    for (let r = r0; r <= r1; r++) {
      const py = oy + r * c;
      for (let q = c0; q <= c1; q++) {
        const px = ox + q * c;
        const u = ((by - py) * (gx - px) - (bx - px) * (gy - py)) / -nz, w = ((gy - py) * (ax - px) - (gx - px) * (ay - py)) / -nz, t = 1 - u - w;
        if (u < 0 || w < 0 || t < 0) continue;
        (cols[r * W + q] ||= []).push([u * az + w * bz + t * gz, nz < 0 ? 1 : -1]);
      }
    }
  }
  if (!(vol > 0)) return null;
  // Kreuzungen → feste Abschnitte [Anfang, Ende]. Überlappende Körper verschmelzen.
  let bad = 0, used = 0;
  for (let k = 0; k < cols.length; k++) {
    const l = cols[k]; if (!l) continue;
    used++;
    l.sort((a, b) => a[0] - b[0] || b[1] - a[1]);
    const out = []; let sum = 0, from = 0, broken = false;
    for (const [z, s] of l) {
      if (!sum && s > 0) from = z;
      sum += s;
      if (sum < 0) { broken = true; break; }
      if (!sum) { const last = out[out.length - 1]; if (last && from - last[1] < 0.05) last[1] = z; else if (z - from > 0.02) out.push([from, z]); }
    }
    if (broken || sum) { bad++; cols[k] = undefined; } else cols[k] = out.length ? out : undefined;
  }
  if (!used || bad > used * 0.03 + 3) return null;   // offenes Netz: lieber nichts sagen als etwas Falsches

  // --- Untere Enden in der Luft: gehalten, wenn ein Nachbar kurz darunter schon Material hat
  const thr = SLOPE * c, start = [], at = new Map();      // start: {k, z, top, i, held}
  cols.forEach((l, k) => l?.forEach(([a, b], i) => { if (a - z0 > GROUND) { at.set(k * 64 + Math.min(i, 63), start.length); start.push({ k, i, z: a, top: b, held: false, d: 0, group: -1 }); } }));
  const near = k => { const q = k % W, r = (k - q) / W; return [q > 0 ? k - 1 : -1, q < W - 1 ? k + 1 : -1, r > 0 ? k - W : -1, r < D - 1 ? k + W : -1]; };
  const solidAt = (k, z, lower) => k >= 0 && !!cols[k] && cols[k].some(([a, b]) => (a <= z - lower || a - z0 <= GROUND && a <= z) && b >= z - 0.02);
  const flat = (k, z) => { // Unterseite des Nachbarn auf gleicher Höhe
    if (k < 0 || !cols[k]) return null;
    for (let i = 0; i < cols[k].length; i++) { const a = cols[k][i][0]; if (Math.abs(a - z) < thr) { const x = at.get(k * 64 + Math.min(i, 63)); return x === undefined ? null : start[x]; } }
    return null;
  };
  const diag = k => { const q = k % W; return [k - W, k + W].flatMap(m => (m < 0 || m >= W * D ? [] : [q > 0 ? m - 1 : -1, q < W - 1 ? m + 1 : -1])); };
  for (const s of start) s.held = near(s.k).some(k => solidAt(k, s.z, thr)) || diag(s.k).some(k => solidAt(k, s.z, thr * Math.SQRT2));
  // Abstand zur haltenden Stelle (Breitensuche) und zusammenhängende Flächen
  let front = start.filter(s => s.held);
  const seen = new Set(front);
  for (let d = 1; front.length; d++) {
    const next = [];
    for (const s of front) for (const k of near(s.k)) { const t = flat(k, s.z); if (t && !seen.has(t)) { seen.add(t); t.d = d; next.push(t); } }
    front = next;
  }
  let steep = null;                                          // Winkel: der steilste, der auf nennenswerter Fläche vorkommt
  for (let g = 71, sum = 0; g > 45; g--) { sum += lean[g]; if (sum >= 25 && !steep) steep = { angle: Math.min(g, 70), area: 0 }; if (steep) steep.area = sum; }
  const res = { steep, floating: null, overhang: null, bridge: null, model: false, feet: null, com: null, flatTop: 0, thin: null, volume: vol, cell: c };
  const cell2 = c * c, below = s => { if (s.i > 0) res.model = true; };
  const mark = new Set();
  for (const s of start) {                                  // schwebend: Fläche ganz ohne Halt
    if (seen.has(s) || mark.has(s)) continue;
    const g = [s]; mark.add(s); let high = 0;
    for (let i = 0; i < g.length; i++) { high = Math.max(high, g[i].top - g[i].z); for (const k of near(g[i].k)) { const t = flat(k, g[i].z); if (t && !seen.has(t) && !mark.has(t)) { mark.add(t); g.push(t); } } }
    if (g.length < 2 && high < 1.5) continue;               // einzelner Messpunkt: Netzfehler oder winzige Kerbe
    g.forEach(below);
    if (!res.floating) res.floating = { area: 0, z: g[0].z - z0, n: 0 };
    res.floating.area += g.length * cell2; res.floating.n++; res.floating.z = Math.min(res.floating.z, g[0].z - z0);
  }
  // Überstand oder Brücke: Halten in x- oder y-Richtung beide Seiten?
  const run = (s, step) => {
    let k = s.k, z = s.z, m = 0;
    for (;;) {
      const q = k % W;
      if ((step === 1 && q === W - 1) || (step === -1 && q === 0)) return null;
      k += step; if (k < 0 || k >= cols.length) return null;
      const t = flat(k, z);
      if (!t) return solidAt(k, z, thr) ? m : null;
      m++; z = t.z;
      if (t.held) return m;
    }
  };
  let far = 0;
  for (const s of start) {
    if (!seen.has(s) || s.d < 1) continue;
    const a = run(s, 1), b = a === null ? null : run(s, -1), e = run(s, W), f = e === null ? null : run(s, -W);
    const sx = b === null ? Infinity : a + b, sy = f === null ? Infinity : e + f, span = Math.min(sx, sy) * c;
    if (span < Infinity) {
      if (!res.bridge || span > res.bridge.span) res.bridge = { span, z: s.z - z0, model: s.i > 0 };
    } else {
      far++;
      const reach = (s.d + 0.5) * c;
      if (!res.overhang || reach > res.overhang.reach) res.overhang = { reach, z: s.z - z0, area: 0 };
      if (reach > 2) below(s);
    }
  }
  if (res.overhang) res.overhang.area = far * cell2;

  // --- Füße: Inseln auf der Platte, und ob der Schwerpunkt darüber liegt
  const foot = new Uint8Array(W * D); let total = 0;
  for (let k = 0; k < cols.length; k++) if (cols[k] && cols[k][0][0] - z0 < 0.15) { foot[k] = 1; total++; }
  const sizes = [], cx = mx / vol, cy = my / vol;
  for (let k = 0; k < foot.length; k++) if (foot[k] === 1) {
    const g = [k]; foot[k] = 2;
    for (let i = 0; i < g.length; i++) for (const m of near(g[i])) if (m >= 0 && foot[m] === 1) { foot[m] = 2; g.push(m); }
    sizes.push(g.length * cell2);
  }
  const real = sizes.filter(a => a > 2 * cell2);
  if (real.length) res.feet = { count: real.length, smallest: Math.min(...real), area: total * cell2 };
  if (total) {
    let out = 0;                                            // wie weit der Schwerpunkt neben der Standfläche liegt (mm)
    for (let a = 0; a < 32; a++) {
      const ux = Math.cos(a * Math.PI / 16), uy = Math.sin(a * Math.PI / 16); let edge = -Infinity;
      for (let k = 0; k < foot.length; k++) if (foot[k]) { const q = k % W, v = (ox + q * c) * ux + (oy + (k - q) / W * c) * uy; if (v > edge) edge = v; }
      out = Math.max(out, cx * ux + cy * uy - edge - c / 2);
    }
    res.com = { out, x: cx, y: cy };
  }
  // --- Größte waagrechte Deckfläche (für Glätten und Deckschichten)
  const tops = new Map();
  for (let k = 0; k < cols.length; k++) if (cols[k]) {
    const z = cols[k][cols[k].length - 1][1], q = k % W;
    if (q < W - 1 && cols[k + 1] && Math.abs(cols[k + 1][cols[k + 1].length - 1][1] - z) < 0.02 && z - z0 > 0.8) { const key = Math.round(z * 10); tops.set(key, (tops.get(key) || 0) + cell2); }
  }
  res.flatTop = Math.max(0, ...tops.values());
  res.thin = thinWall(pos, [x0, y0, z0, x1, y1, z1]);
  return res;
}

/** Dünnste Wand, die sich über mindestens 4 mm fortsetzt. Schräg stehende Wände werden auf ihre echte Dicke umgerechnet. */
function thinWall(pos, [x0, y0, z0, x1, y1, z1], limit = 1.2, levels = 14) {
  const step = Math.max(0.5, (x1 - x0) / 300, (y1 - y0) / 300), need = Math.max(4, Math.ceil(4 / step));
  let best = null;
  const zs = Array.from({ length: levels }, (_, i) => z0 + (z1 - z0) * (i + 0.537) / levels), dz = (z1 - z0) / levels;
  const seg = zs.map(() => []);
  for (let i = 0; i < pos.length; i += 9) {
    const lo = Math.min(pos[i + 2], pos[i + 5], pos[i + 8]), hi = Math.max(pos[i + 2], pos[i + 5], pos[i + 8]);
    for (let l = Math.max(0, Math.ceil((lo - z0) / dz - 0.537)); l < levels && zs[l] < hi; l++) {
      if (zs[l] <= lo) continue;
      const p = [];
      for (let e = 0; e < 3; e++) {
        const a = i + e * 3, b = i + ((e + 1) % 3) * 3, za = pos[a + 2] - zs[l], zb = pos[b + 2] - zs[l];
        if ((za > 0) !== (zb > 0)) { const t = za / (za - zb); p.push(pos[a] + t * (pos[b] - pos[a]), pos[a + 1] + t * (pos[b + 1] - pos[a + 1])); }
      }
      if (p.length === 4) seg[l].push(p);
    }
  }
  for (let l = 0; l < levels; l++) for (const ax of [0, 1]) {
    const o = (ax ? y0 : x0) + step * 0.4937, rows = [];
    for (const p of seg[l]) {
      const a = p[ax], b = p[ax + 2], lo = Math.min(a, b), hi = Math.max(a, b);
      for (let r = Math.max(0, Math.ceil((lo - o) / step)); o + r * step < hi; r++) { const t = (o + r * step - a) / (b - a); (rows[r] ||= []).push(p[1 - ax] + t * (p[3 - ax] - p[1 - ax])); }
    }
    let open = [];                                          // laufende dünne Stellen: {mid, len, sum}
    for (let r = 0; r <= rows.length; r++) {
      const x = (rows[r] || []).sort((a, b) => a - b), now = [];
      if (x.length % 2 === 0) for (let i = 0; i < x.length; i += 2) {
        const t = x[i + 1] - x[i], mid = (x[i] + x[i + 1]) / 2;
        if (t > limit || t < 0.02) continue;
        const prev = open.find(p => Math.abs(p.mid - mid) < step * 1.8);
        const slant = prev ? (mid - prev.mid) / step : 0, real = t / Math.sqrt(1 + slant * slant);
        now.push(prev ? { mid, len: prev.len + 1, max: Math.max(prev.max, real), min: Math.min(prev.min, real) } : { mid, len: 1, max: 0, min: Infinity });
      }
      for (const p of now) if (p.len >= need) { const t = (p.max + p.min) / 2; if (p.max < p.min * 1.8 && (!best || t < best.t - 0.02)) best = { t, len: p.len * step, z: zs[l] - z0 }; }
      open = now;
    }
  }
  return best;
}
