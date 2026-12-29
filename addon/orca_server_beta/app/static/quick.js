// Schnellvorlagen (Max. Qualität / Max. Speed / Stabil) und eigene Anpassungen je Druckerprofil
import { S, saveState } from './core.js';

// Basis sind die abgestimmten Profile derselben Düse, darauf kommen bewährte Anpassungen.
// layer: gewünschte Schichthöhe im Verhältnis zur Düse, falls es für die Düse kein Profil mit diesem Namen gibt.
// Diese Standardwerte bleiben fest; eigene Anpassungen liegen in state.quick_custom[Druckerprofil][Vorlage].
export const QUICK = {
  quality: { base: /^0\.12mm/, layer: 0.3, label: 'Max. Qualität', set: {
    wall_loops: '3', wall_sequence: 'inner-outer-inner wall', seam_position: 'aligned_back', seam_slope_type: 'external',
    reduce_crossing_wall: '1', only_one_wall_top: '1', top_surface_pattern: 'monotonic', top_shell_layers: '7',
    bottom_shell_layers: '4', outer_wall_speed: '100', sparse_infill_pattern: 'gyroid', sparse_infill_density: '15%' },
    cc: { outer_wall_speed: '60', inner_wall_speed: '100', sparse_infill_speed: '120', internal_solid_infill_speed: '120',
      top_surface_speed: '60', gap_infill_speed: '60', bridge_speed: '40', initial_layer_speed: '30', travel_speed: '250',
      default_acceleration: '3000', outer_wall_acceleration: '2000', inner_wall_acceleration: '3000',
      top_surface_acceleration: '1500', travel_acceleration: '5000' },
    info: '0,12 mm Schicht, 3 Wände Innen/Außen/Innen, Naht hinten + Schrägnaht, langsame Außenwand, feinere Schichten an Rundungen' },
  speed: { base: /^0\.28mm/, layer: 0.7, label: 'Max. Speed', set: {
    wall_loops: '2', sparse_infill_pattern: 'grid', sparse_infill_density: '10%', top_shell_layers: '3', bottom_shell_layers: '3' },
    cc: { outer_wall_speed: '120', inner_wall_speed: '150', sparse_infill_speed: '180', internal_solid_infill_speed: '150',
      top_surface_speed: '100', gap_infill_speed: '100', bridge_speed: '40', initial_layer_speed: '35', travel_speed: '300',
      default_acceleration: '5000', outer_wall_acceleration: '3000', inner_wall_acceleration: '5000',
      top_surface_acceleration: '2000', travel_acceleration: '8000' },
    info: '0,28 mm Schicht, 2 Wände, 10 % Gitter-Füllung, Tempo mit Reserve gegen Unterextrusion' },
  strong: { base: /^0\.20mm Strength/, layer: 0.5, label: 'Stabil', set: {
    // Kubisch statt Gyroid: Gyroid braucht in Orca 2.5.3 bei großen Teilen über 10 GB Arbeitsspeicher
    wall_loops: '5', sparse_infill_pattern: 'cubic', sparse_infill_density: '40%', top_shell_layers: '6', bottom_shell_layers: '5' },
    cc: { outer_wall_speed: '80', inner_wall_speed: '120', sparse_infill_speed: '150', internal_solid_infill_speed: '120',
      top_surface_speed: '80', gap_infill_speed: '80', bridge_speed: '40', initial_layer_speed: '30', travel_speed: '250',
      default_acceleration: '3000', outer_wall_acceleration: '2000', inner_wall_acceleration: '3000',
      top_surface_acceleration: '1500', travel_acceleration: '5000' },
    info: '0,20 mm Schicht, 5 Wände, zu 40 % gefüllt' },
};

/** Basisprofil (Systemprofil der passenden Schichthöhe) einer Vorlage für den gewählten Drucker. */
export function quickBaseName(mode) {
  if (!QUICK[mode]) return S.state.process;
  const sys = S.presets.process.filter(p => p.system), hits = sys.filter(p => QUICK[mode].base.test(p.name));
  // Hersteller geben oft auch Profile der 0,4-mm-Düse für andere Düsen frei: Das Profil der eigenen Düse geht vor,
  // sonst das mit der passendsten Schichthöhe (0,2-mm-Düse kann keine 0,28-mm-Schicht)
  const nozzle = n => parseFloat(/(\d+(?:\.\d+)?)\s*(?:mm\s*)?nozzle/i.exec(n || '')?.[1]), own = nozzle(S.state.machine);
  const mine = own ? sys.filter(p => nozzle(p.name) === own) : [];
  let hit = hits.find(p => mine.includes(p));
  if (!hit && own && own !== 0.4) {
    const lh = p => parseFloat(p.name), goal = own * QUICK[mode].layer;
    hit = mine.filter(p => lh(p) <= own * 0.8).sort((a, b) => Math.abs(lh(a) - goal) - Math.abs(lh(b) - goal))[0];
    if (!hit && hits[0] && lh(hits[0]) > own * 0.8) return S.state.process;
  }
  hit ||= hits[0];
  return hit ? hit.name : S.state.process;
}

/** Eigene Werte des Nutzers für diese Vorlage am aktuellen Druckerprofil ({} = Standard). */
export function quickCustom(mode, machine = S.state.machine) {
  return { ...(((S.state.quick_custom || {})[machine] || {})[mode] || {}) };
}

/** Elegoo Centauri Carbon (alle Düsen): Orca-Profile fahren dort 160–250 mm/s bei 10000 mm/s² – mit Canvas zu schnell. */
export const isCC = (machine = S.state.machine) => /centauri carbon|elegoo cc\b/i.test(machine || '');

/** Vorlage (beim CC mit gebremsten Geschwindigkeiten) + eigene Anpassungen (eigene gewinnen). */
export const quickSet = (mode, machine = S.state.machine) => ({ ...(QUICK[mode]?.set || {}), ...(isCC(machine) ? QUICK[mode]?.cc || {} : {}) });
export const quickValues = mode => ({ ...quickSet(mode), ...quickCustom(mode) });

export async function saveQuickCustom(mode, values, machine = S.state.machine) {
  const all = JSON.parse(JSON.stringify(S.state.quick_custom || {}));
  const m = all[machine] || {};
  if (values && Object.keys(values).length) m[mode] = values; else delete m[mode];
  if (Object.keys(m).length) all[machine] = m; else delete all[machine];
  await saveState({ quick_custom: all });
}

// ---------------------------------------------------------------- Auswahl in „Vorbereiten“ → Werte fürs Slicen
const SUPPORTS = {
  off: { enable_support: '0' },
  tree: { enable_support: '1', support_type: 'tree(auto)', support_on_build_plate_only: '0' },
  tree_plate: { enable_support: '1', support_type: 'tree(auto)', support_on_build_plate_only: '1' },
};
const BRIM = {
  off: { brim_type: 'no_brim' }, auto: { brim_type: 'auto_brim' },
  outer: { brim_type: 'outer_only', brim_width: '5' }, ears: { brim_type: 'brim_ears' },
};

// Versteckte Naht für jeden Slice: hinten in einer Linie, an Rundungen schräg auslaufend (Scarf) statt als Wulst.
// Viele Herstellerprofile lassen die Länge auf 0, dann wirkt die Schrägnaht nicht. An scharfen Ecken bleibt die normale Naht (dort sieht man sie kaum).
const SEAM = { seam_position: 'aligned_back', seam_slope_type: 'external', seam_slope_conditional: '1', seam_slope_min_length: '20',
  seam_slope_steps: '10', seam_slope_inner_walls: '0', scarf_joint_speed: '100' };
/** Gilt unter Schnellwahl und eigenen Änderungen. Ein eigenes Profil mit eingestellter Naht bleibt, wie es ist. */
export function seamOverrides() {
  const own = S.presets?.process?.find(p => p.name === quickBase());
  return S.state.hide_seam === false || own?.seam ? {} : { ...SEAM };
}

// „Farbabfall sparen“ (Mehrfarbdruck): Spülmaterial landet in Füllung und Teil statt im Abfall. Damit es nicht durchscheint:
// mindestens 3 Wände und 1 mm dicke Ober-/Unterseite (Mindestdicke in mm, gilt für jede Schichthöhe). Höhere Wandzahl der Vorlage bleibt.
export function wasteOverrides(mode) {
  const walls = parseInt(quickValues(mode).wall_loops, 10);
  return { flush_into_infill: '1', flush_into_objects: '1', wall_loops: String(walls > 3 ? walls : 3), top_shell_thickness: '1', bottom_shell_thickness: '1' };
}

export function quickState() { return { mode: 'profile', supports: 'profile', brim: 'profile', ironing: false, waste: false, ...(S.state.quick || {}) }; }

export function quickBase() {
  const q = quickState();
  if (q.mode === 'profile' || !QUICK[q.mode]) return S.state.process;
  return quickBaseName(q.mode);
}

export function quickOverrides() {
  const q = quickState();
  return { ...quickValues(q.mode), ...(q.waste ? wasteOverrides(q.mode) : {}), ...(SUPPORTS[q.supports] || {}), ...(BRIM[q.brim] || {}),
    ...(q.ironing ? { ironing_type: 'topmost' } : {}) };
}
