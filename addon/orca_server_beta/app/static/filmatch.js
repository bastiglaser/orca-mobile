// Eingelegtes Filament (Typ, Hersteller, Farbe vom Drucker) auf ein Orca-Filamentprofil abbilden.
// Typ muss passen (PLA ≠ PLA-CF), Hersteller und Untertyp (Silk, Matte …) geben Pluspunkte,
// sonst das Generic-Profil des Typs. Kein Treffer → null (Slot behält sein Profil).
const norm = s => String(s || '').toLowerCase().replace(/[_]+/g, ' ').trim();
const words = s => norm(s).replace(/@.*$/, '').split(/[\s()]+/).filter(Boolean);
const PLAIN_SUB = ['', 'basic', 'standard', 'normal', 'generic', 'pla', 'petg', 'abs', 'asa', 'tpu'];

export function matchPreset(slot, names) {
  // Faser-Untertypen gehören zum Typ: PLA + CF → PLA-CF (falls es so ein Profil gibt)
  const sb = norm(slot.sub);
  if (['cf', 'gf'].includes(sb) && !norm(slot.type).includes('-')) {
    const hit = matchOne({ ...slot, type: `${slot.type}-${sb}`, sub: '' }, names);
    if (hit) return hit;
  }
  return matchOne(slot, names);
}

function matchOne(slot, names) {
  const typ = norm(slot.type).replace(/\s+/g, '-');
  if (!typ) return null;
  const sub = norm(slot.sub), vendor = norm(slot.vendor), fname = words(slot.name);
  let best = null, bestScore = -1;
  for (const n of names) {
    const w = words(n);
    const joined = w.join(' ');
    // Typ als ganzes Wort („pla“ passt nicht auf „pla-cf“); „PLA CF“ ⇔ „PLA-CF“ gleich behandeln
    const wd = joined.replace(/\s+(cf|gf|hf|silk|matte)\b/g, '-$1').split(' ');
    const typeHit = w.includes(typ) || wd.includes(typ);
    if (!typeHit) continue;
    let score = 10;
    if (vendor && vendor !== 'generic' && joined.includes(vendor)) score += 6;
    if (sub && !PLAIN_SUB.includes(sub) && w.includes(sub)) score += 4;
    if (sub && !PLAIN_SUB.includes(sub) && !w.includes(sub)) score -= 1;
    if (w.includes('generic')) score += (vendor && vendor !== 'generic' && !joined.includes(vendor)) ? 2 : 3;
    score += fname.filter(x => x.length > 2 && w.includes(x)).length * 0.5;
    // Varianten, die nicht verlangt sind (Silk, Matte, HF, CF …), leicht abwerten
    const extras = w.filter(x => !['generic', typ, sub, ...fname, ...vendor.split(' ')].includes(x));
    score -= extras.length * 0.3;
    if (score > bestScore) { bestScore = score; best = n; }
  }
  return best;
}
