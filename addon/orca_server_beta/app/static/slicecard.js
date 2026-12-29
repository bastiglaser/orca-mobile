// Karte „Das gilt für diesen Slice“: zeigt in Vorbereiten alles, was vom gewählten Profil abweicht
// (Schnellwahl, ungespeicherte Änderungen aus Einstellungen, Werte je Teil) samt Herkunft und ↺.
import { $, api, enc, S, on, emit, dialog, saveState } from './core.js';

const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const TYPES = { process: 'Prozess', filament: 'Filament', machine: 'Drucker' };
const cache = {};          // "typ/name" → Werte des Profils (für „vorher“)
let hooks = null;          // {quickValues, quickLabel, base, objects, quickOff, setPart}
let seq = 0, timer = null;
let last = null;           // Stand der Karte: wird beim Slicen mitgeschickt und in der Vorschau gezeigt

export const optName = k => { const m = S.meta?.options?.[k]; return (m && (m.label_de || m.full_label_de || m.label)) || k; };
// Einfache Wörter für die häufigsten Werte, überall gleich (Karte, Empfehlung, Vorschau, Meldungen). Der Name aus „Einstellungen“ steht klein daneben.
const PLAIN = { wall_loops: 'Wände', flush_into_infill: 'Spülen in die Füllung', flush_into_objects: 'Spülen ins Teil', top_shell_thickness: 'Mindestdicke oben (mm)', bottom_shell_thickness: 'Mindestdicke unten (mm)', sparse_infill_density: 'Füllung innen', top_shell_layers: 'Deckschichten oben', bottom_shell_layers: 'Bodenschichten unten',
  sparse_infill_pattern: 'Füllmuster', brim_type: 'Rand (Brim)', brim_width: 'Randbreite',
  nozzle_temperature: 'Düsentemperatur', nozzle_temperature_initial_layer: 'Düse, erste Schicht', textured_plate_temp: 'Betttemperatur', hot_plate_temp: 'Betttemperatur', cool_plate_temp: 'Betttemperatur', eng_plate_temp: 'Betttemperatur',
  outer_wall_speed: 'Tempo der Außenwand', filament_max_volumetric_speed: 'Materialfluss höchstens', support_top_z_distance: 'Abstand zur Stütze', elefant_foot_compensation: 'Unterste Schicht schmaler',
  // im Reiter stehen diese Namen unter einer Überschrift, einzeln sagen sie nichts („Aktivieren“, „Erste Schicht“)
  enable_prime_tower: 'Reinigungsturm', support_type: 'Stützenart', inner_wall_speed: 'Tempo der Innenwand', sparse_infill_speed: 'Tempo der Füllung', internal_solid_infill_speed: 'Tempo der massiven Füllung',
  top_surface_speed: 'Tempo der Oberseite', initial_layer_speed: 'Tempo der ersten Schicht', textured_plate_temp_initial_layer: 'Bett, erste Schicht', hot_plate_temp_initial_layer: 'Bett, erste Schicht',
  cool_plate_temp_initial_layer: 'Bett, erste Schicht', eng_plate_temp_initial_layer: 'Bett, erste Schicht' };
export const plainName = k => PLAIN[k] || optName(k);
const name = plainName;
const where = r => [PLAIN[r.key] && optName(r.key) !== PLAIN[r.key] ? `„${optName(r.key)}“` : '', place(r.key) || TYPES[r.type]].filter(Boolean).join(' · ');
let places = null;         // Option → „Seite › Gruppe“ wie im Einstellungen-Reiter (viele Namen kommen doppelt vor)
function place(k) {
  if (!places) {
    places = {};
    for (const l of Object.values(S.meta?.layouts || {})) for (const p of l) for (const g of p.groups || []) for (const o of g.options || [])
      places[o.key] ||= [p.title_de || p.title, g.title_de || g.title].filter(Boolean).join(' › ');
  }
  return places[k] || '';
}
export const unit = k => { const m = S.meta?.options?.[k] || {}, u = m.sidetext_de || m.sidetext || ''; return !u || u === '%' || /%/.test(u) || /^bool/.test(m.type) ? '' : ' ' + u; };
const fmt = v => { const s = Array.isArray(v) ? v.join(', ') : String(v ?? ''); return s === '' ? '–' : s.length > 28 ? s.slice(0, 26) + '…' : s; };
export const choice = (k, v) => { if (/^bools?$/.test(S.meta?.options?.[k]?.type) && v !== undefined) { const b = String(Array.isArray(v) ? v[0] : v); return b === '1' || b === 'true' ? 'an' : 'aus'; } const e = S.meta?.options?.[k]?.enum_labels_de; const i = S.meta?.options?.[k]?.enum_values?.indexOf?.(String(v)); return e && i >= 0 && e[i] ? e[i] : v; };

/** Aufgelöste Werte eines Profils (zwischengespeichert, bis die Profile neu geladen werden). */
export function clearProfileCache() { for (const k of Object.keys(cache)) delete cache[k]; }
export async function baseValues(type, nm) {
  if (!nm) return {};
  const key = type + '/' + nm;
  if (!cache[key]) { try { cache[key] = (await api(`presets/${type}/${enc(nm)}`)).values || {}; } catch (_) { cache[key] = {}; } }
  return cache[key];
}

async function collect() {
  const rows = [];
  const bases = {
    process: { ...await baseValues('process', hooks.base()), ...hooks.seam() },
    filament: await baseValues('filament', S.state.filament),
    machine: await baseValues('machine', S.state.machine),
  };
  const same = (a, b) => String(Array.isArray(a) ? a[0] : a ?? '') === String(Array.isArray(b) ? b[0] : b ?? '');
  const qv = hooks.quickValues();
  for (const [k, v] of Object.entries(qv)) {
    if (k in S.edits.process) continue;
    if (k in bases.process && same(bases.process[k], v)) continue;
    rows.push({ type: 'process', key: k, from: bases.process[k], to: v });
  }
  for (const t of Object.keys(TYPES)) for (const [k, v] of Object.entries(S.edits[t] || {})) {
    const from = t === 'process' && k in qv ? qv[k] : bases[t][k];
    if (from !== undefined && same(from, v) && document.activeElement?.closest('#set-groups') === null) { delete S.edits[t][k]; continue; }   // wieder wie im Profil: keine Änderung mehr
    rows.push({ type: t, key: k, from, to: v, edit: true });
  }
  return rows;
}

function objectRows() {
  const out = [];
  for (const o of hooks.objects()) {
    const n = Object.keys(o.settings || {}).length, m = (o.modifiers || []).length, r = (o.ranges || []).length;
    if (n + m + r) out.push({ name: o.name || 'Teil', n, m, r, uid: o.uid, set: o.settings || {} });
  }
  return out;
}

export async function render() {
  const el = $('#slice-card'); if (!el || !hooks || !S.state) return;
  const my = ++seq;
  const rows = await collect();
  if (my !== seq) return;
  const objs = objectRows();
  const dirty = Object.values(S.edits).reduce((a, e) => a + Object.keys(e).length, 0);
  $('#bottomnav [data-view="settings"]')?.classList.toggle('dot', dirty > 0);
  document.querySelectorAll('#set-type button').forEach(b => b.classList.toggle('dot', Object.keys(S.edits[b.dataset.type] || {}).length > 0));   // in welchem Reiter die Änderung steckt
  const qv = hooks.quickValues(), base = { ...await baseValues('process', hooks.base()), ...hooks.seam() };
  if (my !== seq) return;
  const cool = await hooks.cooldown();
  if (my !== seq) return;
  const ql = hooks.quickLabel(), fine = hooks.fine(), flow = hooks.flow() < 1 ? 'Tempo wird so begrenzt, dass das Filament sicher nachkommt (höchstens 80 % des Materialflusses)' : '';
  const parts = [hooks.base() || '–'];
  if (ql) parts.push(ql);
  const own = rows.filter(r => r.edit), quick = rows.filter(r => !r.edit);
  if (own.length) parts.push(`${own.length} ${own.length === 1 ? 'eigene Änderung' : 'eigene Änderungen'}`);
  if (objs.length) parts.push(`${objs.length} Teil${objs.length === 1 ? '' : 'e'} mit eigenen Werten`);
  const extra = [];   // Änderungen an weiteren Filamenten (z. B. aus „Wie ist der Druck geworden?“)
  for (const [i, s] of hooks.slots().entries()) if (i) for (const [k, v] of Object.entries(s.set || {})) extra.push({ i, name: s.name, k, v, from: (await baseValues('filament', s.name))[k] });
  if (my !== seq) return;
  if (extra.length) parts.push(`${extra.length} an weiteren Filamenten`);
  const plain = !ql && !own.length && !objs.length && !extra.length;
  const was = k => S.edits.process[k] ?? qv[k] ?? base[k] ?? S.meta?.options?.[k]?.default;
  const key = ['layer_height', 'wall_loops', 'sparse_infill_density'].map(k => `${name(k)} ${fmt(was(k))}${unit(k)}`).join(' · ');
  last = { text: plain ? '' : parts.slice(1).join(' · '),
    rows: [key, ...(cool ? [`Bett kühlt nach dem Druck über ${cool} Minuten langsam ab`] : []), ...(fine.length ? [`Feinere Schichten an Rundungen: ${fine.join(', ')}`] : []), ...(flow ? [flow] : []), ...own.map(r => `${name(r.key)}: ${fmt(choice(r.key, r.from))} → ${fmt(choice(r.key, r.to))}${unit(r.key)}`), 
      ...extra.map(x => `Filament ${x.i + 1}, ${name(x.k)}: ${fmt(x.from)} → ${fmt(x.v)}${unit(x.k)}`),
      ...objs.flatMap(o => [...Object.entries(o.set).map(([k, v]) => `${o.name}: ${name(k)} ${fmt(choice(k, v))}${unit(k)}`), ...(o.m + o.r ? [`${o.name}: ${o.m} Modifier, ${o.r} Höhenbereiche`] : [])])].slice(0, 40) };
  $('#slice-card-sum').innerHTML = `<b>Das gilt für diesen Slice</b><span class="small muted">${esc(plain ? parts[0] + ' · unverändert' : last.text)}</span>`;
  emit('slice-card', last);
  const body = [];
  body.push(`<div class="small muted">Drucker: ${esc(S.state.machine)}<br>Filament: ${esc(S.state.filament)}<br>Prozess: ${esc(hooks.base())}</div>`);
  const row = (r, i) => `<div class="sc-row"><span><b>${esc(name(r.key))}</b> <small class="muted">${esc(where(r))}</small><br>`
    + `<small>${r.from === undefined ? '' : esc(fmt(choice(r.key, r.from))) + ' → '}<b>${esc(fmt(choice(r.key, r.to)))}</b>${esc(unit(r.key))}</small>${r.edit ? ' <i class="chip">von dir geändert · nicht gespeichert</i>' : ''}</span>`
    + (r.edit ? `<button class="ghost small-btn" data-sc="reset" data-i="${i}" title="Zurück auf den Wert davor">↺</button>` : '') + '</div>';
  own.forEach((r, i) => body.push(row(r, i)));
  extra.forEach((x, i) => body.push(`<div class="sc-row"><span><b>Filament ${x.i + 1}: ${esc(name(x.k))}</b> <small class="muted">${esc(x.name)}</small><br><small>${esc(fmt(x.from))} → <b>${esc(fmt(x.v))}</b>${esc(unit(x.k))}</small></span><button class="ghost small-btn" data-sc="slot" data-i="${i}" title="Zurück auf den Wert davor">↺</button></div>`));
  if (ql) body.push(`<div class="sc-row"><span>⚡ <b>${esc(ql)}</b><br><small class="muted">${S.state.quick?.mode && S.state.quick.mode !== 'profile' ? 'Schnellwahl' : 'Oben von dir gewählt'}${quick.length ? `, setzt ${quick.length} Wert${quick.length === 1 ? '' : 'e'}` : ''}</small></span><button class="ghost small-btn" data-sc="quick-off">Ausschalten</button></div>`
    + (quick.length ? `<details class="sc-quick"><summary class="small">Diese Werte zeigen</summary>${quick.map(row).join('')}</details>` : ''));
  if (fine.length) body.push(`<div class="sc-row"><span>〰️ <b>Feinere Schichten an Rundungen</b><br><small class="muted">${esc(fine.join(', '))} · abschaltbar: Teil antippen, „Für Fortgeschrittene“, „Schichthöhe & Höhenbereiche“</small></span></div>`);
  const seam = 'seam_position' in hooks.seam() && !Object.keys(S.edits.process).some(k => /^(seam_|scarf_)/.test(k)) && !['1', 'true'].includes(String(was('spiral_mode')));
  if (seam) body.push(`<div class="sc-row"><span>🧵 <b>Naht versteckt</b><br><small class="muted">hinten in einer Linie, an Rundungen schräg auslaufend</small></span><button class="ghost small-btn" data-sc="seam-off">Aus</button></div>`);
  if (flow) body.push(`<div class="sc-row"><span>💧 <b>Reserve gegen Unterextrusion</b><br><small class="muted">${flow}</small></span></div>`);
  // Objektfenster: leere Felder zeigen, was ohne eigenen Wert gilt
  document.querySelectorAll('input[data-oset]').forEach(f => { f.placeholder = 'Platte: ' + fmt(was(f.dataset.oset)); });
  objs.forEach(o => {
    Object.entries(o.set).forEach(([k, v]) => body.push(`<div class="sc-row"><span>🧩 <b>${esc(o.name)}: ${esc(name(k))}</b><br><small>${esc(fmt(choice(k, was(k))))} → <b>${esc(fmt(choice(k, v)))}</b>${esc(unit(k))}</small> <i class="chip">nur dieses Teil</i></span>`
      + `<button class="ghost small-btn" data-sc="part" data-uid="${esc(o.uid)}" data-k="${esc(k)}" title="Wie die anderen Teile">↺</button></div>`));
    if (o.m + o.r) body.push(`<div class="sc-row"><span>🧩 <b>${esc(o.name)}</b><br><small class="muted">${[o.m && o.m + ' Modifier', o.r && o.r + ' Höhenbereich' + (o.r > 1 ? 'e' : '')].filter(Boolean).join(' · ')} · Teil antippen zum Ändern</small></span></div>`);
  });
  const dropped = Object.entries(S.dropped || {}).filter(([k]) => !(k in S.edits.process));
  if (dropped.length) body.push(`<div class="sc-row"><span><small class="muted">Von der Schnellwahl ersetzt:</small><br><small>${dropped.map(([k, v]) => `${esc(name(k))} ${esc(fmt(choice(k, v)))}${esc(unit(k))}`).join(', ')}</small></span><button class="ghost small-btn" data-sc="undrop">Zurückholen</button></div>`);
  if (plain) body.push('<div class="small muted">Alles kommt aus den gewählten Profilen, nichts wurde angepasst.</div>');
  if (cool) body.push(`<div class="sc-row"><span>🌡 <b>Bett kühlt nach dem Druck langsam ab</b><br><small class="muted">über ${cool} Minuten, danach geht es aus</small></span><button class="ghost small-btn" data-sc="cool-off">Aus</button></div>`);
  if (dirty) body.push(`<div class="row"><button class="ghost" data-sc="discard">Alle ungespeicherten Änderungen verwerfen</button></div>`);
  if (own.length) body.push('<div class="small muted">Ungespeicherte Änderungen aus „Einstellungen“ gelten sofort. Speichern machst du dort.</div>');
  $('#slice-card-body').innerHTML = body.join('');
  $('#slice-card-body').onclick = async e => {
    const b = e.target.closest('[data-sc]'); if (!b) return;
    if (b.dataset.sc === 'quick-off') hooks.quickOff();
    else if (b.dataset.sc === 'reset') { const r = own[+b.dataset.i]; delete S.edits[r.type][r.key]; emit('edits-changed'); }
    else if (b.dataset.sc === 'slot') { const x = extra[+b.dataset.i]; await hooks.setSlot(x.i, x.k, null); }
    else if (b.dataset.sc === 'seam-off') { await saveState({ hide_seam: false }); emit('edits-changed'); emit('quick-changed'); }
    else if (b.dataset.sc === 'cool-off') { await saveState({ cooldown: 0 }); render(); }
    else if (b.dataset.sc === 'part') hooks.setPart(b.dataset.uid, b.dataset.k, '');
    else if (b.dataset.sc === 'undrop') { Object.assign(S.edits.process, Object.fromEntries(dropped)); S.dropped = null; emit('edits-changed'); }
    else if (b.dataset.sc === 'discard') { if (!(await dialog(`${dirty} ungespeicherte Änderung${dirty === 1 ? '' : 'en'} verwerfen? Danach gelten wieder die Werte aus dem Profil.`, { okText: 'Verwerfen' }))) return; for (const t of Object.keys(TYPES)) S.edits[t] = {}; emit('edits-changed'); }
  };
}

export function initSliceCard(h) {
  hooks = h;
  const later = () => { clearTimeout(timer); timer = setTimeout(render, 200); };
  on('plate-changed', later);
  document.addEventListener('plate-shown', later);   // andere Platte gewählt: Karte, Hinweise und „Gesliced“ gelten je Platte
  document.addEventListener('plate-shown', () => { clearTimeout(timer); timer = setTimeout(render, 200); });
  $('#sel-bed').addEventListener('change', () => setTimeout(render, 300));
  render();
}

/** Zusammenfassung für den Slice-Auftrag (immer frisch berechnet). */
export async function sliceSummary() { await render(); return last; }
