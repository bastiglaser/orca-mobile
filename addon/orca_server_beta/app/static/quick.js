// Schnellvorlagen (Max. Qualität / Max. Speed / Stabil) und eigene Anpassungen je Druckerprofil
import { S, saveState } from './core.js';

// Basis sind die abgestimmten Profile derselben Düse, darauf kommen bewährte Anpassungen.
// Diese Standardwerte bleiben fest; eigene Anpassungen liegen in state.quick_custom[Druckerprofil][Vorlage].
export const QUICK = {
  quality: { base: /^0\.12mm/, label: 'Max. Qualität', set: {
    wall_loops: '3', wall_sequence: 'inner-outer-inner wall', seam_position: 'aligned_back', seam_slope_type: 'external',
    reduce_crossing_wall: '1', only_one_wall_top: '1', top_surface_pattern: 'monotonic', top_shell_layers: '7',
    bottom_shell_layers: '4', outer_wall_speed: '100', sparse_infill_pattern: 'gyroid', sparse_infill_density: '15%' },
    info: '0,12 mm Schicht, 3 Wände Innen/Außen/Innen, Naht hinten + Schrägnaht, langsame Außenwand' },
  speed: { base: /^0\.28mm/, label: 'Max. Speed', set: {
    wall_loops: '2', sparse_infill_pattern: 'grid', sparse_infill_density: '10%', top_shell_layers: '3', bottom_shell_layers: '3' },
    info: '0,28 mm Schicht, 2 Wände, 10 % Gitter-Füllung' },
  strong: { base: /^0\.20mm Strength/, label: 'Stabil', set: {
    // Kubisch statt Gyroid: Gyroid braucht in Orca 2.5.3 bei großen Teilen über 10 GB Arbeitsspeicher
    wall_loops: '5', sparse_infill_pattern: 'cubic', sparse_infill_density: '40%', top_shell_layers: '6', bottom_shell_layers: '5' },
    info: '0,20 mm Schicht, 5 Wände, 40 % Kubisch' },
};

/** Basisprofil (Systemprofil der passenden Schichthöhe) einer Vorlage für den gewählten Drucker. */
export function quickBaseName(mode) {
  if (!QUICK[mode]) return S.state.process;
  const hit = S.presets.process.find(p => p.system && QUICK[mode].base.test(p.name));
  return hit ? hit.name : S.state.process;
}

/** Eigene Werte des Nutzers für diese Vorlage am aktuellen Druckerprofil ({} = Standard). */
export function quickCustom(mode, machine = S.state.machine) {
  return { ...(((S.state.quick_custom || {})[machine] || {})[mode] || {}) };
}

/** Vorlage + eigene Anpassungen (eigene gewinnen). */
export const quickValues = mode => ({ ...(QUICK[mode]?.set || {}), ...quickCustom(mode) });

export async function saveQuickCustom(mode, values, machine = S.state.machine) {
  const all = JSON.parse(JSON.stringify(S.state.quick_custom || {}));
  const m = all[machine] || {};
  if (values && Object.keys(values).length) m[mode] = values; else delete m[mode];
  if (Object.keys(m).length) all[machine] = m; else delete all[machine];
  await saveState({ quick_custom: all });
}
