// Eingelegtes Filament (Typ, Hersteller, Farbe vom Drucker) auf ein Orca-Filamentprofil abbilden.
// Reihenfolge: Profil des Herstellers → Generic des Typs → Generic des Grundtyps (PLA+ → PLA)
// → zur Not das Profil eines anderen Herstellers mit genau diesem Typ. Typ muss passen (PLA ≠ PLA-CF).
// Kein Treffer → null (Slot behält sein Profil).
const norm = s => String(s || '').toLowerCase().replace(/[_]+/g, ' ').trim();
const words = s => norm(s).replace(/@.*$/, '').split(/[\s()]+/).filter(Boolean);
// „NONE“ liefert der Snapmaker U1 ohne RFID-Etikett
const PLAIN_SUB = ['', 'none', 'basic', 'standard', 'normal', 'generic', 'pla', 'petg', 'abs', 'asa', 'tpu'];

export function matchPreset(slot, names) {
  // Faser-Untertypen gehören zum Typ: PLA + CF → PLA-CF (falls es so ein Profil gibt)
  const sb = norm(slot.sub);
  if (['cf', 'gf'].includes(sb) && !norm(slot.type).includes('-')) {
    const hit = matchOne({ ...slot, type: `${slot.type}-${sb}`, sub: '' }, names);
    if (hit) return hit;
  }
  return matchOne(slot, names);
}

// Grundtyp: „PLA+“, „PLA Plus“, „PLA Pro“ → „pla“
const baseType = t => t.replace(/(\+|-?plus|-?pro)$/, '').replace(/-+$/, '');

function matchOne(slot, names) {
  const typ = norm(slot.type).replace(/\s+/g, '-');
  if (!typ) return null;
  const vendor = norm(slot.vendor);
  const ownVendor = vendor && vendor !== 'generic' && vendor !== 'none';
  const exact = candidates(typ, names);
  const isVendor = c => ownVendor && c.joined.includes(vendor);
  const isGeneric = c => c.w.includes('generic');
  const base = baseType(typ);
  const tiers = [
    exact.filter(isVendor),
    exact.filter(isGeneric),
    base !== typ ? candidates(base, names).filter(isGeneric) : [],
    exact,
  ];
  for (const t of tiers) {
    if (t.length) return best(t, slot, typ);
  }
  return null;
}

function candidates(typ, names) {
  const out = [];
  for (const n of names) {
    const w = words(n);
    const joined = w.join(' ');
    // Typ als ganzes Wort („pla“ passt nicht auf „pla-cf“); „PLA CF“ ⇔ „PLA-CF“ gleich behandeln
    const wd = joined.replace(/\s+(cf|gf|hf|silk|matte)\b/g, '-$1').split(' ');
    if (w.includes(typ) || wd.includes(typ)) out.push({ n, w, joined });
  }
  return out;
}

function best(cands, slot, typ) {
  const sub = norm(slot.sub), vendor = norm(slot.vendor), fname = words(slot.name);
  const realSub = sub && !PLAIN_SUB.includes(sub);
  let top = null, topScore = -Infinity;
  for (const { n, w } of cands) {
    let score = 0;
    if (realSub) score += w.includes(sub) ? 4 : -1;
    score += fname.filter(x => x.length > 2 && w.includes(x)).length * 0.5;
    // Varianten, die nicht verlangt sind (Silk, Matte, High Speed …), abwerten
    const extras = w.filter(x => !['generic', typ, baseType(typ), sub, ...fname, ...vendor.split(' ')].includes(x));
    score -= extras.length * 0.3;
    if (/@system\b/i.test(n)) score -= 0.1; // druckerspezifisches Profil bevorzugen
    if (score > topScore) { topScore = score; top = n; }
  }
  return top;
}
