// Vorab-Check: vergleicht vor dem Slicen Material, Einstellungen und Teile und bietet „Beheben“ an.
// Hinweise mit Lösung: Von selbst ändert der Check nur etwas, wenn „Vorschläge vor dem Slicen automatisch übernehmen“ an ist.
import { spoolHints } from './spools.js';
import { $, api, S, on, saveState, emit, toast, dialog } from './core.js';
import { baseValues, plainName, choice, unit } from './slicecard.js';
import { material, recommend, PURPOSES, bridgeMax, outdoor, overhangFan } from './materials.js';
import { lastHint, plainFil, PROBLEMS } from './rate.js';

const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const first = v => (Array.isArray(v) ? v[0] : v);
const num = v => parseFloat(first(v));
// Materialien, die sich beim Abkühlen verziehen (auch solche, die nicht in materials.js stehen)
const WARP = /^(ABS|ASA|PA|PC(?!TG)|PP|PE(?!T)|HIPS|PET-|PPS|PPA)/i;
const PLATE_KEY = { 'Cool Plate': 'cool_plate_temp', 'Engineering Plate': 'eng_plate_temp', 'High Temp Plate': 'hot_plate_temp',
  'Textured PEI Plate': 'textured_plate_temp', 'Textured Cool Plate': 'textured_cool_plate_temp', 'Supertack Plate': 'supertack_plate_temp' };
const ICON = { bad: '🔴', warn: '🟡', info: '🔵' };

let hooks = null, seq = 0, timer = null, last = [];
const noLay = new Set();              // Teile ohne flache Seite (nach „Beste Lage“)
let seen = [];                        // Hinweise, die in der offenen Karte schon zu sehen sind
let rated = [];                       // Bewertungen früherer Drucke vom Server, je Material die letzte
let info = null;                      // Material und Teile der letzten Prüfung (für Empfehlung und Materialtipps)
let purpose = null, advice = [];        // purpose: null = passend zur Schnellwahl
const need = { warm: false, fit: false };   // freiwillige Angaben zum Einsatz: „draußen oder warm“, „muss genau passen“
const mm2 = v => v.toFixed(2).replace('.', ',');
const mm = v => (v < 10 ? v.toFixed(1) : String(Math.round(v))).replace('.', ',');
const SHOW = 2;                       // so viele Hinweise stehen offen da, weitere sind zugeklappt
const RANK = { bad: 0, warn: 1, info: 2 };
const wanted = () => purpose || (S.state.quick?.mode === 'strong' ? 'last' : 'alltag');
const isMore = (a, b) => parseFloat(first(a)) >= parseFloat(b);
/** Baumstützen für die Teile, die sie brauchen. Nur ab Platte, wenn nirgends auf dem Teil gestützt werden muss (keine Spuren dort). */
async function supports(l, all, angle) {
  const set = angle !== 30 && !('support_threshold_angle' in S.edits.process);   // Orca zählt ab der Waagrechten: 30 = Stützen ab 60° zur Senkrechten
  const plate = l.every(p => p.a && !p.a.model), keys = { enable_support: '1', support_type: 'tree(auto)', support_on_build_plate_only: plate ? '1' : '0', ...(set ? { support_threshold_angle: '30' } : {}) };
  if (l.length < all.length) { for (const p of l) for (const [k, v] of Object.entries(keys)) hooks.setPart(p.uid, k, v); return; }
  for (const p of l) for (const k of Object.keys(keys)) if (p.settings[k] !== undefined) hooks.setPart(p.uid, k, '');
  if (set) S.edits.process.support_threshold_angle = '30';
  await hooks.setQuick({ supports: plate ? 'tree_plate' : 'tree' });
  if (set) emit('edits-changed');
}
const openBox = {};                   // aufgeklappte Bereiche über das Neuzeichnen hinweg merken

export const filamentType = async nm => String(first((await baseValues('filament', nm)).filament_type) || '').toUpperCase();

/** Alle Hinweise zur aktiven Platte: [{id, level, title, why, fixText, fix}] */
export async function runChecks() {
  info = null;
  const out = [], parts = hooks.parts();
  if (!parts.length) return out;
  const proc = { ...await baseValues('process', hooks.base()), ...hooks.overrides() };
  const mach = { ...await baseValues('machine', S.state.machine), ...S.edits.machine };
  const slots = hooks.slots();
  const fils = await Promise.all(slots.map(async (s, i) => ({ ...await baseValues('filament', s.name), ...(s.name === slots[0].name ? S.edits.filament : s.set || {}) })));
  const fil = p => fils[Math.min(p.extruder, fils.length) - 1] || fils[0] || {};
  const typ = f => String(first(f.filament_type) || '').toUpperCase();
  const val = (p, k) => p.settings[k] ?? proc[k];
  const on = v => ['1', 'true'].includes(String(first(v)));
  const names = l => l.length > 2 ? `${l.length} Teile` : l.map(p => `„${p.name}“`).join(' und ');

  // --- Lage
  const big = parts.filter(p => !p.inside && (p.big || p.tight));
  for (const p of big.slice(0, 1)) out.push(p.big
    ? { id: 'big', level: 'bad', title: `„${p.name}“ ist zu groß für den Drucker`, why: `Das Teil misst ${p.size.join(' × ')} mm, die Platte ${hooks.bed().join(' × ')} mm. Vielleicht hilft eine andere Lage, sonst verkleinern oder schneiden.`,
      fixText: 'Passend verkleinern', short: 'Verkleinern', fix: () => `„${p.name}“ hat jetzt ${hooks.shrink(p.uid)} % der Größe` }
    : { id: 'big', level: 'bad', title: `„${p.name}“ passt nur genau in die Mitte`, why: 'Das Teil ist fast so groß wie die Platte. Die Größe bleibt, es wird nur verschoben.', fixText: 'In die Mitte legen', short: 'Mittig legen', done: 'Teil liegt in der Mitte', fix: () => { hooks.center(p.uid); } });
  const off = parts.filter(p => !p.inside && !big.includes(p)), zone = parts.filter(p => p.inside && p.inZone);
  if (off.length) out.push({ id: 'outside', level: 'bad', title: `${names(off)} ${off.length > 1 ? 'liegen' : 'liegt'} nicht ganz auf der Platte`,
    why: 'Solche Teile werden nicht mitgedruckt.', fixText: 'Anordnen', short: 'Anordnen', done: 'Teile neu angeordnet', fix: hooks.arrange });
  if (zone.length) out.push({ id: 'zone', level: 'bad', title: `${names(zone)} ${zone.length > 1 ? 'liegen' : 'liegt'} in der Sperrzone`, why: 'Dort liegt noch ein fertiges Teil.' });
  // Das Teil berührt die gesperrte Fläche der Platte (gerechnet mit seiner echten Grundfläche): verschieben oder um 90° drehen
  const blocked = parts.filter(p => p.inside && p.excl > 0.3);
  if (blocked.length) out.push({ id: 'excl', level: 'bad', title: `${names(blocked)} ${blocked.length > 1 ? 'berühren' : 'berührt'} die gesperrte Fläche der Platte`,
    why: 'Die Fläche ist in der Ansicht rot. Dort darf nichts liegen, der Drucker fährt dort nicht hin.',
    ...(blocked.every(p => hooks.canPlace(p.uid, 0)) ? { fixText: 'Verschieben oder drehen', short: 'Verschieben', done: 'Teil von der gesperrten Fläche weggelegt',
      fix: () => { blocked.forEach(p => hooks.place(p.uid, 0)); } } : { why: 'Die Fläche ist in der Ansicht rot. So groß passt das Teil in keiner Lage daneben: bitte verkleinern, schneiden oder anders hinlegen.' }) });
  const hit = hooks.collisions();
  if (hit.length) out.push({ id: 'collide', level: 'bad', title: hit.length > 1 ? 'Mehrere Teile stehen ineinander' : `„${hit[0][0]}“ und „${hit[0][1]}“ stehen ineinander`,
    why: 'So lässt sich die Platte nicht sauber drucken.', fixText: 'Anordnen', short: 'Anordnen', done: 'Teile neu angeordnet', fix: hooks.arrange });
  const use = parts.filter(p => p.inside);
  for (const p of use) { p.a = hooks.measure(p.uid); if (use.length > 3) await new Promise(r => setTimeout(r, 0)); }   // je Lage nur einmal gerechnet

  // --- Löcher im Netz: Orca schließt sie nach eigenem Ermessen. Auflage und Überhänge lassen sich dann nicht sicher messen.
  const holes = [], vase = on(proc.spiral_mode) && use.length === 1;   // Vasenmodus: Die Öffnung oben ist gewollt
  for (const p of use.filter(x => !x.a)) { const m = await hooks.meshCheck(p.uid); if (m?.open_edges > 0) holes.push(p); }
  if (holes.length && !vase) out.push({ id: 'mesh', ask: true, level: 'warn', title: `${names(holes)} ${holes.length > 1 ? 'haben' : 'hat'} Löcher im Modell`,
    why: 'Orca füllt sie selbst. Schau nach dem Slicen in der Vorschau, ob das Teil so aussieht, wie es soll.',
    ...(holes.every(p => hooks.repaired(p.uid)) ? {} : { fixText: 'Netz reparieren', short: 'Reparieren', fix: async () => { let t = ''; for (const p of holes) t = await hooks.repairPart(p.uid); return t; } }) });

  // --- Vasenmodus gilt für die ganze Platte und bleibt an: beim nächsten Teil leicht vergessen
  if (use.length && on(proc.spiral_mode)) out.push({ id: 'vase', level: 'info', optional: true, title: 'Vasenmodus ist an', why: 'Alles auf der Platte bekommt nur eine Wand und bleibt oben offen.',
    fixText: 'Ausschalten', short: 'Ausschalten', done: 'Vasenmodus ist aus', fix: () => { if ('spiral_mode' in S.edits.process) delete S.edits.process.spiral_mode; else S.edits.process.spiral_mode = '0'; emit('edits-changed'); } });

  // --- Teil steht auf Kante oder Spitze: hinlegen hilft, ein Rand nicht. Geht das nicht (Kugel), helfen Stützen.
  const held = p => on(val(p, 'enable_support')) || num(val(p, 'raft_layers')) > 0;
  const edge = use.filter(p => p.contact < 5 && !held(p) && !holes.includes(p)), round = edge.filter(p => noLay.has(p.uid) || !hooks.canLay(p.uid));
  const tip = edge.filter(p => !round.includes(p));
  if (tip.length) out.push({ id: 'stand', level: 'bad', title: `${names(tip)} ${tip.length > 1 ? 'stehen' : 'steht'} nur auf einer Kante oder Spitze`, why: 'So kippt das Teil beim Druck um.',
    fixText: 'Beste Lage wählen', short: 'Hinlegen', done: 'Teil hingelegt', fix: () => hooks.orient(tip.map(p => p.uid)).forEach(u => noLay.add(u)) });
  if (round.length) out.push({ id: 'stand', level: 'bad', title: `${names(round)} ${round.length > 1 ? 'haben' : 'hat'} keine flache Seite zum Stehen`, why: 'Ohne Stützen löst sich das Teil beim Druck.',
    fixText: 'Baumstützen einschalten', short: 'Stützen an', done: 'Baumstützen sind an', fix: () => supports(round, use, num(proc.support_threshold_angle ?? 30)) });

  // --- Hoch und schmal: liegend steht es sicherer. Wer es stehen lassen will, blendet den Hinweis aus und bekommt dafür den Rand angeboten.
  const slim = (p, x = 5) => p.height > x * Math.sqrt(Math.max(p.contact, 0.01));   // mit Rand erst ab dem 8-Fachen
  const keepUp = (S.state.check_off || []).includes('tall'), tall = use.filter(p => !edge.includes(p) && slim(p, val(p, 'brim_type') === 'no_brim' ? 5 : 8) && !held(p) && (p.lying = hooks.lying(p.uid)));
  if (tall.length) out.push({ id: 'tall', level: 'warn', title: `${names(tall)} ${tall.length > 1 ? 'sind' : 'ist'} hoch und schmal`,
    why: `${tall.length > 1 ? 'Sie können' : 'Es kann'} beim Druck wackeln oder umkippen. Liegend ${tall.length > 1 ? 'stehen sie sicher' : `ist es nur ${tall[0].lying} statt ${Math.round(tall[0].height)} mm hoch`}.`,
    fixText: 'Hinlegen', short: 'Hinlegen', done: tall.length > 1 ? 'Teile hingelegt' : 'Teil hingelegt, deine Drehung bleibt erhalten', fix: () => { hooks.orient(tall.map(p => p.uid)); } });

  // --- Schwerpunkt neben der Standfläche: fällt schon beim Drucken um
  const lean = use.filter(p => !edge.includes(p) && !tall.includes(p) && !held(p) && !p.a?.floating && p.a?.com?.out > 1);
  if (lean.length) out.push({ id: 'lean', level: 'bad', title: `${names(lean)} ${lean.length > 1 ? 'kippen' : 'kippt'} beim Druck um`, why: `Der Schwerpunkt liegt ${mm(lean[0].a.com.out)} mm neben der Standfläche.`,
    ...(noLay.has(lean[0].uid) ? { fixText: 'Baumstützen einschalten', short: 'Stützen an', done: 'Baumstützen sind an', fix: () => supports(lean, use, num(proc.support_threshold_angle ?? 30)) }
      : { fixText: 'Beste Lage wählen', short: 'Hinlegen', done: 'Teil hingelegt', fix: () => { hooks.orient(lean.map(p => p.uid)); lean.forEach(p => noLay.add(p.uid)); } }) });

  // --- Haftung: kein Rand bei heiklem Material oder kleiner Auflage
  const risky = use.filter(p => {
    if (edge.includes(p) || lean.includes(p) || !keepUp && tall.includes(p)) return false;
    if (val(p, 'brim_type') !== 'no_brim' || num(val(p, 'raft_layers')) > 0) return false;
    const t = typ(fil(p));
    p.why = WARP.test(t) ? `${t} zieht sich beim Abkühlen zusammen und hebt an den Ecken ab.`
      : t.startsWith('PETG') && p.contact < 4000 ? `PETG haftet ohne Rand bei kleinen und mittleren Teilen unsicher (Auflage ${Math.round(p.contact)} mm²).`
      : p.contact < 150 || slim(p) ? `${slim(p) ? 'Hohes Teil auf kleiner' : 'Sehr kleine'} Auflage (${Math.round(p.contact)} mm²): Es kann sich beim Druck lösen.`
      : p.a?.feet?.count > 1 && p.a.feet.smallest < 25 ? `Das Teil steht auf ${p.a.feet.count} kleinen Füßen (der kleinste hat ${Math.round(p.a.feet.smallest)} mm²): Einzelne Füße lösen sich leicht.` : '';
    return p.why;
  });
  if (risky.length) out.push({ id: 'brim', level: 'warn', title: `Kein Rand (Brim) bei ${names(risky)}`, why: risky[0].why, short: 'Rand an',
    fixText: risky.length < use.length ? 'Rand 5 mm nur dort einschalten' : 'Rand 5 mm einschalten', done: 'Rand 5 mm ist an',
    fix: async () => {
      if (risky.length < use.length) { risky.forEach(p => { hooks.setPart(p.uid, 'brim_type', 'outer_only'); hooks.setPart(p.uid, 'brim_width', '5'); }); return; }
      risky.filter(p => p.settings.brim_type).forEach(p => hooks.setPart(p.uid, 'brim_type', '')); await hooks.setQuick({ brim: 'outer' }); } });

  // --- Rand ragt über die Platte
  const wide = p => (/^(outer_only|outer_and_inner)$/.test(val(p, 'brim_type')) ? num(val(p, 'brim_width')) || 0 : 0);
  const over = use.filter(p => wide(p) > p.edge + 0.01 || (wide(p) > 0 && p.excl > -wide(p) && p.excl <= 0.3));
  if (over.length) {
    // Hilft Verschieben/Anordnen? Sonst bleibt nur, den Rand wegzulassen (großes Teil, schmale Platte)
    const roomy = over.filter(p => hooks.canPlace(p.uid, wide(p))), tight = over.filter(p => !roomy.includes(p));
    const noBrim = { fixText: 'Rand ausschalten', short: 'Rand aus', done: 'Rand ist aus', fix: () => over.forEach(p => hooks.setPart(p.uid, 'brim_type', 'no_brim')) };
    const title = `Der Rand von ${names(over)} ragt über die ${over.some(p => p.excl > -wide(p)) ? 'gesperrte Fläche oder die Platte' : 'Platte'}`;
    out.push({ id: 'edge', level: 'warn', title,
      why: tight.length ? 'Das Teil ist so groß, dass der Rand nirgends Platz hat. Ohne Rand passt es.' : 'Das Teil liegt zu nah an der Kante oder an der gesperrten Fläche.',
      ...(tight.length ? noBrim : { fixText: 'Anordnen', short: 'Anordnen', done: 'Teile verschoben', fix: () => { over.forEach(p => hooks.place(p.uid, wide(p))); }, alt: noBrim }) });
  }

  // --- Teil nicht auf 100 %: nur ein Hinweis (wer es so will, blendet ihn aus)
  const scaled = use.filter(p => Math.abs(p.scale - 100) > 0.05);
  if (scaled.length) out.push({ id: 'scale', level: 'info', optional: true, title: scaled.length > 1 ? `${scaled.length} Teile haben nicht 100 % Größe` : `Größe ${String(Math.round(scaled[0].scale * 10) / 10).replace('.', ',')} %`,
    why: scaled.length > 1 ? 'Die Teile sind verkleinert oder vergrößert.' : `„${scaled[0].name}“ ist verkleinert oder vergrößert (zum Beispiel von „Passend verkleinern“).`,
    fixText: 'Auf 100 %', short: 'Auf 100 %', done: 'Größe ist 100 %', fix: () => scaled.forEach(p => hooks.resetScale(p.uid)) });

  // --- Stützen: wo beginnt etwas in der Luft, und hält es trotzdem? (ohne Messung: große flache Unterseiten)
  const air = use.map(p => {
    if (edge.includes(p) || lean.includes(p) || p.supPaint) return null;
    const a = p.a, only = on(val(p, 'enable_support')), max = bridgeMax(typ(fil(p)));
    if (only && !(on(val(p, 'support_on_build_plate_only')) && a?.model && a.floating)) return null;
    const x = only ? ['bad', 'braucht auch Stützen auf dem Teil', `In ${mm(a.floating.z)} mm Höhe beginnt etwas frei in der Luft. Eingestellt sind Stützen nur ab der Druckplatte, die kommen dort nicht hin.`]
      : a?.floating ? ['bad', 'beginnt teilweise frei in der Luft', `In ${mm(a.floating.z)} mm Höhe ist darunter nichts, was hält. Ohne Stützen druckt der Drucker dort ins Leere.`]
      : a?.overhang?.reach > 3 ? [a.overhang.reach > 10 ? 'bad' : 'warn', `ragt ${mm(a.overhang.reach)} mm frei heraus`, `Ab ${mm(a.overhang.z)} mm Höhe hält nur eine Seite. Ohne Stützen hängt die Unterseite durch oder bricht ab.`]
      : a?.bridge?.span > max ? ['warn', `hat eine ${mm(a.bridge.span)} mm lange Brücke`, `Mit ${typ(fil(p)) || 'diesem Filament'} gelingen etwa ${max} mm frei gespannt, darüber hängt sie durch.`]
      : !a && p.ceiling > 150 ? ['info', 'hat Flächen, die in der Luft beginnen', 'Stützen sind aus. Kurze Brücken zwischen zwei Wänden gelingen meist, frei hängende Flächen nicht.'] : null;
    return x && { p, level: x[0], text: x[1], why: x[2] };
  }).filter(Boolean).sort((a, b) => RANK[a.level] - RANK[b.level]);
  // Günstigste Lösung zuerst: anders hinlegen kostet nichts, Stützen kosten Zeit und Material
  const free = (a, p) => !!a && !a.floating && !(a.overhang?.reach > 3) && !(a.bridge?.span > bridgeMax(typ(fil(p)))) && !(a.com?.out > 1);
  const angle = num(proc.support_threshold_angle ?? 30);
  const turn = air.length <= 6 && !(S.state.check_off || []).includes('turn') && air.every(x => x.p.a && !x.p.ranges.length && !on(val(x.p, 'enable_support')) && hooks.freeLay(x.p.uid, a => free(a, x.p)));
  if (air.length) {
    const l = air.map(x => x.p), plate = l.every(p => p.a && !p.a.model), many = l.length > 1;
    const sup = { fixText: `Baumstützen einschalten${l.length < use.length ? ' (nur dort)' : ''}`, short: 'Stützen an', done: plate ? 'Baumstützen sind an, sie stehen nur auf der Druckplatte' : 'Baumstützen sind an', fix: () => supports(l, use, angle) };
    const why = (many ? `„${l[0].name}“ ${air[0].text}. ` : '') + air[0].why, title = many ? `${names(l)} brauchen ${turn ? 'so ' : ''}Stützen` : `„${l[0].name}“ ${air[0].text}`;
    out.push(turn ? { id: 'turn', level: air[0].level, title, why: `${why} Anders hingelegt geht es ohne Stützen, das spart Zeit und Material.`,
      fixText: many ? 'Teile passend hinlegen' : 'Teil passend hinlegen', short: 'Hinlegen', done: many ? 'Teile hingelegt, Stützen sind nicht nötig' : 'Teil hingelegt, Stützen sind nicht nötig', fix: () => { hooks.orient(l.map(p => p.uid)); }, alt: sup }
      : { id: 'support', level: air[0].level, title, why, ...sup });
  }
  // --- Schräge Unterseiten unter 60° halten ohne Stützen: ab 35° stärker kühlen, über 45° auch langsamer fahren
  const steep = use.filter(p => p.a?.steep?.area > 100 && !edge.includes(p) && !lean.includes(p) && !air.some(x => x.p === p));
  if (steep.length) {
    const top = Math.max(...steep.map(p => p.a.steep.angle)), lw = num(proc.outer_wall_line_width) || (num(mach.nozzle_diameter) || 0.4) * 1.05, wall = num(proc.outer_wall_speed);
    const set = {}, held = steep.some(p => on(val(p, 'enable_support')));
    // Wie weit liegt die Linie bei diesem Winkel frei? Bei feinen Schichten weniger, dort muss der Lüfter früher ran
    const bare = deg => (num(proc.layer_height) || 0.2) * Math.tan(deg * Math.PI / 180) / lw * 100, from = [25, 10, 0].find(x => x <= bare(35));
    if (top > 45) for (const k of ['enable_overhang_speed', 'detect_overhang_wall']) if (!on(proc[k])) set[k] = '1';
    if (top > 45) for (const [k, v] of [['overhang_2_4_speed', 50], ['overhang_3_4_speed', 30], ['overhang_4_4_speed', 10]]) {
      const now = num(proc[k]) * (/%/.test(String(first(proc[k]))) ? wall / 100 : 1);
      if (!(now > 0 && now <= v * 1.3) && !(wall <= v)) set[k] = String(v);
    }
    // Liegt die Linie zu drei Vierteln frei, rollt sich ihr Rand auf: dort noch langsamer
    if (bare(top) >= 75 && !on(proc.slowdown_for_curled_perimeters)) set.slowdown_for_curled_perimeters = '1';
    const cool = [...new Set(steep.map(p => Math.min(p.extruder, fils.length) - 1))].map(i => {
      const f = fils[i], t = typ(f), hot = WARP.test(t), c = {};
      if (!on(f.enable_overhang_bridge_fan)) c.enable_overhang_bridge_fan = '1';
      if (!(num(f.overhang_fan_speed) >= overhangFan(t))) c.overhang_fan_speed = String(overhangFan(t));
      if (!hot && !(num(f.overhang_fan_threshold) <= from)) c.overhang_fan_threshold = `${from}%`;
      return { i, f, c };
    }).filter(x => x.i >= 0 && Object.keys(x.c).length);
    if (Object.keys(set).length || cool.length) out.push({ id: 'steep', level: top > 55 ? 'warn' : 'info', title: `${names(steep)} ${steep.length > 1 ? 'haben' : 'hat'} Überhänge bis ${top}°: ${held ? 'mehr Kühlung macht sie sauberer' : 'gut gekühlt geht es ohne Stützen'}`,
      why: `Der Drucker kühlt dann an diesen Stellen stärker${Object.keys(set).length ? ' und fährt dort langsamer' : ''}.${held ? '' : ' Das ist schneller als mit Stützen und spart Material.'}`,
      fixText: Object.keys(set).length ? 'Kühlung und Tempo anpassen' : 'Stärker kühlen', short: 'Anpassen', done: Object.keys(set).length ? 'Überhänge werden langsamer und besser gekühlt gedruckt' : 'Überhänge werden stärker gekühlt', fix: async () => {
        Object.assign(S.edits.process, set);
        for (const { i, f, c } of cool) for (const [k, v] of Object.entries(c)) {
          const x = Array.isArray(f[k]) ? [v, ...f[k].slice(1)] : v;
          if (slots[i].name === slots[0].name) S.edits.filament[k] = x; else await hooks.setSlot(i, k, x);
        }
        emit('edits-changed'); } });
  }
  // --- Stützen an, obwohl nichts sie braucht
  if (use.length && use.every(p => on(val(p, 'enable_support')) && !p.supPaint && !edge.includes(p) && free(p.a, p)) && use.some(p => p.a.steep?.angle > 90 - (angle || 30) || p.a.overhang || p.a.bridge))
    out.push({ id: 'nosup', level: 'info', optional: true, title: 'Stützen sind an, werden hier aber nicht gebraucht', why: 'Alle Schrägen und Brücken halten von selbst. Ohne Stützen geht der Druck schneller und braucht weniger Material.',
      fixText: 'Stützen ausschalten', short: 'Stützen aus', done: 'Stützen sind aus', fix: async () => { use.filter(p => p.settings.enable_support !== undefined).forEach(p => hooks.setPart(p.uid, 'enable_support', '')); await hooks.setQuick({ supports: 'off' }); } });

  // --- Dünne Wände: der klassische Wandgenerator lässt sie ohne Warnung weg
  const nd = num(mach.nozzle_diameter) || 0.4, thin = use.filter(p => p.a?.thin && p.a.thin.t < nd);
  const lost = thin.filter(p => p.a.thin.t < nd * 0.25), save = thin.filter(p => !lost.includes(p) && String(first(val(p, 'wall_generator'))) === 'classic' && !on(val(p, 'detect_thin_wall')));
  if (lost.length) out.push({ id: 'thin', level: 'warn', title: `${names(lost)} ${lost.length > 1 ? 'haben' : 'hat'} hauchdünne Wände (${mm2(lost[0].a.thin.t)} mm)`, why: `Unter etwa ${mm2(nd * 0.25)} mm fehlt die Wand im Druck. Das Teil dicker machen oder größer drucken.` });
  else if (save.length) out.push({ id: 'thin', level: 'warn', title: `Dünne Wand bei ${names(save)} würde fehlen`, why: `Sie ist nur ${mm2(save[0].a.thin.t)} mm dick, schmaler als die ${String(nd).replace('.', ',')}-mm-Düse. Mit dem Wandgenerator „Arachne“ wird sie gedruckt.`,
    fixText: 'Dünne Wände mitdrucken', short: 'Mitdrucken', done: 'Dünne Wände werden mitgedruckt', fix: () => { save.filter(p => p.settings.wall_generator).forEach(p => hooks.setPart(p.uid, 'wall_generator', '')); S.edits.process.wall_generator = 'arachne'; emit('edits-changed'); } });

  // --- Deckfläche: zu wenige Schichten lassen die Füllung durchscheinen
  const lhNow = num(proc.layer_height) || 0.2, deck = use.filter(p => p.a?.flatTop > 400 && num(val(p, 'sparse_infill_density')) < 100 && num(val(p, 'top_shell_layers')) > 0
    && Math.max(num(val(p, 'top_shell_layers')) * lhNow, num(val(p, 'top_shell_thickness')) || 0) < 0.6);
  if (deck.length) { const n = String(Math.ceil(0.8 / lhNow)); out.push({ id: 'deck', level: 'info', title: `Große Oberseite bei ${names(deck)}: Füllung kann durchscheinen`, why: `${num(val(deck[0], 'top_shell_layers'))} Deckschichten sind hier nur ${mm2(num(val(deck[0], 'top_shell_layers')) * lhNow)} mm dick.`,
    fixText: `${n} Deckschichten nehmen`, short: `${n} Schichten`, done: `${n} Deckschichten eingestellt`, fix: () => { deck.filter(p => p.settings.top_shell_layers).forEach(p => hooks.setPart(p.uid, 'top_shell_layers', '')); S.edits.process.top_shell_layers = n; emit('edits-changed'); } }); }
  // Glätten kostet Zeit und ist Geschmackssache: nur anbieten, nie von selbst einschalten
  const flat = use.filter(p => p.a?.flatTop > 400);
  if (S.state.quick?.mode === 'quality' && flat.length && /^(no ironing|)$/.test(String(first(proc.ironing_type) ?? ''))) out.push({ id: 'iron', level: 'info', optional: true, title: `Große Oberseite bei ${names(flat)}: Glätten macht sie noch schöner`, why: 'Die Düse fährt zum Schluss noch einmal über die oberste Fläche. Der Druck dauert dadurch etwas länger.',
    fixText: 'Glätten einschalten', short: 'Glätten', done: 'Glätten ist an', fix: () => hooks.setQuick({ ironing: true }) });

  // --- Einsatzort: weiches Material für draußen oder warme Orte
  const soft = need.warm ? use.filter(p => outdoor(typ(fil(p))) === 0) : [];
  if (soft.length) { const best = fils.map((f, i) => [outdoor(typ(f)) || 0, i]).sort((a, b) => b[0] - a[0])[0], t = typ(fils[best[1]]);
    out.push({ id: 'warm', level: 'warn', title: `${typ(fil(soft[0]))} ist nichts für draußen oder warme Orte`, why: `Es wird ab etwa 55 °C weich, im Auto oder in der Sonne verbiegt sich das Teil. Besser: ASA oder PETG.`,
      ...(best[0] ? { fixText: `Filament ${best[1] + 1} (${t}) nehmen`, short: `${t} nehmen`, done: `Druckt jetzt mit ${t}`, fix: () => soft.forEach(p => hooks.setExtruder(p.uid, best[1] + 1)) } : {}) }); }

  // --- Filament und Druckplatte
  const usedIdx = [...new Set(use.map(p => Math.min(p.extruder, fils.length) - 1))];
  const pk = PLATE_KEY[S.state.bed_type];
  for (const i of usedIdx) {
    const f = fils[i], t = typ(f) || 'Filament';
    if (pk && f[pk] !== undefined && num(f[pk]) === 0) out.push({ id: 'plate' + i, level: 'bad', title: `${t} passt nicht zur gewählten Druckplatte`,
      why: `Das Filamentprofil „${slots[i].name}“ sieht für diese Platte keine Betttemperatur vor. Bitte unter „Druckplatte“ die Platte wählen, die wirklich liegt.` });
    const temp = num(f.nozzle_temperature), lo = num(f.nozzle_temperature_range_low), hi = num(f.nozzle_temperature_range_high);
    if (temp && lo && hi && (temp < lo || temp > hi)) out.push({ id: 'temp' + i, level: 'warn', title: `Düse ${temp} °C liegt außerhalb des Bereichs für ${t}`,
      why: `Das Profil nennt ${lo}–${hi} °C.`, ...(i === 0 && 'nozzle_temperature' in S.edits.filament ? { fixText: 'Profilwert nehmen', short: 'Profilwert', done: 'Es gilt wieder der Profilwert', fix: () => { delete S.edits.filament.nozzle_temperature; emit('edits-changed'); } } : {}) });
  }
  // --- Mehrere Filamente an einem Drucker ohne Wechsler: Orca schreibt dann bei jedem Wechsel eine Pause (M600)
  if (usedIdx.length > 1 && String(first(mach.manual_filament_change) ?? '') === '1') out.push({ id: 'm600', level: 'warn', title: 'Filament wird von Hand gewechselt',
    why: 'Dieser Drucker hält bei jedem Farbwechsel an und wartet auf dich, oft in jeder Schicht. Die Druckzeit zählt das Warten nicht mit.' });

  // --- Besonderheiten des Materials (materials.js)
  const smooth = S.state.bed_type === 'High Temp Plate', nozzle = String(first(mach.nozzle_type) || '');
  const mats = usedIdx.map(i => ({ i, t: typ(fils[i]), m: material(typ(fils[i])), f: fils[i] })).filter(x => x.m);
  for (const { i, t, m, f } of mats) {
    // Nur prüfen, was der Nutzer selbst eingestellt hat – Herstellerprofile sind abgestimmt
    const own = k => (i === 0 && k in S.edits.filament) || S.presets.filament.some(p => p.name === slots[i].name && !p.system);
    if (m.fiber && nozzle === 'brass') out.push({ id: 'fiber' + i, level: 'bad', title: `${t} schleift die Messingdüse aus`, why: 'Faserverstärktes Filament braucht eine gehärtete Düse.' });
    if (smooth && ['PETG', 'TPU'].includes(m.key)) out.push({ id: 'smooth' + i, level: 'warn', title: `${t} haftet auf glatter Platte sehr stark`, why: 'Beim Ablösen kann die Platte beschädigt werden. Texturierte Platte nehmen oder vorher Klebestift auftragen.' });
    if (m.key === 'TPU' && slots.length > 1) out.push({ id: 'tpu' + i, level: 'warn', title: 'TPU im Filamentwechsler klemmt leicht', why: 'Weiches TPU gehört meist direkt an den Druckkopf, nicht in Canvas, AMS oder ähnliche.' });
    const bt = pk ? num(f[pk]) : NaN, fan = num(f.fan_max_speed);
    if (bt && own(pk) && (bt < m.bed[0] - 5 || bt > m.bed[1] + 10)) out.push({ id: 'bed' + i, level: 'warn', title: `Bett ${bt} °C ist für ${t} ungewöhnlich`, why: `Üblich sind ${m.bed[0]}–${m.bed[1]} °C.` });
    if (own('fan_max_speed') && (fan < m.fan[0] || fan > m.fan[1])) out.push({ id: 'fan' + i, level: 'warn', title: `Lüfter bis ${fan} % ist für ${t} ${fan > m.fan[1] ? 'viel' : 'wenig'}`,
      why: fan > m.fan[1] ? `Zu viel Kühlung lässt die Schichten schlecht verschmelzen${m.warp === 2 ? ' und das Teil reißen' : ''}. Üblich: höchstens ${m.fan[1]} %.` : `Zu wenig Kühlung gibt unsaubere Überhänge. Üblich: mindestens ${m.fan[0]} %.` });
  }
  // --- Langsam abkühlen: Teile aus ABS, ASA, PC, PA werfen sich hoch, wenn das Bett sofort ausgeht
  const slow = mats.filter(x => x.m.cool).sort((a, b) => b.m.cool - a.m.cool)[0];
  if (slow && !S.state.cooldown) out.push({ id: 'cool', level: 'info', title: `${slow.t} nach dem Druck langsam abkühlen lassen`,
    why: `Geht das Bett sofort aus, wirft sich das Teil leicht hoch. Mit dieser Option sinkt das Bett über ${slow.m.cool} Minuten in kleinen Schritten, erst dann geht es aus.`,
    fixText: `${slow.m.cool} min einschalten`, short: `${slow.m.cool} min einschalten`, done: `Bett kühlt über ${slow.m.cool} Minuten ab`, fix: () => setCooldown(slow.m.cool) });
  const kinds = [...new Set(mats.map(x => x.m.key))];
  if (kinds.length > 1) out.push({ id: 'bond', level: 'warn', title: `${kinds.join(' und ')} haften kaum aneinander`, why: 'Verschiedene Materialien in einem Druck trennen sich leicht. Als Stütze ist das gewollt, sonst besser ein Material nehmen.' });
  info = { mats, parts: use, proc, layer: num(proc.layer_height) || 0.2, nozzle: nd, fil0: fils[0] || {}, typeOf: p => typ(fil(p)) };

  // Reinigungsturm verlangt überall dieselben Schichthöhen (sonst Code -51)
  const steps = p => JSON.stringify([(p.ranges || []).filter(r => r.settings?.layer_height).map(r => [r.min_z, r.max_z, r.settings.layer_height]), p.varLayer || null]);
  if (usedIdx.length > 1 && on(proc.enable_prime_tower) && new Set(use.map(steps)).size > 1) out.push({ id: 'tower', level: 'bad', title: 'Reinigungsturm und verschiedene Schichthöhen gehen nicht zusammen',
    why: 'Orca lehnt das ab. Ohne Turm mischen sich die Farben kurz nach jedem Wechsel. Oder allen Teilen dieselben Höhenbereiche geben.',
    fixText: 'Reinigungsturm ausschalten', short: 'Turm aus', done: 'Reinigungsturm ist aus', fix: () => { S.edits.process.enable_prime_tower = '0'; emit('edits-changed'); } });
  // Orca lehnt den Druck ab (Code -62), wenn die Temperatur eines Filaments nicht im Bereich eines anderen liegt
  const T = usedIdx.map(i => ({ i, t: typ(fils[i]) || `Filament ${i + 1}`, v: num(fils[i].nozzle_temperature), lo: num(fils[i].nozzle_temperature_range_low), hi: num(fils[i].nozzle_temperature_range_high) }));
  const no = T.flatMap(a => T.filter(b => a !== b && a.v && b.lo && b.hi && (a.v < b.lo || a.v > b.hi)).map(b => [a, b]))[0];
  if (no) out.push({ id: 'mix', level: 'bad', title: `${no[0].t} und ${no[1].t} lassen sich nicht zusammen drucken`,
    why: `${no[0].t} druckt mit ${no[0].v} °C, ${no[1].t} braucht ${no[1].lo}–${no[1].hi} °C. Orca lehnt das ab. Bitte allen Teilen Filamente mit ähnlicher Temperatur geben.` });

  // --- Letzter Druck mit diesem Material: Problem gemeldet („Wie ist er geworden?“) → passende Änderung anbieten
  for (const r of rated) {
    const i = usedIdx.find(x => slots[x].name === r.filament); if (i === undefined) continue;
    const mine = slots[i].name === slots[0].name, fil = plainFil(r.filament), set = mine ? S.edits.filament : slots[i].set || {};
    const s = lastHint(r, { brim: use.every(p => !/^(no_brim|auto_brim|)$/.test(String(val(p, 'brim_type') ?? ''))),
      value: (t, k) => (t === 'filament' ? num(fils[i][k]) * (k === 'filament_max_volumetric_speed' && !(k in set) ? hooks.flow() : 1) : num(proc[k])) });
    if (!s) continue;
    const what = PROBLEMS[r.problem].l;
    out.push({ id: s.helped ? 'helped' : 'last', level: s.helped ? 'info' : 'warn', title: s.helped ? `Gegen „${what}“ hat geholfen: ${s.text}` : `Letzter Druck mit ${fil}: „${what}“`,
      why: s.helped ? `So wurde dein letzter Druck mit ${fil} gut. Dauerhaft wird es, wenn du es unter „Einstellungen“ speicherst.` : `${s.text ? `Vorschlag: ${s.text}. ` : ''}${s.tip}`,
      ...(s.text ? { fixText: s.text, short: s.short, done: s.text, fix: async () => {
        if (s.t === 'brim') { use.filter(p => p.settings.brim_type).forEach(p => hooks.setPart(p.uid, 'brim_type', '')); return void await hooks.setQuick({ brim: 'outer' }); }
        const old = s.t === 'filament' ? fils[i][s.key] : proc[s.key];
        if (s.t === 'process') use.filter(p => p.settings[s.key] !== undefined).forEach(p => hooks.setPart(p.uid, s.key, ''));
        const v = Array.isArray(old) ? [String(s.to), ...old.slice(1)] : String(s.to);
        if (s.t === 'filament' && !mine) return void await hooks.setSlot(i, s.key, v);
        S.edits[s.t][s.key] = v; emit('edits-changed');
      } } : {}) });
  }

  // --- Schichthöhe zur Düse
  const lh = num(proc.layer_height);
  if (lh && nd && lh > nd * 0.8 + 0.001) out.push({ id: 'layer', level: 'bad', title: `Schichthöhe ${lh} mm ist zu groß für die ${nd}-mm-Düse`, why: `Höchstens etwa ${(nd * 0.8).toFixed(2)} mm, sonst halten die Schichten nicht.`,
    ...('layer_height' in S.edits.process ? { fixText: 'Profilwert nehmen', short: 'Profilwert', done: 'Es gilt wieder der Profilwert', fix: () => { delete S.edits.process.layer_height; emit('edits-changed'); } } : {}) });
  return out.sort((a, b) => RANK[a.level] - RANK[b.level] || (b.id === 'last') - (a.id === 'last'));   // was beim letzten Druck schiefging, zuerst
}

export async function renderChecks() {
  const el = $('#pre-check'); if (!el || !hooks || !S.state) return;
  const my = ++seq;
  let list;
  try { list = await runChecks(); } catch (e) { console.error(e); list = []; }
  if (my !== seq) return;
  const off = S.state.check_off || [];
  const muted = list.filter(c => c.level !== 'bad' && off.includes(c.id));
  last = list.filter(c => !muted.includes(c));
  const empty = !hooks.parts().length;
  el.classList.toggle('hidden', empty);
  // Ist die Karte offen, steht derselbe Hinweis dort: die Zeile unten macht Platz (außer es kommt etwas Neues dazu)
  if (!el.open) seen = [];
  const line = last.filter(c => !c.optional);   // freiwillige Tipps stehen nur im Vorab-Check, nicht über „Platte slicen“
  $('#go-line').classList.toggle('hidden', empty || !line.length || (el.open && line.every(c => seen.includes(c.id))));
  if (empty) return;
  const n = last.filter(c => c.level !== 'info').length, top = last.some(c => c.level === 'bad') ? 'bad' : n ? 'warn' : 'ok';
  el.className = 'slice-card check-' + top;
  // Über „Platte slicen“ steht immer nur EIN Hinweis: der wichtigste, mit seiner Lösung
  const w = line[0];
  if (w) {
    $('#go-check').innerHTML = `<span>${ICON[w.level]} ${esc(w.title)}</span><small class="muted">${line.length > 1 ? `und ${line.length - 1} weitere${line.length > 2 ? '' : 'r'} · ` : ''}ansehen</small>`;
    $('#go-fix').classList.toggle('hidden', !w.fix); $('#go-fix').textContent = w.short || ''; $('#go-fix').disabled = false;
  }
  // Das Wichtigste zu heiklem Material steht immer in der Kopfzeile, ohne eigene Meldung
  const care = [...new Set((info?.mats || []).filter(x => x.m.brief).map(x => `${x.t}: ${x.m.brief}`))].join(' · ');
  $('#pre-check-sum').innerHTML = (top === 'ok'
    ? `<b>🟢 Vorab-Check: ${last.length ? 'keine Probleme' : 'alles gut'}</b>${last.length ? `<span class="small muted">${last.length === 1 ? '1 Tipp' : last.length + ' Tipps'}</span>` : ''}${muted.length ? `<span class="small muted">${muted.length === 1 ? '1 Hinweis' : muted.length + ' Hinweise'} ausgeblendet</span>` : ''}`
    : `<b>${ICON[top]} Vorab-Check: ${n === 1 ? '1 Hinweis' : n + ' Hinweise'}${last.length > n ? `, ${last.length - n === 1 ? '1 Tipp' : last.length - n + ' Tipps'}` : ''}</b><span class="small muted">${esc(last.find(c => c.level === top).title)}</span>`)
    + (care ? `<span class="small">📦 ${esc(care)}</span>` : '') + '<button class="linkish small" data-values>✏️ Schichthöhe, Wände, Füllung … ändern</button>';
  const row = (c, i) => `<div class="sc-row"><span>${ICON[c.level]} <b>${esc(c.title)}</b><br><small class="muted">${esc(c.why)}</small>`
    + `<span class="row wrap">${c.fix ? `<button class="primary small-btn" data-fix="${i}">${esc(c.fixText)}</button>` : ''}${c.alt ? `<button class="ghost small-btn" data-alt="${i}">${esc(c.alt.fixText)}</button>` : ''}`
    + `${c.level !== 'bad' ? `<button class="ghost small-btn" data-mute="${i}">Nicht mehr zeigen</button>` : ''}</span></span></div>`;
  const rest = last.length - SHOW;
  $('#pre-check-body').innerHTML = last.slice(0, SHOW).map(row).join('')
    + (rest > 0 ? `<details class="tipbox" data-box="more" ${openBox.more ? 'open' : ''}><summary>${rest === 1 ? '1 weiterer Hinweis' : rest + ' weitere Hinweise'}</summary>${last.slice(SHOW).map((c, i) => row(c, i + SHOW)).join('')}</details>` : '')
    + (last.length ? '' : '<div class="small muted">Geprüft: Lage und Standfestigkeit, Haftung und Rand, Überhänge und Brücken, dünne Wände, Temperaturen, Druckplatte und Schichthöhe.</div>')
    + (fixable().length > 1 ? `<div class="row"><button class="primary" data-all>✨ Alle ${fixable().length} beheben</button></div>` : '')
    + `<label class="check small"><input type="checkbox" data-auto ${S.state.check_auto ? 'checked' : ''}> Vorschläge vor dem Slicen automatisch übernehmen</label>`
    + (muted.length ? `<button class="linkish" data-unmute>Ausgeblendete Hinweise wieder zeigen (${muted.length})</button>` : '') + valuesHtml() + adviceHtml() + measuredHtml() + careHtml();
}

async function setCooldown(min) { await saveState({ cooldown: min }); emit('edits-changed'); }
/** Abkühlzeit für diesen Druck: nur bei Materialien, die davon profitieren (die Wahl bleibt für später gemerkt). */
export async function cooldownFor(slots) {
  if (!S.state.cooldown) return 0;
  const t = await Promise.all(slots.map(s => filamentType(s.name)));
  return t.some(x => material(x)?.cool) ? S.state.cooldown : 0;
}

const STRONG = ['wall_loops', 'sparse_infill_density', 'top_shell_layers', 'bottom_shell_layers'];
const applied = {};                   // Teil → Werte vor „Übernehmen“, für „Zurücknehmen“ an derselben Stelle
// Empfehlung passend zum Bauteil + Materialtipps (zugeklappt, nur auf Knopfdruck übernommen)
function adviceHtml() {
  advice = [];
  if (!info || !info.parts.length) return '';
  const now = (p, k) => p.settings[k] ?? info.proc[k] ?? S.meta?.options?.[k]?.default;
  const use = wanted();
  const eq = (k, a, b) => String(first(a) ?? '').replace('%', '') === String(b).replace('%', '');
  const show = (k, v) => { const x = String(first(v) ?? '–'); return ({ outer_only: 'außen', no_brim: 'kein Rand', auto_brim: 'automatisch' }[x] || choice(k, x)); };
  const rows = info.parts.slice(0, 8).map((p, i) => {
    const r = recommend(p, use, { type: info.typeOf(p), nozzle: info.nozzle, layer: info.layer, ...need, outer: num(now(p, 'outer_wall_speed')) });
    // „Belastet“ macht ein Teil nie schwächer: Was schon stärker eingestellt ist, bleibt
    const keep = ([k, v]) => k === 'brim_width' ? now(p, 'brim_type') !== 'no_brim' && isMore(now(p, k), 5) : use === 'last' && STRONG.includes(k) && isMore(now(p, k), v);
    const diff = Object.entries(r.set).filter(([k, v]) => !eq(k, now(p, k), v) && !keep([k, v]));
    const less = diff.filter(([k, v]) => STRONG.includes(k) && isMore(now(p, k), v)).map(([k]) => plainName(k));
    const undo = applied[p.uid] && Object.entries(applied[p.uid].set).every(([k, v]) => eq(k, now(p, k), v));
    advice[i] = { p, set: Object.fromEntries(diff) };
    return { n: diff.length, h: `<div class="sc-row"><span><b>${esc(p.name)}</b><br>`
      + (diff.length ? diff.map(([k, v]) => `<small>${esc(plainName(k))}: ${esc(show(k, now(p, k)))} → <b>${esc(show(k, v))}</b>${esc(unit(k))}</small>`).join('<br>') : `<small>✓ ${undo ? `Übernommen${applied[p.uid].edits ? ', steht jetzt auch unter Einstellungen' : ''}.` : 'Deine Einstellungen passen schon.'}</small>`)
      + (less.length ? `<br><small>${less.length === diff.filter(([k]) => STRONG.includes(k)).length ? 'Das reicht hier' : `Weniger (${less.map(esc).join(', ')}) reicht hier`} und spart Zeit und Material. So wie jetzt wird das Teil fester.</small>` : '')
      + `<br><small class="muted">${[...r.why, ...('brim_type' in advice[i].set || 'brim_width' in advice[i].set ? [r.brim] : [])].map(esc).join(' ')}</small></span>${diff.length ? `<button class="small-btn" data-advice="${i}">Übernehmen</button>` : undo ? `<button class="ghost small-btn" data-unadvice="${esc(p.uid)}">Zurücknehmen</button>` : ''}</div>` };
  }).sort((a, b) => !!b.n - !!a.n).map(r => r.h).join('');
  const open = advice.filter(a => Object.keys(a.set).length).length;
  return `<details class="tipbox" data-box="advice" ${openBox.advice ? 'open' : ''}><summary>🎯 Empfehlung passend zum Bauteil <span class="small muted">${open ? `· ${open === 1 ? '1 Vorschlag, freiwillig' : open + ' Vorschläge, freiwillig'}` : '· ✓ passt'}</span></summary>
    <div class="seg" id="adv-purpose">${Object.entries(PURPOSES).map(([k, l]) => `<button data-purpose="${k}" class="${k === use ? 'on' : ''}">${l}</button>`).join('')}</div>
    <div class="row wrap">${[['warm', '☀️ draußen oder warm'], ['fit', '📐 muss genau passen']].map(([k, l]) => `<label class="check small"><input type="checkbox" data-need="${k}" ${need[k] ? 'checked' : ''}> ${l}</label>`).join('')}</div>${rows}
    <div class="small muted">Berechnet aus Größe, Auflage und Material. Richtwerte, kein Ersatz für einen Testdruck bei sicherheitswichtigen Teilen.</div></details>`;
}
function careHtml() {
  if (!info || !info.parts.length) return '';
  return info.mats.map(({ t, m }) => `<details class="tipbox" data-box="m-${esc(t)}" ${openBox['m-' + t] ? 'open' : ''}><summary>📦 ${esc(t)}: Das ist zu beachten</summary><ul class="small">${m.care.map(c => `<li>${esc(c)}</li>`).join('')}<li>Bett: ${m.bed[0]}–${m.bed[1]} °C. Umgebung im Drucker: ${m.room}.</li>${m.soak ? `<li>Vorheizen: etwa ${m.soak} Minuten. Das bietet dir die App beim Tippen auf „Drucken“ an.</li>` : ''}<li>Filament trocknen: ${m.dry}.</li></ul>`
      + (m.cool ? `<label>Bett nach dem Druck langsam abkühlen<select data-cool>${[0, 15, 30, 45, 60].map(v => `<option value="${v}" ${v === (S.state.cooldown || 0) ? 'selected' : ''}>${v ? v + ' Minuten' : 'aus'}</option>`).join('')}</select></label>` : '') + '</details>').join('');
}

// ---------------------------------------------------------------- Wichtigste Werte direkt im Check ändern
const VALUES = ['layer_height', 'wall_loops', 'sparse_infill_density', 'sparse_infill_pattern', 'top_shell_layers', 'bottom_shell_layers', 'outer_wall_speed', 'seam_position', 'nozzle_temperature', 'bed', 'fan_max_speed'];
const SHORT = { nozzle_temperature: 'Düse', bed: 'Druckbett', fan_max_speed: 'Lüfter höchstens', outer_wall_speed: 'Tempo Außenwand', layer_height: 'Schichthöhe', seam_position: 'Naht' };
const keyOf = k => (k === 'bed' ? PLATE_KEY[S.state.bed_type] : k);
const kindOf = k => (['nozzle_temperature', 'bed', 'fan_max_speed'].includes(k) ? 'filament' : 'process');
function valuesHtml() {
  if (!info || !info.parts.length) return '';
  const n = VALUES.filter(k => keyOf(k) in S.edits[kindOf(k)]).length;
  const cell = k => {
    const key = keyOf(k), m = S.meta?.options?.[key]; if (!m) return '';
    const v = String(first((kindOf(k) === 'filament' ? info.fil0 : info.proc)[key] ?? m.default) ?? ''), mine = key in S.edits[kindOf(k)];
    const u = (m.sidetext_de || m.sidetext || '').replace('℃', '°C').replace(/^Schichten$/, '');
    const list = m.enum_values || [];
    return `<label class="${mine ? 'mine' : ''}"><span>${esc(SHORT[k] || plainName(key))}${u ? ` <small class="muted">${esc(u)}</small>` : ''}</span>`
      + (list.length ? `<select data-val="${k}">${list.map(x => `<option value="${esc(x)}" ${x === v ? 'selected' : ''}>${esc(choice(key, x))}</option>`).join('')}</select>`
        : `<input data-val="${k}" type="text" inputmode="decimal" autocomplete="off" value="${esc(v.replace('%', '').replace('.', ','))}">`) + '</label>';
  };
  return `<details class="tipbox" data-box="values" ${openBox.values ? 'open' : ''}><summary>✏️ Wichtigste Werte ändern <span class="small muted">${n ? `· ${n} von dir geändert` : ''}</span></summary>
    <div class="val-grid">${VALUES.map(cell).join('')}</div>
    <div class="small muted">Gilt für die ganze Platte${S.state.slots?.length > 1 ? ', Temperaturen und Lüfter für Filament 1' : ''}. Leeres Feld = wieder der Wert davor. Alles Weitere steht unter „Einstellungen“.</div></details>`;
}
function setValue(k, raw) {
  const key = keyOf(k), t = kindOf(k), m = S.meta.options[key], ed = S.edits[t], old = (t === 'filament' ? info.fil0 : info.proc)[key] ?? m.default;
  let v = String(raw).trim().replace(',', '.');
  if (v === '') delete ed[key];
  else {
    if (!m.enum_values?.length) {
      const n = Number(v);
      if (!Number.isFinite(n) || n < (m.min ?? 0) || (m.max !== undefined && n > m.max) || (k === 'layer_height' && n < 0.04)) return toast(`„${raw}“ geht hier nicht`, true);
      if (m.type === 'int' || m.type === 'ints') v = String(Math.round(n));
      if (m.type === 'percent' || /%$/.test(String(first(old)))) v += '%';
    }
    ed[key] = Array.isArray(old) ? [v, ...old.slice(1)] : v;
  }
  emit('edits-changed');
}

// ---------------------------------------------------------------- Was die App am Teil gemessen hat
function measuredHtml() {
  if (!info || !info.parts.length) return '';
  const rows = info.parts.slice(0, 8).map(p => {
    const a = p.a, l = [`${p.size.map(v => mm(v)).join(' × ')} mm, Auflage ${Math.round(p.contact)} mm²${a?.feet?.count > 1 ? ` auf ${a.feet.count} Füßen` : ''}`];
    if (a) l.push(a.floating ? `Beginnt in ${mm(a.floating.z)} mm Höhe frei in der Luft` : a.overhang?.reach > 1 ? `Größter Überstand ${mm(a.overhang.reach)} mm` : 'Kein nennenswerter Überstand',
      ...(a.bridge ? [`Längste Brücke ${mm(a.bridge.span)} mm`] : []), ...(a.thin ? [`Dünnste Wand ${mm2(a.thin.t)} mm`] : []), ...(a.com ? [a.com.out > 1 ? 'Schwerpunkt neben der Standfläche' : 'Steht im Gleichgewicht'] : []));
    else l.push('Offenes oder sehr großes Netz: Überhänge konnten nicht genau gemessen werden');
    if (p.fine) l.push('Rundungen: Schichten werden dort automatisch feiner');
    return `<div class="sc-row"><span><b>${esc(p.name)}</b><br>${l.map(t => `<small>${esc(t)}</small>`).join('<br>')}</span></div>`;
  }).join('');
  return `<details class="tipbox" data-box="measured" ${openBox.measured ? 'open' : ''}><summary>🔍 Am Teil gemessen</summary>${rows}${info.parts.length > 8 ? `<div class="small muted">und ${info.parts.length - 8} weitere Teile</div>` : ''}</details>`;
}

/** Offene Hinweise als Text: gehen mit dem Slice mit und stehen vor dem Druckstart noch einmal da. */
export async function checkTexts() { await renderChecks(); return last.filter(c => c.level !== 'info').map(c => c.title); }

const fixable = (l = last) => l.filter(c => c.fix && !c.optional && !c.ask && c.id !== 'big');   // Verkleinern ändert das Maß, bei Löchern kommt eine Rückfrage: nur einzeln und bewusst
/** Alles beheben, was eine Lösung hat: eins nach dem anderen und jedes Mal neu geprüft, denn eine neue Lage ändert die übrigen Hinweise. */
export async function solveAll() {
  const done = [], count = {}, off = S.state.check_off || [];
  for (let i = 0; i < 15; i++) {
    const c = fixable((await runChecks()).filter(x => x.level === 'bad' || !off.includes(x.id))).find(x => (count[x.id] || 0) < (x.id === 'stand' || x.id === 'lean' ? 2 : 1));
    if (!c) break;
    count[c.id] = (count[c.id] || 0) + 1;
    const msg = await c.fix();
    done.push(typeof msg === 'string' ? msg : c.done || c.fixText);
  }
  await renderChecks();
  return done;
}
/** Letzte Stufe vor dem Slicen: Vorschläge übernehmen (wenn so gewählt) oder bei sicheren Fehldrucken einmal nachfragen. false = nicht slicen. */
export async function beforeSlice() {
  await renderChecks();
  if (S.state.check_auto) {
    const done = await solveAll();
    if (done.length) toast(`Vorab-Check: ${done.slice(0, 3).join(' · ')}${done.length > 3 ? ` · ${done.length - 3} weitere` : ''}`);
  }
  // Teile neben der Platte fragt das Slicen selbst ab
  const bad = last.filter(c => c.level === 'bad' && !['outside', 'big'].includes(c.id));
  if (!bad.length) return true;
  const text = bad.slice(0, 3).map(c => `🔴 ${c.title}`).join('\n'), can = fixable(bad);
  if (!can.length) return !!(await dialog(`${text}\n\n${bad[0].why}`, { okText: 'Trotzdem slicen' }));
  const pick = await dialog(`Das geht beim Druck sehr wahrscheinlich schief:\n${text}\n\nVorschlag: ${can.map(c => c.fixText).join(', ')}.`, { okText: 'Beheben und slicen', extraText: 'So slicen' });
  if (!pick) return false;
  if (pick !== 'extra') { for (const c of can) await solve(c); await renderChecks(); }
  return true;
}
async function solve(c) { const msg = await c.fix(); if (msg !== '') toast(typeof msg === 'string' ? msg : `Erledigt: ${c.done || c.fixText}`); }

export function initChecks(h) {
  hooks = h;
  const el = $('#pre-check');
  // Direkt zu Schichthöhe & Co., ohne erst im Vorab-Check zu suchen
  $('#pre-check-sum').addEventListener('click', e => {
    if (!e.target.closest('[data-values]')) return;
    e.preventDefault(); el.open = openBox.values = true;
    const box = () => el.querySelector('[data-box=values]');
    if (box()) box().open = true;
    setTimeout(() => box()?.scrollIntoView({ block: 'start' }), 80);   // erst nach dem Aufklappen, der Inhalt kann inzwischen neu gezeichnet sein
  });
  // Kurzzeile über „Platte slicen“ führt zum Vorab-Check
  $('#go-check').onclick = () => { $('[data-act=deselect]').click(); el.open = true; seen = last.map(c => c.id); $('#go-line').classList.add('hidden'); requestAnimationFrame(() => el.scrollIntoView({ block: 'start' })); };
  $('#go-fix').onclick = async e => { const c = last.find(x => !x.optional); if (!c?.fix) return; e.target.disabled = true; await solve(c); renderChecks(); };
  el.addEventListener('change', async e => {
    const t = e.target;
    if (t.matches('[data-cool]')) setCooldown(+t.value);
    else if (t.matches('[data-val]')) { setValue(t.dataset.val, t.value); renderChecks(); }
    else if (t.matches('[data-need]')) { need[t.dataset.need] = t.checked; renderChecks(); }
    else if (t.matches('[data-auto]')) await saveState({ check_auto: t.checked });
  });
  el.addEventListener('toggle', () => { seen = el.open ? last.map(c => c.id) : []; $('#go-line').classList.toggle('hidden', el.open || !last.some(c => !c.optional)); });
  // Hinweis in der Vorschau: führt zur Lösung in „Vorbereiten“
  $('#pv-checks').addEventListener('click', e => { if (e.target.closest('button')) { $('#bottomnav [data-view=prepare]').click(); $('#go-check').click(); } });
  el.addEventListener('toggle', e => { const k = e.target.dataset?.box; if (k) openBox[k] = e.target.open; }, true);
  el.addEventListener('click', async e => {
    const b = e.target.closest('button'); if (!b) return;
    const off = S.state.check_off || [];
    if (b.dataset.fix !== undefined) { const c = last[+b.dataset.fix]; b.disabled = true; await solve(c); }
    if (b.dataset.alt !== undefined) { b.disabled = true; await solve(last[+b.dataset.alt].alt); }
    else if ('all' in b.dataset) { b.disabled = true; const done = await solveAll(); toast(`Erledigt: ${done.join(' · ')}`); }
    else if (b.dataset.purpose) purpose = b.dataset.purpose;
    else if (b.dataset.advice !== undefined) {
      const { p, set } = advice[+b.dataset.advice];
      const all = info.parts.length === 1, keys = Object.keys(set), pick = o => Object.fromEntries(keys.map(k => [k, o[k]]));
      applied[p.uid] = { set, part: pick(p.settings), edits: all ? pick(S.edits.process) : null };
      // ein Teil: normale Änderung (erscheint in „Das gilt für diesen Slice“), mehrere: nur für dieses Teil
      if (info.parts.length === 1) {
        for (const [k, v] of Object.entries(set)) { if (k in p.settings) hooks.setPart(p.uid, k, ''); S.edits.process[k] = v; }
        emit('edits-changed');
      } else for (const [k, v] of Object.entries(set)) hooks.setPart(p.uid, k, v);
    } else if (b.dataset.unadvice !== undefined) {
      const a = applied[b.dataset.unadvice]; delete applied[b.dataset.unadvice];
      for (const [k, v] of Object.entries(a.part)) hooks.setPart(b.dataset.unadvice, k, v ?? '');
      if (a.edits) { for (const [k, v] of Object.entries(a.edits)) if (v === undefined) delete S.edits.process[k]; else S.edits.process[k] = v; emit('edits-changed'); }
    } else if (b.dataset.mute !== undefined) await saveState({ check_off: [...new Set([...off, last[+b.dataset.mute].id])] });
    else if ('unmute' in b.dataset) await saveState({ check_off: [] });
    await renderChecks();
    if ('advice' in b.dataset || 'unadvice' in b.dataset) el.querySelector('[data-box=advice]')?.scrollIntoView({ block: 'nearest' });
  });
  on('queue-state', q => { if (JSON.stringify(q.rated || []) !== JSON.stringify(rated)) { rated = q.rated || []; renderChecks(); } });
  on('slice-card', () => { clearTimeout(timer); timer = setTimeout(renderChecks, 50); });
}

// ---------------------------------------------------------------- Kurz vor dem Druck: eingelegtes Filament
const base = t => String(t || '').toUpperCase().replace(/[\s_]+/g, '-').replace(/(\+|-?PLUS|-?PRO|-?BASIC)$/, '').split('-')[0];
/** Hinweise für den Prüfdialog: offene Punkte aus dem Slice und Vergleich mit dem, was der Drucker als eingelegt meldet. */
export async function printHints(jobId) {
  const out = [];
  let j;
  try { j = await api('jobs/' + jobId); } catch (_) { return out; }
  (j.result?.used?.checks || []).forEach(t => out.push(t));
  const fl = j.result?.filaments || [], st = j.result?.stats || {};
  const grams = j.result?.grams?.some(g => g > 0) ? j.result.grams : [parseFloat(st['total filament used [g]']) || 0];
  let r = {};
  if (fl.length && S.printerFilaments) try { r = await api('printer/filaments'); } catch (_) { /* dann nur die eigenen Spulen */ }
  const got = r.slots || [];
  // Meldet der Drucker seine Köpfe gerade selbst, gilt das (unten) – sonst die Marke vom letzten „Vom Drucker“
  if (!got.some(x => x.type)) (S.state.slots || []).forEach((x, i) => { if (x.empty && fl.length > 1 && (grams[i] > 0)) out.push(`Kopf ${i + 1} ist am Drucker leer, wird aber im Druck gebraucht.`); });
  out.push(...spoolHints(grams, got.filter(x => x.remaining_g != null).map(x => x.index)));
  if (!got.some(x => x.type)) return out;
  const unit = /canvas|ams/i.test(r.source || '') ? 'Fach' : 'Kopf';
  for (let i = 0; i < fl.length; i++) {
    if (fl.length > 1 && !(grams[i] > 0)) continue;   // Farbe wird in diesem Druck nicht gebraucht
    const g = got.find(x => x.index === i), want = await filamentType(fl[i].name);
    if (!want) continue;
    if (!g || !g.type) { if (fl.length > 1) out.push(`${unit} ${i + 1} ist leer, der Druck braucht dort ${want}.`); continue; }
    if (base(g.type) !== base(want)) out.push(`In ${unit} ${i + 1} steckt ${g.type}, gesliced ist für ${want}.`);
    if (g.remaining_g != null && grams[i] > g.remaining_g) out.push(`${unit} ${i + 1}: noch ${Math.round(g.remaining_g)} g auf der Spule, der Druck braucht ${Math.round(grams[i])} g.`);
  }
  return out;
}
