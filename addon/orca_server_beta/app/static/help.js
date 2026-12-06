// Hilfe-Kacheln: „Ich möchte … / Ich habe das Problem …“ → welche Einstellung in welche Richtung.
// Jede Zeile kann direkt die passenden Orca-Einstellungen öffnen (gefiltert).
import { $ } from './core.js';

const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

// set: [Profiltyp, Schlüssel …]  – Profiltyp: process | filament | machine
export const TIPS = [
  {
    icon: '✨', title: 'Schönere Oberfläche', sub: 'feinere Schichten, saubere Außenwand',
    quick: 'Schnellwahl „Max. Qualität“ (+ „Glätten“) erledigt das Wichtigste mit einem Tipp.',
    steps: [
      { t: 'Schichthöhe kleiner: 0,12–0,16 mm (Standard 0,20)', set: ['process', 'layer_height'] },
      { t: 'Außenwand langsamer: ca. 60–70 % der Standard-Geschwindigkeit', set: ['process', 'outer_wall_speed', 'top_surface_speed'] },
      { t: 'Oberseite glätten (Ironing) für glatte Deckflächen', set: ['process', 'ironing_type', 'ironing_flow', 'ironing_spacing'] },
      { t: 'Deckflächen-Muster „Monoton (Linie)“, „Präzise Wand“ an', set: ['process', 'top_surface_pattern', 'precise_outer_wall'] },
    ],
  },
  {
    icon: '💪', title: 'Stabiler / belastbarer', sub: 'für Halter, Clips, Funktionsteile',
    quick: 'Schnellwahl „Stabil“ setzt Wände, Füllung und Deckschichten passend.',
    steps: [
      { t: 'Mehr Wände: 3–5 (bringt mehr als mehr Füllung)', set: ['process', 'wall_loops'] },
      { t: 'Füllung 25–40 %, Muster „Kubisch“ (Gyroid braucht bei großen Teilen sehr viel Arbeitsspeicher)', set: ['process', 'sparse_infill_density', 'sparse_infill_pattern'] },
      { t: 'Deck-/Bodenschichten 5–6', set: ['process', 'top_shell_layers', 'bottom_shell_layers'] },
      { t: 'Düse 5–10 °C wärmer → Schichten verbinden sich besser', set: ['filament', 'nozzle_temperature'] },
      { t: 'Teil so legen, dass die Kraft nicht zwischen den Schichten zieht (Schichten reißen am leichtesten auseinander)' },
    ],
  },
  {
    icon: '⚡', title: 'Schneller drucken', sub: 'Entwürfe, Prototypen',
    quick: 'Schnellwahl „Max. Speed“ (0,28 mm) ist der schnellste Weg.',
    steps: [
      { t: 'Dickere Schichten: 0,24–0,28 mm (bei 0,4-mm-Düse)', set: ['process', 'layer_height'] },
      { t: 'Weniger Füllung: 10–15 %, Wände: 2', set: ['process', 'sparse_infill_density', 'wall_loops'] },
      { t: 'Geschwindigkeiten erhöhen – die Grenze setzt der Volumenstrom des Filaments', set: ['process', 'inner_wall_speed', 'sparse_infill_speed', 'travel_speed'] },
      { t: 'Max. Volumenstrom per Kalibrierung „Max. Fluss“ ermitteln und eintragen', set: ['filament', 'filament_max_volumetric_speed'], calib: true },
    ],
  },
  {
    icon: '🪶', title: 'Weniger Material', sub: 'leichter, günstiger',
    steps: [
      { t: 'Füllung 5–15 %, Muster „Blitz“ (nur Deko) oder „Adaptiv kubisch“', set: ['process', 'sparse_infill_density', 'sparse_infill_pattern'] },
      { t: 'Wände 2, Deckschichten 3–4', set: ['process', 'wall_loops', 'top_shell_layers'] },
      { t: 'Baum-Stützen statt normaler Stützen, ggf. „Nur auf der Platte“', set: ['process', 'support_type', 'support_on_build_plate_only'] },
    ],
  },
  {
    icon: '🧲', title: 'Haftet nicht / Ecken heben ab', sub: 'Warping, löst sich von der Platte',
    quick: 'Schnellwahl Rand „Mausohren“ oder „Außen 5 mm“ hilft oft schon.',
    steps: [
      { t: 'Platte mit Spülmittel/warmem Wasser reinigen – Fingerfett ist die häufigste Ursache' },
      { t: 'Rand (Brim) 5–8 mm', set: ['process', 'brim_type', 'brim_width'] },
      { t: 'Erste Schicht langsamer (20–40 mm/s) und etwas dicker (0,25 mm)', set: ['process', 'initial_layer_speed', 'initial_layer_print_height'] },
      { t: 'Betttemperatur erste Schicht +5 °C, Lüfter in den ersten 2–3 Schichten aus', set: ['filament', 'textured_plate_temp_initial_layer', 'hot_plate_temp_initial_layer', 'close_fan_the_first_x_layers'] },
      { t: 'Elefantenfuß-Ausgleich, falls die unterste Schicht übersteht', set: ['process', 'elefant_foot_compensation'] },
    ],
  },
  {
    icon: '🕸️', title: 'Fäden zwischen Teilen', sub: 'Stringing',
    steps: [
      { t: 'Filament trocknen – feuchtes Filament zieht immer Fäden (besonders PETG, TPU)' },
      { t: 'Düse 5–10 °C kühler', set: ['filament', 'nozzle_temperature'] },
      { t: 'Rückzug per Kalibrierung „Rückzug“ ermitteln', set: ['filament', 'filament_retraction_length', 'filament_retraction_speed'], calib: true },
      { t: 'Schnellere Leerfahrten, Rückzug nur bei Bedarf', set: ['process', 'travel_speed', 'reduce_infill_retraction'] },
    ],
  },
  {
    icon: '🌉', title: 'Überhänge hängen durch', sub: 'Unterseiten unsauber, Brücken durchgesackt',
    quick: 'Schnellwahl Stützen „Baum, nur auf Platte“ ist meist die beste Wahl.',
    steps: [
      { t: 'Stützen an, Typ „Baum (auto)“; Grenzwinkel ca. 30–45°', set: ['process', 'enable_support', 'support_type', 'support_threshold_angle'] },
      { t: 'Langsamer an Überhängen, Überhang-Wände erkennen', set: ['process', 'enable_overhang_speed', 'detect_overhang_wall', 'bridge_speed'] },
      { t: 'Mehr Kühlung an Überhängen (Lüfter 100 %)', set: ['filament', 'overhang_fan_speed', 'fan_max_speed'] },
      { t: 'Stützen nur an bestimmten Stellen: im Objekt „Malen → Stützen“' },
    ],
  },
  {
    icon: '🧩', title: 'Stützen gehen schwer ab', sub: 'kleben fest, Oberfläche darunter rau',
    steps: [
      { t: 'Abstand oben (Z) auf 0,2–0,25 mm erhöhen', set: ['process', 'support_top_z_distance'] },
      { t: 'Abstand seitlich (XY) 0,5–0,8 mm', set: ['process', 'support_object_xy_distance'] },
      { t: 'Kontaktschichten oben 2–3, Abstand 0,2–0,5 mm', set: ['process', 'support_interface_top_layers', 'support_interface_spacing'] },
      { t: 'Baum-Stützen lösen sich meist leichter als normale', set: ['process', 'support_type'] },
    ],
  },
  {
    icon: '🕳️', title: 'Löcher/Rillen in der Oberseite', sub: 'Deckfläche nicht geschlossen',
    steps: [
      { t: 'Mehr Deckschichten (5–6) oder Mindest-Deckstärke 1 mm', set: ['process', 'top_shell_layers', 'top_shell_thickness'] },
      { t: 'Füllung etwas höher (≥ 15 %) – trägt die Deckfläche', set: ['process', 'sparse_infill_density'] },
      { t: 'Fluss per Kalibrierung „Fluss“ einstellen', set: ['filament', 'filament_flow_ratio'], calib: true },
    ],
  },
  {
    icon: '📏', title: 'Maße passen nicht', sub: 'Löcher zu klein, Teile zu groß',
    steps: [
      { t: 'Löcher zu klein: Loch-Ausgleich +0,05 bis +0,15 mm', set: ['process', 'xy_hole_compensation'] },
      { t: 'Außenmaß zu groß: Kontur-Ausgleich −0,05 bis −0,1 mm', set: ['process', 'xy_contour_compensation'] },
      { t: 'Unterste Schicht breiter (Elefantenfuß): Ausgleich 0,1–0,2 mm', set: ['process', 'elefant_foot_compensation'] },
      { t: 'Zuerst Fluss kalibrieren – zu viel Fluss macht alles größer', set: ['filament', 'filament_flow_ratio'], calib: true },
    ],
  },
  {
    icon: '🧵', title: 'Naht sichtbar', sub: 'Pickel/Linie an der Außenwand',
    steps: [
      { t: 'Nahtposition „Ausgerichtet“ oder „Hinten“ – bei runden Teilen „Zufällig“', set: ['process', 'seam_position'] },
      { t: 'Nahtlücke 10–15 %, Wischen an der Schleife', set: ['process', 'seam_gap', 'wipe_on_loops'] },
      { t: 'Genau festlegen: im Objekt „Malen → Naht“' },
    ],
  },
  {
    icon: '🎨', title: 'Mehrfarbig: weniger Abfall', sub: 'Spülmenge und Reinigungsturm',
    steps: [
      { t: 'In „Vorbereiten“ den Spülfaktor senken (z. B. 0,7) – bei Farbresten wieder erhöhen' },
      { t: 'In Füllung bzw. ins Objekt spülen statt nur in den Turm', set: ['process', 'flush_into_infill', 'flush_into_objects'] },
      { t: 'Reinigungsturm schmaler', set: ['process', 'enable_prime_tower', 'prime_tower_width'] },
      { t: 'Helle Farben vor dunklen auf Filament 1 legen – von dunkel nach hell braucht am meisten Spülung' },
    ],
  },
  {
    icon: '🏺', title: 'Vase / Lampenschirm', sub: 'eine einzige Wand, spiralförmig',
    steps: [
      { t: 'Spiralvase einschalten (Füllung und Deckel entfallen automatisch)', set: ['process', 'spiral_mode'] },
      { t: 'Für stabilere Wand: Linienbreite bzw. Düse größer statt mehrerer Wände' },
    ],
  },
];

const TYPE_DE = { process: 'Prozess', filament: 'Filament', machine: 'Drucker' };

export function renderHelp(onOpen, onCalib) {
  const box = $('#help-list');
  box.innerHTML = TIPS.map((tp, i) => `
    <details class="tip"><summary><span class="tip-ic">${tp.icon}</span><span><b>${esc(tp.title)}</b><small>${esc(tp.sub)}</small></span></summary>
      ${tp.quick ? `<div class="note small">⚡ ${esc(tp.quick)}</div>` : ''}
      <ul>${tp.steps.map((s, k) => `<li><span>${esc(s.t)}</span>${s.set
        ? `<button class="ghost small-btn" data-tip="${i}" data-step="${k}">${TYPE_DE[s.set[0]]} ›</button>` : ''}${s.calib
        ? '<button class="ghost small-btn" data-tipcalib="1">Test ›</button>' : ''}</li>`).join('')}</ul>
    </details>`).join('');
  box.querySelectorAll('[data-tip]').forEach(b => b.addEventListener('click', () => {
    const tp = TIPS[+b.dataset.tip], s = tp.steps[+b.dataset.step];
    onOpen(s.set[0], s.set.slice(1), `${tp.icon} ${tp.title}: ${s.t}`);
  }));
  box.querySelectorAll('[data-tipcalib]').forEach(b => b.addEventListener('click', onCalib));
}
