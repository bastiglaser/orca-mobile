// Vermessung der Teile vor dem Slicen (static/analyze.js), ohne Browser und ohne Orca:  node tests/analyze_test.mjs
import { readFileSync } from 'node:fs';
const src = readFileSync(new URL('../addon/orca_server_beta/app/static/analyze.js', import.meta.url), 'utf8');
const { analyze } = await import('data:text/javascript;base64,' + Buffer.from(src).toString('base64'));

// ---- kleine Körper: Quader und Drehkörper/Prismen, jeweils geschlossen
export const box = (x, y, z, a, b, c) => { const p = [[x, y, z], [x + a, y, z], [x + a, y + b, z], [x, y + b, z], [x, y, z + c], [x + a, y, z + c], [x + a, y + b, z + c], [x, y + b, z + c]];
  return [[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]].flatMap(t => t.flatMap(i => p[i])); };
const lathe = (prof, n = 96, cx = 0, cy = 0) => { const o = [], P = (i, k) => { const a = 2 * Math.PI * (k % n) / n; return [cx + prof[i][0] * Math.cos(a), cy + prof[i][0] * Math.sin(a), prof[i][1]]; };
  for (let i = 0; i + 1 < prof.length; i++) for (let k = 0; k < n; k++) { const a = P(i, k), b = P(i, k + 1), c = P(i + 1, k + 1), d = P(i + 1, k); if (prof[i][0] > 0) o.push(...a, ...b, ...c); if (prof[i + 1][0] > 0) o.push(...a, ...c, ...d); }
  return o; };
const prism = (pts, y, d) => { const o = [], n = pts.length; // Umriss in x/z (gegen den Uhrzeigersinn, konvex zerlegbar als Fächer), Tiefe in y
  for (let i = 1; i + 1 < n; i++) { const [a, b, c] = [pts[0], pts[i], pts[i + 1]]; o.push(a[0], y, a[1], b[0], y, b[1], c[0], y, c[1], a[0], y + d, a[1], c[0], y + d, c[1], b[0], y + d, b[1]); }
  for (let i = 0; i < n; i++) { const a = pts[i], b = pts[(i + 1) % n]; o.push(a[0], y, a[1], a[0], y + d, a[1], b[0], y, b[1], b[0], y, b[1], a[0], y + d, a[1], b[0], y + d, b[1]); } return o; };
const ball = (r, lift = 0) => lathe(Array.from({ length: 49 }, (_, i) => { const a = -Math.PI / 2 + Math.PI * i / 48; return [i % 48 ? r * Math.cos(a) : 0, r + lift + r * Math.sin(a)]; }));
export const SHAPES = {
  wuerfel: box(0, 0, 0, 20, 20, 20),
  tisch: [...box(0, 0, 0, 5, 40, 20), ...box(55, 0, 0, 5, 40, 20), ...box(0, 0, 20, 60, 40, 3)],
  kurze_bruecke: [...box(0, 0, 0, 5, 20, 20), ...box(13, 0, 0, 5, 20, 20), ...box(0, 0, 20, 18, 20, 3)],
  galgen: [...box(0, 0, 0, 10, 20, 30), ...box(0, 0, 30, 40, 20, 4)],
  insel: [...box(0, 0, 0, 8, 20, 30), ...box(8, 0, 25, 20, 20, 5), ...box(20, 5, 15, 6, 10, 10)],
  kegel45: lathe([[0, 0], [5, 0], [25, 20], [0, 20]]),
  ...Object.fromEntries([30, 38, 50, 57, 60, 65, 78].map(a => { const r = 8 + 8 * Math.tan(a * Math.PI / 180); return ['kegel' + a, lathe([[0, 0], [8, 0], [r, 8], [r, 14], [0, 14]])]; })),
  schraege56: prism([[0, 0], [20, 0], [20 + 10 * Math.tan(56 * Math.PI / 180), 10], [20 + 10 * Math.tan(56 * Math.PI / 180), 16], [0, 16]], 0, 30),
  pilz: lathe([[0, 0], [5, 0], [5, 20], [20, 22], [0, 25]]),
  kugel: ball(15),
  duenn: [...box(0, 0, 0, 40, 40, 2), ...box(10, 10, 2, 0.3, 20, 20)],
  duenn_schraeg: [...box(0, 0, 0, 60, 60, 2), ...prismZ([[10, 10], [10.212, 9.788], [40.212, 39.788], [40, 40]], 2, 20)],
  wand08: [...box(0, 0, 0, 40, 40, 2), ...box(10, 10, 2, 0.8, 20, 20)],
  schief: prism([[0, 0], [10, 0], [60, 60], [50, 60]], 0, 15),
  tischbeine: [...[0, 36].flatMap(x => [0, 36].flatMap(y => box(x, y, 0, 4, 4, 30))), ...box(0, 0, 30, 40, 40, 4)],
  offen: box(0, 0, 0, 20, 20, 20).slice(36),
};
function prismZ(p, z, h) { const o = [], n = p.length; for (let i = 1; i + 1 < n; i++) o.push(...p[0], z, ...p[i + 1], z, ...p[i], z, ...p[0], z + h, ...p[i], z + h, ...p[i + 1], z + h);
  for (let i = 0; i < n; i++) { const a = p[i], b = p[(i + 1) % n]; o.push(...a, z, ...b, z, ...b, z + h, ...a, z, ...b, z + h, ...a, z + h); } return o; }

if (process.argv[2] === '--stl') { // Formen als STL ablegen (für den Vergleich mit der echten Orca)
  const { writeFileSync } = await import('node:fs');
  for (const [k, v] of Object.entries(SHAPES)) { const b = Buffer.alloc(84 + v.length / 9 * 50); b.writeUInt32LE(v.length / 9, 80); for (let i = 0; i < v.length; i += 9) for (let j = 0; j < 9; j++) b.writeFloatLE(v[i + j], 84 + i / 9 * 50 + 12 + j * 4); writeFileSync(`${process.argv[3]}/${k}.stl`, b); }
  process.exit();
}
const A = Object.fromEntries(Object.entries(SHAPES).map(([k, v]) => [k, analyze(Float64Array.from(v))]));
if (process.argv[2] === '-v') console.dir(A, { depth: 4 });
let bad = 0;
const ck = (c, m, x) => { console.log((c ? 'OK     ' : 'FEHLER ') + m, c ? '' : JSON.stringify(x)); if (!c) bad++; };
const calm = a => a && !a.floating && !(a.overhang?.reach > 2.5) && !(a.bridge?.span > 12) && !(a.thin?.t < 0.45) && !(a.com?.out > 0);
ck(calm(A.wuerfel) && Math.abs(A.wuerfel.volume - 8000) < 1, 'Würfel: nichts zu melden, Volumen stimmt', A.wuerfel);
ck(!A.tisch.floating && Math.abs(A.tisch.bridge?.span - 50) < 3 && !(A.tisch.overhang?.reach > 2), 'Tisch: Brücke von 50 mm', A.tisch);
ck(calm(A.kurze_bruecke) && A.kurze_bruecke.bridge.span > 5, 'Kurze Brücke (8 mm) ist harmlos', A.kurze_bruecke);
ck(Math.abs(A.galgen.overhang?.reach - 30) < 2 && !A.galgen.floating, 'Galgen: 30 mm Überstand', A.galgen);
ck(A.galgen.com.out < 3 && A.galgen.com.out > 0 || A.galgen.com.out <= 0, 'Galgen: Schwerpunkt berechnet', A.galgen.com);
ck(A.insel.floating && Math.abs(A.insel.floating.z - 15) < 0.1 && Math.abs(A.insel.floating.area - 60) < 12, 'Insel beginnt in 15 mm Höhe in der Luft', A.insel);
ck(calm(A.kegel45), 'Kegel mit 45° druckt ohne Stützen', A.kegel45);
for (const a of [38, 50, 57]) ck(calm(A['kegel' + a]) && Math.abs(A['kegel' + a].steep?.angle - a) <= 1 && A['kegel' + a].steep.area > 100, `Kegel mit ${a}°: hält ohne Stützen, Winkel gemessen`, A['kegel' + a]);
ck(calm(A.schraege56) && Math.abs(A.schraege56.steep?.angle - 56) <= 1, 'Ebene Schräge mit 56° ebenso', A.schraege56);
for (const a of [60, 65, 78]) ck(A['kegel' + a].overhang?.reach > 10, `Kegel mit ${a}° braucht Stützen`, A['kegel' + a]);
ck(!A.wuerfel.steep && !A.galgen.steep && !A.kegel30.steep, 'Gerade Wände, waagrechte Unterseiten und 30° zählen nicht als schräger Überhang', A.kegel30.steep);
ck(A.pilz.overhang?.reach > 10, 'Flacher Pilzhut steht über', A.pilz);
ck(!A.kugel.floating && A.kugel.steep.angle >= 57 && A.kugel.steep.area > 100, 'Kugel: schräge Unterseite gemessen, nichts schwebt', A.kugel);
ck(Math.abs(A.duenn.thin?.t - 0.3) < 0.02, '0,3-mm-Wand gemessen', A.duenn.thin);
ck(Math.abs(A.duenn_schraeg.thin?.t - 0.3) < 0.03, '… auch schräg stehend', A.duenn_schraeg.thin);
ck(Math.abs(A.wand08.thin?.t - 0.8) < 0.02, '0,8-mm-Wand wird nicht zu dünn geschätzt', A.wand08.thin);
ck(A.schief.com.out > 10, 'Schiefer Turm: Schwerpunkt neben der Auflage', A.schief.com);
ck(A.tischbeine.feet.count === 4 && Math.abs(A.tischbeine.feet.smallest - 16) < 5, 'Vier kleine Füße', A.tischbeine.feet);
ck(A.offen === null, 'Offenes Netz: keine Aussage', A.offen);
const big = Float64Array.from({ length: 300000 * 9 }, (_, i) => SHAPES.kugel[i % SHAPES.kugel.length]);
const t0 = performance.now(); analyze(big); const ms = performance.now() - t0;
ck(ms < 4000, `300 000 Dreiecke in ${Math.round(ms)} ms`);
process.exit(bad ? 1 : 0);
