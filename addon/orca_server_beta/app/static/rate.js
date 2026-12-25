// „Wie ist der Druck geworden?“: ein Tipp nach dem Druck, bei 👎 das Problem wählen.
// Daraus wird ein Vorschlag für den nächsten Slice mit demselben Material (erscheint im Vorab-Check, geändert wird nur auf Tippen).
import { material } from './materials.js';

const num = v => parseFloat(Array.isArray(v) ? v[0] : v);
export const plainFil = n => String(n || '').split('@')[0].trim();
const de = v => String(Math.round(v * 100) / 100).replace('.', ',');

/** So schnell fährt die Außenwand wirklich: Der Materialfluss des Filaments bremst sie oft unter den eingestellten Wert. */
function realSpeed(u) {
  const v = num(u.outer_wall_speed), flow = num(u.filament_max_volumetric_speed), h = num(u.layer_height), w = String(u.outer_wall_line_width ?? '').includes('%') ? 0 : num(u.outer_wall_line_width) || 0;
  return flow > 0 && h > 0 ? Math.min(v, flow / (h * ((w || 0.42) - h * 0.215))) : v;
}

/** Druck lief weit unter dem höchsten Materialfluss: Dann hilft langsamer drucken nicht, es klemmt woanders. */
const slow = u => num(u?.flow_peak) < num(u?.filament_max_volumetric_speed) * 0.6;

// t: Prozess oder Filament, dir: in welche Richtung es hilft, to: neuer Wert (null = hier ist nichts mehr zu holen), tip: was sonst hilft
export const PROBLEMS = {
  faeden: { l: 'Fäden', t: 'filament', key: 'nozzle_temperature', what: 'Düse', u: ' °C', dir: -1,
    to: u => (num(u.nozzle_temperature) - 5 >= (num(u.nozzle_temperature_range_low) || 170) ? num(u.nozzle_temperature) - 5 : null),
    tip: m => `Meist ist das Filament feucht.${m ? ` Trocknen: ${m.dry}.` : ' Vorher trocknen.'}` },
  loest: { l: 'Hat sich gelöst', brim: true, t: 'filament', key: 'bed', what: 'Bett', u: ' °C', dir: 1,
    to: (u, m) => (num(u.bed) + 5 <= (m ? m.bed[1] : 60) ? num(u.bed) + 5 : null),
    tip: () => 'Platte vorher mit Spülmittel und warmem Wasser waschen, nicht mehr mit den Fingern anfassen.' },
  rau: { l: 'Außen rau oder wellig', t: 'process', key: 'outer_wall_speed', what: 'Tempo der Außenwand', u: ' mm/s', dir: -1,
    to: u => { const v = realSpeed(u); return v > 30 ? Math.max(30, Math.round(v * 0.7 / 5) * 5) : null; },
    tip: () => 'Der Drucker muss fest stehen und darf nicht wackeln.' },
  luecken: { l: 'Löcher oder dünne Linien', t: 'filament', key: 'filament_max_volumetric_speed', what: 'Materialfluss höchstens', u: ' mm³/s', dir: -1,
    to: u => { const v = Math.min(num(u.filament_max_volumetric_speed), num(u.flow_peak) || Infinity); return v > 3 && !slow(u) ? Math.round(v * 8) / 10 : null; },
    tip: (_, u) => (slow(u) ? 'Am Tempo lag es kaum, der Druck war weit unter der Grenze des Filaments. ' : '') + 'Prüfen, ob die Spule frei läuft und die Düse nicht verstopft ist.' },
  bricht: { l: 'Bricht zwischen den Schichten', t: 'filament', key: 'nozzle_temperature', what: 'Düse', u: ' °C', dir: 1,
    to: u => (num(u.nozzle_temperature) + 5 <= (num(u.nozzle_temperature_range_high) || 0) ? num(u.nozzle_temperature) + 5 : null),
    tip: () => 'Liegend gedruckt hält ein Teil mehr aus als stehend.' },
  stuetzen: { l: 'Stützen gehen schwer ab', t: 'process', key: 'support_top_z_distance', what: 'Abstand zur Stütze', u: ' mm', dir: 1,
    to: u => (num(u.support_top_z_distance) + 0.05 <= 0.36 ? Math.round((num(u.support_top_z_distance) + 0.05) * 100) / 100 : null),
    tip: () => 'Stützen lassen sich leichter lösen, solange das Teil noch etwas warm ist.' },
  oben: { l: 'Oberseite hat Löcher', t: 'process', key: 'top_shell_layers', what: 'Deckschichten oben', u: '', dir: 1,
    to: u => (num(u.top_shell_layers) < 10 ? num(u.top_shell_layers) + 2 : null),
    tip: () => 'Mehr Füllung hilft ebenfalls.' },
  fuss: { l: 'Unten zu breit', t: 'process', key: 'elefant_foot_compensation', what: 'Unterste Schicht schmaler', u: ' mm', dir: 1,
    to: u => (num(u.elefant_foot_compensation) + 0.1 <= 0.41 ? Math.round((num(u.elefant_foot_compensation) + 0.1) * 100) / 100 : null),
    tip: () => 'Das Bett darf dafür nicht zu heiß sein.' },
  anders: { l: 'Etwas anderes', tip: () => '' },
};

/** Vorschlag zu einem Problem aus den Werten des Drucks: {t, key, from, to, text, short, dir} oder nur {tip}. */
export function suggest(problem, used) {
  const p = PROBLEMS[problem]; if (!p) return null;
  const m = material(used?.filament_type), tip = p.tip(m, used);
  if (p.brim && /^(no_brim|auto_brim|)$/.test(used?.brim_type ?? '')) return { t: 'brim', text: 'Rand (Brim) 5 mm außen', short: 'Rand an', tip };
  if (!p.key || !used) return { tip };
  const from = num(used[p.key]), to = Number.isFinite(from) ? p.to(used, m) : null;
  if (to === null || !Number.isFinite(to)) return { tip };
  return { t: p.t, key: p.key === 'bed' ? used.bed_key : p.key, from, to, dir: p.dir, tip, text: `${p.what} ${de(to)}${p.u} statt ${de(from)}${p.u}`, short: `${p.what.split(' ')[0]} ${de(to)}${p.u}` };
}

/**
 * Hinweis für den Vorab-Check: letzter Druck mit diesem Material hatte ein Problem, oder die Lösung von damals ist gerade nicht eingestellt.
 * r: Eintrag vom Server {filament, problem, name, used, good}, now: {brim, wert(t, key)} = was für den nächsten Slice gilt.
 */
export function lastHint(r, now) {
  const p = PROBLEMS[r.problem], s = suggest(r.problem, r.used);
  if (!p || r.problem === 'anders' || !s) return null;
  if (r.good) {   // danach gab es einen guten Druck: nur erinnern, wenn dessen Wert jetzt fehlt
    if (s.t === 'brim') return /^(no_brim|auto_brim|)$/.test(r.good.brim_type ?? '') || now.brim ? null : { ...s, helped: true };
    if (!s.key) return null;
    const was = num(r.good[p.key]), cur = now.value(s.t, s.key);
    if (!Number.isFinite(was) || !Number.isFinite(cur) || (was - s.from) * s.dir <= 0 || (cur - was) * s.dir >= -1e-6) return null;
    return { ...s, to: was, helped: true, text: `${p.what} ${de(was)}${p.u} statt ${de(cur)}${p.u}`, short: `${p.what.split(' ')[0]} ${de(was)}${p.u}` };
  }
  if (s.t === 'brim') return now.brim ? null : s;
  if (!s.key) return s;
  const cur = now.value(s.t, s.key);
  if (!Number.isFinite(cur)) return s;
  // „statt“ nennt den Wert, der jetzt gilt (andere Schnellvorlage), nicht den vom letzten Druck
  return (cur - s.to) * s.dir >= -1e-6 ? null : { ...s, text: `${p.what} ${de(s.to)}${p.u} statt ${de(cur)}${p.u}` };
}

const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
/** Zeile „Wie ist er geworden?“ (Aufträge, Gerät, Verlauf). d: {id, name, result, rating} */
export function rateHtml(d, short = false, taken = null) {
  if (!d) return '';
  const r = d.rating, b = (v, t, c = 'small-btn', fil = '') => `<button class="${c}" data-rate="${esc(d.id)}" data-v="${v}" data-fil="${esc(fil)}">${t}</button>`;
  if (!r) return `<div class="row wrap rate"><span>${d.result === 'abgebrochen' ? 'Wie sah er bis dahin aus?' : 'Wie ist er geworden?'}</span>${b('gut', '👍 Gut')}${b('schlecht', '👎 Nicht gut')}</div>`;
  if (r.ok) return `<div class="rate">👍 Gut geworden ${b('', 'ändern', 'linkish')}</div>`;
  if (!r.problem) return `<div class="rate">👎 Was ist das Problem?<div class="row wrap">${Object.entries(PROBLEMS).map(([k, p]) => b(k, p.l)).join('')}</div>${b('', 'zurück', 'linkish')}</div>`;
  const s = suggest(r.problem, r.used), type = esc(plainFil(r.used?.filament_name) || 'diesem Filament');
  // Mehrere Filamente gedruckt: vorausgewählt ist das meistgedruckte, ein Tipp nimmt das andere
  const which = !short && PROBLEMS[r.problem]?.t === 'filament' && r.fils?.length > 1
    ? `<div class="row wrap"><span class="small">Bei welchem Filament?</span>${r.fils.map(([i, n]) => b(r.problem, `${n === r.used?.filament_name ? '✓ ' : ''}${esc(plainFil(n))}`, 'small-btn', i)).join('')}</div>` : '';
  return `<div class="rate">👎 ${esc(PROBLEMS[r.problem]?.l || r.problem)} ${b('schlecht', 'ändern', 'linkish')}${which}`
    + (short ? '' : s?.text ? `<div class="small"><b>Vorschlag: ${esc(s.text)}</b>. ${taken?.(s, r.used) ? '✓ Übernommen, gilt für den nächsten Slice.</div>' : `Beim nächsten Slice mit ${type} bietet dir Orca das mit einem Knopf an.</div>`}` : r.problem === 'anders' ? '<div class="small">Gemerkt, steht im Verlauf.</div>' : '')
    + (s?.tip && !short ? `<div class="small">${esc(s.tip)}</div>` : '') + '</div>';
}
