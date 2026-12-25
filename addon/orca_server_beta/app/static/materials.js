// Lokale Wissensbasis: worauf es je Filament ankommt, und Empfehlung für Wände/Füllung/Rand passend zum Bauteil.
// Alles Richtwerte aus der Praxis (keine Messwerte des Nutzers) – läuft ohne Internet im Browser.

// soak: Bauraum vorheizen (min), cool: Bett nach dem Druck langsam abkühlen (min), room: Umgebung im Drucker
// brief: das Wichtigste in einem Satz (nur bei heiklem Material)
// bed: übliche Betttemperatur, fan: sinnvolle Lüfterspanne in %, warp: 0 = kaum, 1 = etwas, 2 = stark
export const MATERIALS = {
  PLA: { soak: 0, cool: 0, room: '20–30 °C, offen', bed: [45, 65], fan: [60, 100], warp: 0, dry: '50 °C, 5 h', care: [
    'Viel Kühlung. In einem geschlossenen Drucker Deckel oder Tür öffnen, sonst wird es im Druckkopf weich und verstopft.',
    'Wird ab etwa 55 °C weich: nichts fürs Auto oder die pralle Sonne.'] },
  PETG: { soak: 0, cool: 0, room: '20–40 °C, keine Zugluft', bed: [65, 85], fan: [10, 70], warp: 1, dry: '65 °C, 6 h', care: [
    'Haftet auf glatter PEI-Platte oft zu stark und kann sie beschädigen: texturierte Platte oder Klebestift als Trennschicht nehmen.',
    'Zieht Fäden, wenn es feucht ist. Weniger Kühlung macht die Schichten fester.',
    'Rand einschalten, wenn das Teil klein oder hoch ist.'] },
  ABS: { brief: 'Gehäuse geschlossen halten, gut lüften', soak: 20, cool: 30, room: '45–60 °C, geschlossen', bed: [90, 110], fan: [0, 40], warp: 2, dry: '80 °C, 5 h', care: [
    'Braucht einen geschlossenen, warmen Bauraum ohne Zugluft.',
    'Zieht sich stark zusammen: Rand an, wenig Kühlung, große Teile nicht zu dicht füllen.',
    'Riecht und gibt Dämpfe ab: gut lüften oder filtern.'] },
  ASA: { brief: 'Gehäuse geschlossen halten, gut lüften', soak: 20, cool: 30, room: '45–60 °C, geschlossen', bed: [90, 110], fan: [0, 40], warp: 2, dry: '80 °C, 5 h', care: [
    'Wie ABS: geschlossener, warmer Bauraum, Rand an, wenig Kühlung, gut lüften.',
    'Hält Sonne und Wetter aus, gut für draußen.'] },
  TPU: { soak: 0, cool: 0, room: '20–35 °C', bed: [30, 60], fan: [30, 100], warp: 0, dry: '55 °C, 6 h', care: [
    'Langsam drucken und trocken halten: Feuchtes TPU zieht starke Fäden.',
    'Weiches TPU gehört meist nicht in Canvas, AMS oder ähnliche Wechsler, sondern direkt an den Druckkopf.',
    'Haftet auf glatter PEI-Platte sehr stark: Klebestift als Trennschicht nehmen.'] },
  PA: { brief: 'Gehäuse geschlossen halten, vorher trocknen', soak: 20, cool: 30, room: '45–60 °C, geschlossen', bed: [70, 110], fan: [0, 40], warp: 2, dry: '80 °C, 8 h oder länger', care: [
    'Nimmt sehr schnell Wasser auf: unmittelbar vor dem Druck trocknen und aus der Trockenbox drucken.',
    'Zieht sich stark zusammen: geschlossener Bauraum, Rand und Klebestift.'] },
  PC: { brief: 'Gehäuse geschlossen halten, vorher trocknen', soak: 30, cool: 60, room: 'möglichst über 50 °C, geschlossen', bed: [100, 120], fan: [0, 40], warp: 2, dry: '80 °C, 6 h', care: [
    'Braucht sehr heiße Düse, heißes Bett und warmen, geschlossenen Bauraum.',
    'Zieht sich stark zusammen: Rand an, kaum Kühlung.'] },
  PVA: { soak: 0, cool: 0, room: '20–40 °C, trocken', bed: [45, 60], fan: [50, 100], warp: 0, dry: '50 °C, 8 h', care: ['Nur als wasserlösliche Stütze gedacht. Wird an der Luft schnell unbrauchbar: luftdicht lagern.'] },
};

/** „PETG-CF“, „PLA+“, „PA6-GF“ … → {key, fiber, ...Eintrag} oder null, wenn unbekannt. */
export function material(type) {
  const t = String(type || '').toUpperCase().replace(/\s+/g, '-');
  const key = ['PETG', 'PLA', 'ABS', 'ASA', 'TPU', 'PVA', 'PC', 'PA'].find(k => t.startsWith(k) && !(k === 'PC' && t.startsWith('PCTG')) && !(k === 'PA' && /^PA[A-Z]/.test(t)))
    || (/^(PCTG|PET$)/.test(t) ? 'PETG' : /^(TPE|TPC)/.test(t) ? 'TPU' : null);
  if (!key) return null;
  const fiber = /-(CF|GF|KF)\b|CF\d*$|GF\d*$/.test(t);
  return { key, fiber, ...MATERIALS[key], care: [...(fiber ? ['Enthält Fasern und schleift: nur mit gehärteter Düse drucken. Eine Messingdüse ist nach wenigen Drucken ausgeschliffen.'] : []), ...MATERIALS[key].care] };
}

// Wie weit eine Brücke frei gespannt gelingt (mm)
const SPAN = { PLA: 30, PETG: 15, ABS: 20, ASA: 20, PA: 15, PC: 15, TPU: 8, PVA: 15 };
export const bridgeMax = type => SPAN[material(type)?.key] || 15;
/** Lüfter an Überhängen (%): PLA voll, heikles Material nur wenig, sonst reißen die Schichten */
export const overhangFan = type => ({ PLA: 100, PVA: 100, PETG: 80, TPU: 80, ABS: 40, ASA: 40, PA: 30, PC: 30 }[material(type)?.key] || 60);
/** Verträgt Sonne, Auto und Wärme? 0 = nein, 1 = Wärme ja, Dauersonne eher nicht, 2 = ja, undefined = unbekannt */
export const outdoor = type => ({ PLA: 0, PVA: 0, PETG: 1, ABS: 1, TPU: 1, PA: 1, PC: 1, ASA: 2 }[material(type)?.key]);

export const PURPOSES = { deko: 'Deko', alltag: 'Alltag', last: 'Belastet' };

/**
 * Empfehlung für ein Teil. Die Wandstärke wächst logarithmisch mit der Größe: doppelt so großes Teil → +15 % Wand.
 * p: {length (größte Kante), height, contact, volume, surface, ceiling}, e: {type, nozzle, layer, warm, fit, outer: aktuelles Tempo der Außenwand}
 */
export function recommend(p, purpose, e) {
  const m = material(e.type) || { key: '', warp: 1 };
  const lw = e.nozzle * 1.1, n = v => Math.max(1, Math.ceil(v - 0.25));
  const size = Math.min(1.5, Math.max(0.85, 1 + 0.15 * Math.log2(Math.max(p.length, 1) / 50)));
  const base = { deko: [0.8, 10, 0.8, 0.6], alltag: [1.2, 15, 1.0, 0.8], last: [1.6, 30, 1.2, 1.0] }[purpose];
  const wall = base[0] * size;
  const loops = Math.min(6, Math.max(2, n(wall / lw)));
  const set = { wall_loops: String(loops), sparse_infill_density: `${base[1]}%`,
    top_shell_layers: String(Math.max(3, n(base[2] / e.layer))), bottom_shell_layers: String(Math.max(3, n(base[3] / e.layer))) };
  const why = [`Größte Kante ${Math.round(p.length)} mm: Wand etwa ${(loops * lw).toFixed(1).replace('.', ',')} mm (${loops} Linien).`];
  if (purpose === 'last') { set.sparse_infill_pattern = 'cubic'; why.push('Wände tragen mehr als Füllung. Lege das Teil so, dass die Kraft nicht zwischen den Schichten zieht.'); }
  if (m.key === 'TPU') { if (purpose !== 'last') set.sparse_infill_density = '10%'; why.push('TPU: Mehr Wände und Füllung machen das Teil härter.'); }
  if (m.warp === 2 && parseInt(set.sparse_infill_density, 10) > 25) { set.sparse_infill_density = '25%'; why.push(`${m.key}: Mehr Füllung würde den Verzug verstärken.`); }
  // mittlere Dicke aus Volumen und Oberfläche: dünne Teile sind schon durch die Wände massiv
  if (p.volume > 0 && 2 * p.volume / p.surface < 2 * loops * lw * 0.6) why.push('Dünnes Teil: Es wird schon durch die Wände fast massiv, die Füllung spielt kaum eine Rolle.');
  if (e.warm) {
    const o = outdoor(e.type);
    if (o === 0) why.push(`${m.key} wird ab etwa 55 °C weich. Für draußen oder warme Orte besser ASA oder PETG nehmen.`);
    else if (o === 1) why.push(`${m.key} verträgt Wärme besser als PLA. Steht das Teil dauernd in der Sonne, hält ASA am längsten.`);
    if (o !== undefined && +set.wall_loops < 3) set.wall_loops = '3';
  }
  if (e.fit) {
    // „Exakte Wand“ wirkt nur, wenn die Außenwand nach den Innenwänden kommt
    Object.assign(set, { precise_outer_wall: '1', wall_sequence: 'inner wall/outer wall' });
    if (!(e.outer <= 60)) set.outer_wall_speed = '60';
    why.push('Maßhaltig: genaue und langsame Außenwand. Löcher werden trotzdem oft 0,1 bis 0,2 mm enger, plane für steckbare Teile rundum etwa 0,2 mm Spiel ein.');
  }
  let brim = '';
  const slim = p.height > 5 * Math.sqrt(Math.max(p.contact, 0.01)), small = p.contact < (m.key === 'PETG' ? 4000 : 150);
  if (m.warp === 2 || slim || (small && (m.warp || p.contact < 150))) {
    const w = m.warp === 2 && p.length > 80 ? 8 : 5;
    set.brim_type = 'outer_only'; set.brim_width = String(w);
    brim = `Rand ${w} mm: ${m.warp === 2 ? `${m.key} hebt sonst an den Ecken ab` : slim ? 'hohes Teil auf kleiner Auflage' : 'kleine Auflage'}.`;
  }
  return { set, why, brim };
}
