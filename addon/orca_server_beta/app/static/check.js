// Vorab-Check: vergleicht vor dem Slicen Material, Einstellungen und Teile und bietet „Beheben“ an.
// Reine Hinweise – es wird nie etwas ungefragt geändert und nichts blockiert.
import { $, api, S, on, saveState, emit, toast } from './core.js';
import { baseValues, optName } from './slicecard.js';
import { material, recommend, PURPOSES } from './materials.js';

const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const first = v => (Array.isArray(v) ? v[0] : v);
const num = v => parseFloat(first(v));
// Materialien, die sich beim Abkühlen verziehen (auch solche, die nicht in materials.js stehen)
const WARP = /^(ABS|ASA|PA|PC(?!TG)|PP|PE(?!T)|HIPS|PET-|PPS|PPA)/i;
const PLATE_KEY = { 'Cool Plate': 'cool_plate_temp', 'Engineering Plate': 'eng_plate_temp', 'High Temp Plate': 'hot_plate_temp',
  'Textured PEI Plate': 'textured_plate_temp', 'Textured Cool Plate': 'textured_cool_plate_temp', 'Supertack Plate': 'supertack_plate_temp' };
const ICON = { bad: '🔴', warn: '🟡', info: '🔵' };

let hooks = null, seq = 0, timer = null, last = [];
let info = null;                      // Material und Teile der letzten Prüfung (für Empfehlung und Materialtipps)
let purpose = 'alltag', advice = [];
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
  const fils = await Promise.all(slots.map(async (s, i) => ({ ...await baseValues('filament', s.name), ...(i === 0 ? S.edits.filament : {}) })));
  const fil = p => fils[Math.min(p.extruder, fils.length) - 1] || fils[0] || {};
  const typ = f => String(first(f.filament_type) || '').toUpperCase();
  const val = (p, k) => p.settings[k] ?? proc[k];
  const on = v => ['1', 'true'].includes(String(first(v)));
  const names = l => l.length > 2 ? `${l.length} Teile` : l.map(p => `„${p.name}“`).join(' und ');

  // --- Lage
  const off = parts.filter(p => !p.inside), zone = parts.filter(p => p.inside && p.inZone);
  if (off.length) out.push({ id: 'outside', level: 'bad', title: `${names(off)} ${off.length > 1 ? 'liegen' : 'liegt'} nicht ganz auf der Platte`,
    why: 'Solche Teile werden nicht mitgedruckt.', fixText: 'Anordnen', fix: hooks.arrange });
  if (zone.length) out.push({ id: 'zone', level: 'bad', title: `${names(zone)} ${zone.length > 1 ? 'liegen' : 'liegt'} in der Sperrzone`, why: 'Dort liegt noch ein fertiges Teil.' });
  const use = parts.filter(p => p.inside);

  // --- Haftung: kein Rand bei heiklem Material oder kleiner Auflage
  const risky = use.filter(p => {
    if (val(p, 'brim_type') !== 'no_brim' || num(val(p, 'raft_layers')) > 0) return false;
    const t = typ(fil(p)), slim = p.height > 5 * Math.sqrt(Math.max(p.contact, 0.01));
    p.why = WARP.test(t) ? `${t} zieht sich beim Abkühlen zusammen und hebt an den Ecken ab.`
      : t.startsWith('PETG') && p.contact < 4000 ? `PETG haftet ohne Rand bei kleinen und mittleren Teilen unsicher (Auflage ${Math.round(p.contact)} mm²).`
      : p.contact < 150 || slim ? `${slim ? 'Hohes Teil auf kleiner' : 'Sehr kleine'} Auflage (${Math.round(p.contact)} mm²): Es kann sich beim Druck lösen.` : '';
    return p.why;
  });
  if (risky.length) out.push({ id: 'brim', level: 'warn', title: `Kein Rand (Brim) bei ${names(risky)}`, why: risky[0].why, fixText: 'Rand 5 mm einschalten',
    fix: async () => { risky.filter(p => p.settings.brim_type).forEach(p => hooks.setPart(p.uid, 'brim_type', '')); await hooks.setQuick({ brim: 'outer' }); } });

  // --- Rand ragt über die Platte
  const wide = p => (/^(outer_only|outer_and_inner)$/.test(val(p, 'brim_type')) ? num(val(p, 'brim_width')) || 0 : 0);
  const over = use.filter(p => wide(p) > p.edge + 0.01);
  if (over.length) out.push({ id: 'edge', level: 'warn', title: `Der Rand von ${names(over)} ragt über die Platte`, why: 'Das Teil liegt zu nah an der Kante.', fixText: 'Anordnen', fix: hooks.arrange });

  // --- Stützen: große flache Unterseiten in der Luft
  const air = use.filter(p => !on(val(p, 'enable_support')) && !p.supPaint && p.ceiling > 150);
  if (air.length) out.push({ id: 'support', level: 'info', title: `${names(air)} hat Flächen, die in der Luft beginnen`.replace(/^(\d+ Teile|.* und .*) hat/, '$1 haben'),
    why: `Stützen sind aus. Kurze Brücken zwischen zwei Wänden gelingen meist, frei hängende Flächen nicht.`, fixText: 'Baumstützen einschalten',
    fix: async () => { air.filter(p => p.settings.enable_support).forEach(p => hooks.setPart(p.uid, 'enable_support', '')); await hooks.setQuick({ supports: 'tree' }); } });

  // --- Filament und Druckplatte
  const usedIdx = [...new Set(use.map(p => Math.min(p.extruder, fils.length) - 1))];
  const pk = PLATE_KEY[S.state.bed_type];
  for (const i of usedIdx) {
    const f = fils[i], t = typ(f) || 'Filament';
    if (pk && f[pk] !== undefined && num(f[pk]) === 0) out.push({ id: 'plate' + i, level: 'bad', title: `${t} passt nicht zur gewählten Druckplatte`,
      why: `Das Filamentprofil „${slots[i].name}“ sieht für diese Platte keine Betttemperatur vor. Bitte unter „Druckplatte“ die Platte wählen, die wirklich liegt.` });
    const temp = num(f.nozzle_temperature), lo = num(f.nozzle_temperature_range_low), hi = num(f.nozzle_temperature_range_high);
    if (temp && lo && hi && (temp < lo || temp > hi)) out.push({ id: 'temp' + i, level: 'warn', title: `Düse ${temp} °C liegt außerhalb des Bereichs für ${t}`,
      why: `Das Profil nennt ${lo}–${hi} °C.`, ...(i === 0 && 'nozzle_temperature' in S.edits.filament ? { fixText: 'Profilwert nehmen', fix: () => { delete S.edits.filament.nozzle_temperature; emit('edits-changed'); } } : {}) });
  }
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
    fixText: `${slow.m.cool} min einschalten`, fix: () => setCooldown(slow.m.cool) });
  const kinds = [...new Set(mats.map(x => x.m.key))];
  if (kinds.length > 1) out.push({ id: 'bond', level: 'warn', title: `${kinds.join(' und ')} haften kaum aneinander`, why: 'Verschiedene Materialien in einem Druck trennen sich leicht. Als Stütze ist das gewollt, sonst besser ein Material nehmen.' });
  info = { mats, parts: use, proc, layer: num(proc.layer_height) || 0.2, nozzle: num(mach.nozzle_diameter) || 0.4, typeOf: p => typ(fil(p)) };

  const temps = usedIdx.map(i => num(fils[i].nozzle_temperature)).filter(Boolean);
  if (temps.length > 1 && Math.max(...temps) - Math.min(...temps) > 30) out.push({ id: 'mix', level: 'warn', title: 'Die Filamente brauchen sehr verschiedene Temperaturen',
    why: `${Math.min(...temps)} und ${Math.max(...temps)} °C in einem Druck: Das verstopft leicht die Düse und die Farben haften schlecht aneinander.` });

  // --- Schichthöhe zur Düse
  const lh = num(proc.layer_height), nd = num(mach.nozzle_diameter);
  if (lh && nd && lh > nd * 0.8 + 0.001) out.push({ id: 'layer', level: 'bad', title: `Schichthöhe ${lh} mm ist zu groß für die ${nd}-mm-Düse`, why: `Höchstens etwa ${(nd * 0.8).toFixed(2)} mm, sonst halten die Schichten nicht.`,
    ...('layer_height' in S.edits.process ? { fixText: 'Profilwert nehmen', fix: () => { delete S.edits.process.layer_height; emit('edits-changed'); } } : {}) });
  return out;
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
  $('#go-check').classList.toggle('hidden', empty || !last.some(c => c.level !== 'info'));
  if (empty) return;
  const n = last.filter(c => c.level !== 'info').length, top = last.some(c => c.level === 'bad') ? 'bad' : n ? 'warn' : 'ok';
  el.className = 'slice-card check-' + top;
  const w = last.find(c => c.level === top);
  if (w) $('#go-check').textContent = `${ICON[top]} ${w.title}${n > 1 ? ` (+${n - 1})` : ''} · ansehen`;
  $('#pre-check-sum').innerHTML = top === 'ok'
    ? `<b>🟢 Vorab-Check: ${last.length ? 'keine Probleme' : 'alles gut'}</b>${last.length ? `<span class="small muted">${last.length === 1 ? '1 Tipp' : last.length + ' Tipps'}</span>` : ''}`
    : `<b>${ICON[top]} Vorab-Check: ${n === 1 ? '1 Hinweis' : n + ' Hinweise'}</b><span class="small muted">${esc(last.find(c => c.level === top).title)}</span>`;
  $('#pre-check-body').innerHTML = last.map((c, i) => `<div class="sc-row"><span>${ICON[c.level]} <b>${esc(c.title)}</b><br><small class="muted">${esc(c.why)}</small>`
    + `<span class="row wrap">${c.fix ? `<button class="primary small-btn" data-fix="${i}">${esc(c.fixText)}</button>` : ''}`
    + `${c.level !== 'bad' ? `<button class="ghost small-btn" data-mute="${i}">Nicht mehr zeigen</button>` : ''}</span></span></div>`).join('')
    + (last.length ? '' : '<div class="small muted">Geprüft: Lage der Teile, Haftung und Rand, Stützen, Temperaturen, Druckplatte und Schichthöhe.</div>')
    + (muted.length ? `<button class="linkish" data-unmute>Ausgeblendete Hinweise wieder zeigen (${muted.length})</button>` : '') + adviceHtml();
}

async function setCooldown(min) { await saveState({ cooldown: min }); emit('edits-changed'); }
/** Abkühlzeit für diesen Druck: nur bei Materialien, die davon profitieren (die Wahl bleibt für später gemerkt). */
export async function cooldownFor(slots) {
  if (!S.state.cooldown) return 0;
  const t = await Promise.all(slots.map(s => filamentType(s.name)));
  return t.some(x => material(x)?.cool) ? S.state.cooldown : 0;
}

// Empfehlung passend zum Bauteil + Materialtipps (zugeklappt, nur auf Knopfdruck übernommen)
function adviceHtml() {
  advice = [];
  if (!info || !info.parts.length) return '';
  const now = (p, k) => p.settings[k] ?? info.proc[k];
  const eq = (k, a, b) => String(first(a) ?? '').replace('%', '') === String(b).replace('%', '');
  const show = v => { const x = String(first(v) ?? '–'); return ({ outer_only: 'außen', no_brim: 'kein Rand', auto_brim: 'automatisch', cubic: 'Kubisch' }[x] || x); };
  const rows = info.parts.slice(0, 8).map((p, i) => {
    const r = recommend(p, purpose, { type: info.typeOf(p), nozzle: info.nozzle, layer: info.layer });
    const diff = Object.entries(r.set).filter(([k, v]) => !eq(k, now(p, k), v));
    advice[i] = { p, set: Object.fromEntries(diff) };
    return `<div class="sc-row"><span><b>${esc(p.name)}</b><br>`
      + (diff.length ? diff.map(([k, v]) => `<small>${esc(optName(k))}: ${esc(show(now(p, k)))} → <b>${esc(show(v))}</b></small>`).join('<br>') : '<small>✓ Deine Einstellungen passen schon.</small>')
      + `<br><small class="muted">${r.why.map(esc).join(' ')}</small></span>${diff.length ? `<button class="small-btn" data-advice="${i}">Übernehmen</button>` : ''}</div>`;
  }).join('');
  return `<details class="tipbox" data-box="advice" ${openBox.advice ? 'open' : ''}><summary>🎯 Empfehlung passend zum Bauteil</summary>
    <div class="seg" id="adv-purpose">${Object.entries(PURPOSES).map(([k, l]) => `<button data-purpose="${k}" class="${k === purpose ? 'on' : ''}">${l}</button>`).join('')}</div>${rows}
    <div class="small muted">Berechnet aus Größe, Auflage und Material. Richtwerte, kein Ersatz für einen Testdruck bei sicherheitswichtigen Teilen.</div></details>`
    + info.mats.map(({ t, m }) => `<details class="tipbox" data-box="m-${esc(t)}" ${openBox['m-' + t] ? 'open' : ''}><summary>📦 ${esc(t)}: Das ist zu beachten</summary><ul class="small">${m.care.map(c => `<li>${esc(c)}</li>`).join('')}<li>Bett: ${m.bed[0]}–${m.bed[1]} °C. Umgebung im Drucker: ${m.room}.</li>${m.soak ? `<li>Vorheizen: etwa ${m.soak} Minuten. Das bietet dir die App beim Tippen auf „Drucken“ an.</li>` : ''}<li>Filament trocknen: ${m.dry}.</li></ul>`
      + (m.cool ? `<label>Bett nach dem Druck langsam abkühlen<select data-cool>${[0, 15, 30, 45, 60].map(v => `<option value="${v}" ${v === (S.state.cooldown || 0) ? 'selected' : ''}>${v ? v + ' Minuten' : 'aus'}</option>`).join('')}</select></label>` : '') + '</details>').join('');
}

/** Offene Hinweise als Text: gehen mit dem Slice mit und stehen vor dem Druckstart noch einmal da. */
export async function checkTexts() { await renderChecks(); return last.filter(c => c.level !== 'info').map(c => c.title); }

export function initChecks(h) {
  hooks = h;
  const el = $('#pre-check');
  // Kurzzeile über „Platte slicen“ führt zum Vorab-Check
  $('#go-check').onclick = () => { $('[data-act=deselect]').click(); el.open = true; el.scrollIntoView({ block: 'center' }); };
  el.addEventListener('change', e => { if (e.target.matches('[data-cool]')) setCooldown(+e.target.value); });
  el.addEventListener('toggle', e => { const k = e.target.dataset?.box; if (k) openBox[k] = e.target.open; }, true);
  el.addEventListener('click', async e => {
    const b = e.target.closest('button'); if (!b) return;
    const off = S.state.check_off || [];
    if (b.dataset.fix !== undefined) { const c = last[+b.dataset.fix]; b.disabled = true; await c.fix(); toast(`Behoben: ${c.fixText}`); }
    else if (b.dataset.purpose) purpose = b.dataset.purpose;
    else if (b.dataset.advice !== undefined) {
      const { p, set } = advice[+b.dataset.advice];
      // ein Teil: normale Änderung (erscheint in „Das gilt für diesen Slice“), mehrere: nur für dieses Teil
      if (info.parts.length === 1) {
        for (const [k, v] of Object.entries(set)) { if (k in p.settings) hooks.setPart(p.uid, k, ''); S.edits.process[k] = v; }
        emit('edits-changed');
      } else for (const [k, v] of Object.entries(set)) hooks.setPart(p.uid, k, v);
      toast('Empfehlung übernommen – zurücknehmen in „Das gilt für diesen Slice“');
    } else if (b.dataset.mute !== undefined) await saveState({ check_off: [...new Set([...off, last[+b.dataset.mute].id])] });
    else if ('unmute' in b.dataset) await saveState({ check_off: [] });
    renderChecks();
  });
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
  if (!fl.length || !S.printerFilaments) return out;
  let r;
  try { r = await api('printer/filaments'); } catch (_) { return out; }
  const got = r.slots || [];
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
