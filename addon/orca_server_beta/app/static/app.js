// Orca Mobile – Hauptlogik: Navigation, Profilauswahl, Slicen
import { $, $$, api, enc, S, on, emit, saveState, toast, dialog, reveal, keepFolds, initBack } from './core.js';
import * as plate from './plate.js';
import * as preview from './preview.js';
import * as device from './device.js';
import * as energy from './energy.js';
import * as humidity from './humidity.js';
import { initSpools, spoolAction } from './spools.js';
import { initToday, todayAction } from './today.js';
import * as settings from './settings.js';
import * as jobs from './jobs.js';
import * as psetup from './printersetup.js';
import { renderHelp } from './help.js';
import { matchPreset } from './filmatch.js';
import { openNas, bindNas, saveToNas } from './nas.js';
import { bindOrcaProfiles, orcaProfilesAction } from './orcaprofiles.js';
import { initSettingsText, settingsTextAction, openSettingsText } from './settingstext.js';
import { initCad, openCad, editInCad, refreshCad } from './cadlink.js';
import { initSliceCard, render as renderSliceCard, clearProfileCache, sliceSummary, plainName } from './slicecard.js';
import { showError } from './sliceerror.js';
import { initChecks, checkTexts, cooldownFor, beforeSlice, solveAll } from './check.js';
import { QUICK, quickCustom, quickState, quickBase, quickOverrides, seamOverrides } from './quick.js';

// für automatische Tests (Belastungstest der Oberfläche)
window.__om = { plate, S };

async function boot() {
  try {
    [S.meta, S.state] = await Promise.all([api('meta'), api('state')]);
  } catch (e) {
    document.body.innerHTML = `<div class="sheet"><b>Server nicht erreichbar</b><p class="note err">${esc(e.message)}</p></div>`;
    return;
  }
  keepFolds();
  plate.initPlate();
  $('#zone-h').addEventListener('change', e => plate.setZoneHeight(e.target.value));
  preview.initPreview();
  settings.initSettings();
  device.initDevice();
  energy.initEnergy();
  initToday();
  initSpools();
  humidity.initHumidity();
  jobs.initJobs();
  bindUi();
  bindQuick();
  bindShapes();
  bindOrcaProfiles();
  // Einstellungen als Text: dieselbe Auswahl wie beim Slicen (Schnellwahl, ungespeicherte Änderungen)
  initSettingsText(() => ({
    machine: S.state.machine, process: quickBase(), filament: S.state.filament, filaments: slots().map(x => x.name), objects: plate.plateForSlicing(),
    bed_type: S.state.bed_type, quick: quickLabel(), quickMode: quickState().mode !== 'profile',
    overrides: { machine: S.edits.machine, filament: S.edits.filament,
      process: procOverrides() },
  }), () => { updateDirtyNote(); return document.querySelector('#view-settings.active') ? settings.loadPresetList() : null; });
  bindSliceName();
  fillBedTypes();
  await loadPresets(true);
  renderQuick();
  renderSlots();
  restoreEdits();
  jobs.applyReopenEdits();
  await plate.restorePlate(S.state.plate, S.state.plates, S.state.plate_active);
  plate.showPlate();
  $('#opt-leveling').checked = !!S.state.leveling;
  $('#opt-timelapse').checked = !!S.state.timelapse;
  $('#opt-first-layer').checked = S.state.first_layer !== false;
  $('#opt-done-photo').checked = S.state.done_photo !== false;
  preview.refreshJobs().catch(() => {});
  handleSharedFiles();
  initCad();
  if (!S.state.setup_done) psetup.startWizard(null, true);
}

// ---------------------------------------------------------------- Navigation
// „Gerät“ merkt sich die Rollposition. Wartet dort eine Frage (erste Schicht, Platte abräumen), geht es zu ihr.
function toNotice() {
  const el = ['#first-layer', '#dev-clear'].map(x => $(x)).find(e => !e.classList.contains('hidden'));
  if (el) $('#view-device').scrollTop = 0;
}
function showView(name) {
  $$('.view').forEach(v => v.classList.toggle('active', v.id === 'view-' + name));
  $$('#bottomnav button').forEach(b => b.classList.toggle('on', b.dataset.view === name));
  document.body.classList.toggle('side-settings', name === 'settings');  // PC: Einstellungen neben dem Modell (style.css)
  if (name === 'settings') settings.openSettings();
  if (name === 'device') { jobs.refreshQueue(); device.loadFiles(); device.camRestore(); toNotice(); }
  if (name === 'jobs') { jobs.refreshQueue(); jobs.loadStats(); if ($('#nav-badge').textContent === '!') $('#view-jobs').scrollTop = 0; }  // „!“ gilt der Meldung ganz oben
  window.dispatchEvent(new Event('resize'));
}

// Android-App aktualisiert sich über das Add-on: neue Version melden, mit einem Tipp installieren
async function checkAppUpdate() {
  const A = window.OrcaApp;
  let latest;
  try { latest = await api('app/latest'); } catch (_) { return; }
  const mine = A.versionCode ? A.versionCode() : 0;
  if (!latest.code || (mine && latest.code <= mine)) return;
  const key = 'om_app_update_asked';
  if (localStorage.getItem(key) === String(latest.code)) return;  // pro Version nur einmal fragen
  localStorage.setItem(key, String(latest.code));
  if (A.installUpdate) {
    if (await dialog(`Neue Version der Orca-Mobile-App verfügbar (${latest.name}). Jetzt laden? Danach oben auf die Benachrichtigung tippen und installieren.`, { okText: '⬇ Laden' }))
      A.installUpdate(new URL('api/app/apk', location.href).href);
  } else if (await dialog('Neue Orca-Mobile-App verfügbar. Diese Version muss ein letztes Mal von Hand installiert werden – danach aktualisiert sich die App selbst.', { okText: 'Herunterladen' })) {
    location.href = 'https://github.com/bastiglaser/orca-mobile/releases/tag/android-latest';
  }
}

function bindUi() {
  $$('#bottomnav button').forEach(b => b.addEventListener('click', () => showView(b.dataset.view)));
  if (window.OrcaApp) { // in der Android-App: Tippen aufs Logo = Server-Einstellungen
    $('.brand').title = 'Server-Adresse ändern';
    $('.brand').addEventListener('click', () => window.OrcaApp.openSetup());
    // Über HA/Nabu Casa läuft die Oberfläche unter einer Ingress-Adresse: der App sagen, wohin sie
    // geteilte Dateien hochladen soll
    if (window.OrcaApp.setBase) window.OrcaApp.setBase(location.origin + location.pathname.replace(/[^/]*$/, ''));
    checkAppUpdate();
  }
  if (localStorage.getItem('toolsCollapsed')) $('#tools-prep')?.classList.add('collapsed');
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-act]');
    if (!b) return;
    const a = b.dataset.act;
    if (a === 'add') { $('#modal-add').classList.remove('hidden'); refreshCad(); }
    else if (a === 'add-close') $('#modal-add').classList.add('hidden');
    else if (a === 'nas') { $('#modal-add').classList.add('hidden'); openNas(); }
    else if (a === 'nas-close') $('#modal-nas').classList.add('hidden');
    else if (a === 'gcode-nas') { const job = S.currentJob; if (!job) toast('Erst slicen', true); else saveToNas(S.currentGcode3mf ? '.gcode.3mf aufs NAS (Bambu)' : 'G-Code aufs NAS', (dir, overwrite) => api('nas/save', { method: 'POST', json: { dir, job, overwrite } })); }
    else if (a === 'add-file') { $('#modal-add').classList.add('hidden'); $('#file-input').click(); }
    else if (a === 'tools-toggle') { const c = $('#tools-prep').classList.toggle('collapsed'); localStorage.setItem('toolsCollapsed', c ? '1' : ''); }
    else if (a === 'arrange') plate.arrange();
    else if (a === 're-slice') { showView('prepare'); $('[data-act=slice]').click(); }
    else if (a === 'go-device') { showView('device'); $('#view-device').scrollTop = 0; }
    else if (a === 'go-notes') { showView('jobs'); reveal($('#opt-first-layer')).scrollIntoView({ block: 'center' }); }
    else if (a === 'zones') { $('#modal-add').classList.add('hidden'); plate.startZones(); }
    else if (a === 'zone-done') plate.stopZones();
    else if (a === 'zone-clear') plate.clearZones();
    else if (a === 'undo') plate.undo();
    else if (a === 'redo') plate.redo();
    else if (a === 'view-top') plate.setView('top');
    else if (a === 'view-iso') plate.setView('iso');
    else if (a === 'deselect') plate.select(null);
    else if (['rot-z', 'lay-flat', 'dup', 'del', 'cut', 'orient', 'mirror-x', 'mirror-y', 'mirror-z', 'scale-reset', 'split', 'boolean', 'simplify', 'repair'].includes(a)) plate.objectAction(a);
    else if (a === 'cad') { $('#modal-add').classList.add('hidden'); openCad(); }
    else if (a === 'cad-edit') editInCad();
    else if (a === 'shapes') { $('#modal-add').classList.add('hidden'); $('#modal-shapes').classList.remove('hidden'); }
    else if (a === 'shapes-close') $('#modal-shapes').classList.add('hidden');
    else if (a === 'projects') { $('#modal-add').classList.add('hidden'); openProjects(); }
    else if (a === 'projects-close') $('#modal-projects').classList.add('hidden');
    else if (a === 'proj-save') saveProject();
    else if (a === 'exp-3mf' || a === 'exp-stl') exportPlate(a === 'exp-3mf' ? '3mf' : 'stl');
    else if (a === 'range-add') plate.addRange();
    else if (a === 'mod-add') plate.addModifier();
    else if (a === 'shapes-add') addShape();
    else if (a === 'orient-all') plate.orientAll();
    else if (a === 'paint') { if ((S.state.slots || []).length < 2) toast('Tipp: Unter „Filamente“ weitere Filamente anlegen, um mehrere Farben zu malen.'); plate.startPaint(); }
    else if (a === 'paint-done') plate.stopPaint(true);
    else if (a === 'paint-cancel') plate.stopPaint(false);
    else if (a === 'paint-sub') plate.subdividePaintObj();
    else if (a === 'slice') slice();
    else if (a === 'slice-all') sliceAll();
    else if (a === 'slot-add') addSlot();
    else if (a === 'slot-printer') slotsFromPrinter();
    else if (a === 'calib') jobs.openCalib();
    else if (a === 'help') {
      renderHelp(async (t, keys, title) => { $('#modal-help').classList.add('hidden'); const p = settings.focusKeys(t, keys, title); showView('settings'); await p; },
        () => { $('#modal-help').classList.add('hidden'); jobs.openCalib(); });
      $('#modal-help').classList.remove('hidden');
    }
    else if (a === 'help-close') $('#modal-help').classList.add('hidden');
    else if (a === 'oprof' || a.startsWith('oprof-') || a.startsWith('cl-')) orcaProfilesAction(a, b);
    else if (a.startsWith('stx-')) settingsTextAction(a, b);
    else if (a === 'pv-ai' && S.currentJob) {
      orcaProfilesAction('oprof').then(() => {
        $('#cl-box').open = false; $('#stx-box').open = true; openSettingsText(S.currentJob);
        $('#stx-box').scrollIntoView({ block: 'start' });
      });
    }
    else if (a.startsWith('cal-')) jobs.calibAction(a);
    else if (a.startsWith('mc-') || a.startsWith('q-') || a.startsWith('sto-') || a.startsWith('sl-') || a.startsWith('st-')) jobs.jobsAction(a);
    else if (a === 'pv-del') deleteCurrentJob();
    else if (a === 'pv-ren' && S.currentJob) {
      jobs.renameJob(S.currentJob, $('#pv-name').textContent).then(ok => ok && preview.refreshJobs(S.currentJob));
    }
    else if (a === 'to-queue') preview.queueCurrent();
    else if (a === 'quick-edit') { showView('settings'); settings.editQuick(quickState().mode); }
    else if (a === 'edit-process') { showView('settings'); settings.openSettings('process'); }
    else if (a === 'edit-filament') { showView('settings'); settings.openSettings('filament'); }
    else if (a === 'pv-top') preview.view('top');
    else if (a === 'pv-iso') preview.view('iso');
    else if (a === 'print') preview.sendToPrinter(true);
    else if (a === 'upload-only') preview.sendToPrinter(false);
    else if (a === 'pr-switch') psetup.openSwitcher();
    else if (a === 'pr-add') psetup.startWizard();
    else if (a === 'pr-edit') { const p = psetup.activePrinter(); if (!p) psetup.startWizard(); else if (p.source === 'ha') toast('Dieser Drucker wird in der HA-Konfiguration des Add-ons verwaltet.', true); else psetup.startWizard(p); }
    else if (a.startsWith('en-')) energy.energyAction(a);
    else if (a.startsWith('hum-')) humidity.humidityAction(a, b);
    else if (a.startsWith('sp-')) spoolAction(a, b);
    else if (a.startsWith('today-')) todayAction(a);
    else if (a.startsWith('dev-') || a.startsWith('dm-') || a === 'cam' || a === 'cam-full' || a === 'jog' || a === 'jog-home' || a === 'jog-homez' || a.startsWith('heat-') || a === 'dry-go') device.deviceAction(a);
    else if (a.startsWith('set-')) settings.settingsAction(a);
  });
  $('#p-size').addEventListener('input', e => plate.setPaintSize(+e.target.value));
  $('#p-pressure').addEventListener('change', e => plate.setPenPressure(e.target.checked));
  $('#obj-vlh').addEventListener('change', e => plate.setVariableLayer(e.target.value));
  bindNas();
  $('#exp-target').addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; $('#exp-target').querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b)); });
  $('#file-input').addEventListener('change', async e => {
    await plate.uploadFiles([...e.target.files]);
    e.target.value = '';
  });
  $('#sel-machine').addEventListener('change', e => selectPreset('machine', e.target.value));
  $('#sel-process').addEventListener('change', e => selectPreset('process', e.target.value));
  $('#sel-filament').addEventListener('change', e => selectPreset('filament', e.target.value));
  $('#sel-bed').addEventListener('change', e => saveState({ bed_type: e.target.value }));
  on('select-preset', async ({ type, name, reload, stay }) => {
    if (reload) await loadPresets(false);
    await selectPreset(type, name);
    if (!stay) settings.openSettings(type);
  });
  on('profiles-changed', () => loadPresets(false));
  on('spool-color', async ({ slot, color }) => {
    const sl = slots();
    if (!sl[slot] || sl[slot].color === color) return;
    sl[slot].color = color;
    await saveState({ slots: sl });
    renderSlots();
  });
  // Zeile der Startkarte angetippt: zur passenden Stelle
  on('goto', to => {
    showView(to === 'jobs' ? 'jobs' : 'device');
    const box = { spools: '#spool-box', hum: '#hum-box' }[to];
    if (box) { $(box).open = true; $(box).scrollIntoView({ block: 'start' }); } else $(`#view-${to}`).scrollTop = 0;
  });
  on('show-job', async id => { await preview.refreshJobs(id); showView('preview'); });
  // „Nochmal drucken“: Slice öffnen, dann derselbe Weg wie „Drucken“ (Prüfung „Platte leer?“ inklusive)
  on('print-again', async id => {
    await preview.refreshJobs(id);
    showView('preview');
    if (S.currentJob === id) preview.sendToPrinter(true); else toast('Dieser Slice ist nicht mehr da', true);
  });
  on('jobs-changed', () => preview.refreshJobs().catch(() => {}));
  $('#flush-factor').addEventListener('change', e => saveState({ flush_factor: parseFloat(e.target.value) }));
  initBack();
  plate.setAutoLayer(() => quickState().mode === 'quality');
  initSliceCard({ slots, setSlot, flow: flowShare, fine: () => plate.objects.filter(o => o.plate === plate.plates.active && o.inside && plate.autoLayer(o)?.auto).map(o => o.name), cooldown: () => cooldownFor(slots()), setPart: (uid, k, v) => plate.setObjectSetting(plate.objects.find(o => String(o.uid) === uid)?.uid, k, v), quickValues: quickOverrides, seam: seamOverrides, quickOff: () => setQuick({ mode: 'profile', supports: 'profile', brim: 'profile', ironing: false, waste: false }), quickLabel, base: quickBase, objects: () => plate.plateForSlicing() });
  initChecks({ setSlot, flow: flowShare, parts: () => plate.partInfo(), collisions: () => plate.collisions(), orient: plate.orientParts, measure: plate.measure, canLay: plate.canLay, meshCheck: plate.meshCheck, repairPart: plate.repairPart, repaired: plate.repaired, setExtruder: plate.setExtruder, lying: plate.lyingHeight, freeLay: plate.freeLay, base: quickBase, overrides: procOverrides, slots, setQuick, setPart: plate.setObjectSetting,
    shrink: plate.shrinkToFit, center: plate.centerPart, place: plate.placeAway, canPlace: plate.canPlace, resetScale: plate.resetScale, bed: plate.bedSize,
    arrange: () => {
      const here = () => plate.partInfo().length, n = here();
      plate.arrange();
      const moved = n - here();
      return moved > 0 ? `Platte war voll, ${moved === 1 ? '1 Teil liegt' : moved + ' Teile liegen'} jetzt auf Platte ${plate.plates.active + 2}` : null;
    } });
  on('slice-card', () => { keepEdits(); quickNote(quickParts); updateStale(); profileSum(); });
  $('#sel-bed').addEventListener('change', profileSum);
  on('job-shown', updateStale);
  on('add-printer', () => psetup.startWizard());
  on('edits-changed', () => { updateDirtyNote(); quickNote(quickParts); updateClearance(); });
  on('quick-changed', () => { renderQuick(); updateClearance(); });
  on('save-state', p => saveState(p));
}

/** Zugeklappt steht da, was gilt: Prozess, Platte, Drucker. */
function profileSum() {
  const n = plate.objects.filter(o => o.plate === plate.plates.active && ['1', 'true'].includes(String(o.settings?.enable_support))).length;
  $('#quick-supports option[value=profile]').textContent = n ? `An (${n === 1 ? '1 Teil' : n + ' Teile'})` : 'wie Profil';
  const b = $('#sel-bed').selectedOptions[0]?.textContent || '';
  const lh = S.edits.process.layer_height;
  $('#profiles-sum').textContent = [(quickBase() || '').replace(/ @.*/, ''), lh && `Schicht ${String(lh).replace('.', ',')} mm`, b, (S.state.machine || '').replace(/ nozzle$/, ' mm')].filter(Boolean).join(' · ');
  $('#orient-all').classList.toggle('hidden', plate.partInfo().length < 2);
}

// Eigene Änderungen überstehen das Neuladen der App (nur auf diesem Gerät), solange dieselben Profile gewählt sind
const EDITS = 'om_edits';
let editsReady = false;
function keepEdits() {
  if (!editsReady) return;
  const names = Object.fromEntries(Object.keys(S.edits).map(t => [t, S.state[t]]));
  try { localStorage.setItem(EDITS, JSON.stringify({ names, edits: S.edits, left, droppedIn })); } catch (_) { /* ohne Speicher: wie früher */ }
}
function restoreEdits() {
  try {
    const d = JSON.parse(localStorage.getItem(EDITS)) || {};
    for (const t of Object.keys(S.edits)) if (d.names?.[t] === S.state[t] && d.edits?.[t] && typeof d.edits[t] === 'object') S.edits[t] = d.edits[t];
    const maps = o => Object.fromEntries(Object.entries(o || {}).filter(([, v]) => v && typeof v === 'object' && !Array.isArray(v)));
    Object.assign(left, maps(d.left)); Object.assign(droppedIn, maps(d.droppedIn));
  } catch (_) { /* nichts gemerkt */ }
  editsReady = true;
  window.addEventListener('pagehide', keepEdits);
  if (Object.values(S.edits).some(e => Object.keys(e).length)) emit('edits-changed');
}

let quickParts = [];
function quickNote(parts) {
  quickParts = parts;
  const n = Object.values(S.edits).reduce((a, e) => a + Object.keys(e || {}).length, 0);
  $('#quick-note').textContent = parts.length ? [...parts, ...(n ? [n === 1 ? '1 eigene Änderung' : n + ' eigene Änderungen'] : [])].join(' · ') : n ? `Es gilt dein Profil mit ${n === 1 ? 'einer eigenen Änderung' : n + ' eigenen Änderungen'}.` : '';
}
function fillBedTypes() {
  const m = S.meta.options.curr_bed_type;
  $('#sel-bed').innerHTML = m.enum_values.map((v, i) => `<option value="${esc(v)}">${esc(m.enum_labels_de[i] || v)}</option>`).join('');
  $('#sel-bed').value = S.state.bed_type;
}

// ---------------------------------------------------------------- Profile
function fillSelect(sel, list, value) {
  const usr = list.filter(p => !p.system), sys = list.filter(p => p.system);
  sel.innerHTML = (usr.length ? `<optgroup label="Eigene">${usr.map(p => `<option>${esc(p.name)}</option>`).join('')}</optgroup>` : '') +
    `<optgroup label="System">${sys.map(p => `<option>${esc(p.name)}</option>`).join('')}</optgroup>`;
  sel.value = value;
}

async function loadPresets(first) {
  clearProfileCache();
  S.presets.machine = await api('presets/machine');
  if (!S.presets.machine.some(p => p.name === S.state.machine)) S.state.machine = S.presets.machine[0]?.name;
  await loadDependent(first);
}

async function loadDependent(changed = false) {   // changed: der Bediener hat gerade den Drucker gewechselt
  const mach = S.state.machine;
  const md = await api(`presets/machine/${enc(mach)}`);
  S.machineValues = md.values;
  plate.setMachine({ ...md.values, ...S.edits.machine });
  S.presets.process = await api(`presets/process?machine=${enc(mach)}`);
  S.presets.filament = await api(`presets/filament?machine=${enc(mach)}`);
  const patch = {};
  const plain = n => String(n).split('@')[0].trim();
  // Manche Hersteller geben Profile einer anderen Düse frei: Beim Wechsel eins für die eigene Düse nehmen, möglichst gleicher Art
  const dia = n => parseFloat(/([\d.]+) nozzle/.exec(n)?.[1]), nd = parseFloat([].concat(md.values.nozzle_diameter)[0]), sysProc = S.presets.process.find(p => p.name === S.state.process)?.system;
  if (changed && sysProc && dia(S.state.process) && dia(S.state.process) !== nd) {
    const own = S.presets.process.filter(p => dia(p.name) === nd), kind = plain(S.state.process).replace(/^[\d.]+mm /, '');
    const to = own.find(p => plain(p.name).replace(/^[\d.]+mm /, '') === kind) || own.find(p => p.name === md.values.default_print_profile) || own[0];
    if (to) { patch.process = to.name; toast(`Andere Düse: Es gilt „${plain(to.name)}“.`); }
  }
  if (!patch.process && !S.presets.process.some(p => p.name === S.state.process)) {   // gleichnamiges Profil des neuen Druckers, sonst dessen Standard
    const kind = n => plain(n).replace(/^[\d.]+mm /, ''), own = S.presets.process.filter(p => !dia(p.name) || dia(p.name) === nd);
    patch.process = own.find(p => plain(p.name) === plain(S.state.process))?.name || own.find(p => kind(p.name) === kind(S.state.process))?.name || S.presets.process.find(p => p.name === md.values.default_print_profile)?.name || S.presets.process[0]?.name || '';
    if (S.state.process && patch.process && plain(patch.process) !== plain(S.state.process)) toast(`Für diesen Drucker gibt es kein „${plain(S.state.process)}“. Es gilt „${plain(patch.process)}“.`);
  }
  if (!S.presets.filament.some(p => p.name === S.state.filament)) {
    const df = [].concat(md.values.default_filament_profile || [])[0];
    patch.filament = S.presets.filament.find(p => p.name === df)?.name || S.presets.filament[0]?.name || '';
  }
  // Anderer Drucker: Jedes Filament bekommt sein Gegenstück dort, sonst würde mit dem Profil des alten Druckers gesliced
  const known = n => S.presets.filament.some(p => p.name === n), old = S.state.slots || [];
  if (S.presets.filament.length && old.some(x => !known(x.name))) {
    const twin = n => (known(n) ? n : S.presets.filament.find(p => plain(p.name) === plain(n))?.name);
    if (patch.filament) patch.filament = twin(S.state.filament) || patch.filament;
    const main = patch.filament || S.state.filament;
    patch.slots = old.map((x, i) => { const n = i ? twin(x.name) || main : main; if (n === x.name) return x;
      if (i && x.set) left['filament' + x.name] = x.set;   // eigene Werte bleiben beim Profil und gelten beim Zurückwechseln wieder
      const set = i && n !== main && (left['filament' + n] || (twin(x.name) && x.set)); return { color: x.color, name: n, ...(set ? { set: { ...set } } : {}) }; });
    const lost = old.filter((x, i) => i && !twin(x.name)).map(x => plain(x.name));
    if (lost.length) toast(`Für diesen Drucker gibt es kein Profil „${lost[0]}“. Es gilt „${plain(main)}“.`, true);
  }
  if (changed && patch.process) {   // eigene Werte wandern mit; was der andere Drucker schon so hat, gilt beim Zurückwechseln wieder
    if (Object.keys(S.edits.process).length) left['process' + S.state.process] = { ...S.edits.process };
    S.edits.process = { ...left['process' + patch.process], ...S.edits.process };
  }
  if (Object.keys(patch).length) await saveState(patch);
  fillSelect($('#sel-machine'), S.presets.machine, S.state.machine);
  fillSelect($('#sel-process'), S.presets.process, S.state.process);
  fillSelect($('#sel-filament'), S.presets.filament, S.state.filament);
  updateDirtyNote();
  updateClearance();
  if ($('#quick-note')) renderQuick();
  if ($('#slots')) renderSlots();
}

// ---------------------------------------------------------------- Filament-Slots (Canvas: bis 4 Farben)
const DEFAULT_COLORS = ['#00a896', '#f0a020', '#e8e8e8', '#202020'];

function slots() {
  const sl = (S.state.slots && S.state.slots.length) ? S.state.slots.map(x => ({ ...x })) : [{ name: S.state.filament, color: DEFAULT_COLORS[0] }];
  if (sl[0].name !== S.state.filament && S.state.filament) sl[0].name = S.state.filament;
  return sl;
}

/** Wert nur für ein weiteres Filament (2–4) setzen, null = wieder der Profilwert. Wird mit der Platte gemerkt. */
async function setSlot(i, k, v) {
  const sl = slots(), set = { ...(sl[i].set || {}) };
  if (v === null) delete set[k]; else set[k] = v;
  sl[i].set = set;
  await saveState({ slots: sl });
  emit('edits-changed');
}

function renderSlots() {
  const sl = slots();
  const box = $('#slots');
  box.innerHTML = '';
  sl.forEach((x, i) => {
    const el = document.createElement('div');
    el.className = 'slot';
    el.innerHTML = `<span class="num">${i + 1}</span><input type="color" value="${esc(x.color || DEFAULT_COLORS[i % 4])}"><select></select>` +
      (x.empty ? '<span title="Dieser Kopf ist am Drucker leer">⚠ leer</span>' : '') +
      (i > 0 ? '<button class="ghost danger">✕</button>' : '');
    const sel = el.querySelector('select');
    const usr = S.presets.filament.filter(p => !p.system), sys = S.presets.filament.filter(p => p.system);
    sel.innerHTML = (usr.length ? `<optgroup label="Eigene">${usr.map(p => `<option>${esc(p.name)}</option>`).join('')}</optgroup>` : '') +
      `<optgroup label="System">${sys.map(p => `<option>${esc(p.name)}</option>`).join('')}</optgroup>`;
    sel.value = x.name;
    sel.addEventListener('change', async () => {
      if (i === 0) return selectPreset('filament', sel.value);
      const s2 = slots(); s2[i].name = sel.value; delete s2[i].set; delete s2[i].empty;
      if (i && sel.value !== S.state.filament && left['filament' + sel.value]) s2[i].set = { ...left['filament' + sel.value] };   // eigene Werte zu diesem Filament gelten auch hier
      await saveState({ slots: s2 }); renderSlots();
    });
    el.querySelector('input').addEventListener('change', async e => {
      const s2 = slots(); s2[i].color = e.target.value; delete s2[i].empty; await saveState({ slots: s2 }); renderSlots();
    });
    const rm = el.querySelector('button');
    if (rm) rm.addEventListener('click', async () => { const s2 = slots(); s2.splice(i, 1); await saveState({ slots: s2 }); renderSlots(); });
    box.append(el);
  });
  $('#add-slot-btn');
  document.querySelector('[data-act=slot-add]').classList.toggle('hidden', sl.length >= 4);
  const mm = /elegoo centauri/i.test(S.state.machine || '') ? 'Canvas' : /bambu/i.test(S.state.machine || '') ? 'AMS' : /prusa/i.test(S.state.machine || '') ? 'MMU' : 'Mehrfarbig';
  $('#slots-hint').textContent = sl.length > 1 ? `· ${sl.length} Farben – ${mm}` : '';
  $('#flush-row').classList.toggle('hidden', sl.length < 2);
  $('#flush-factor').value = String(S.state.flush_factor || 1);
  plate.setSlots(sl.map(x => x.color || '#00a896'));
  renderSliceCard();
}

// Eingelegte Filamente vom Drucker übernehmen (Klipper: Snapmaker U1, Happy Hare, AFC, Spoolman; Elegoo Canvas; Bambu AMS).
// Nur auf Knopfdruck, damit nichts ungefragt umgestellt wird. Kopf k bleibt Filament k (T0 = 1 …).
async function slotsFromPrinter() {
  let r;
  try { r = await api('printer/filaments'); } catch (e) { return toast(e.message, true); }
  const got = (r.slots || []).filter(x => x.type && x.index < 4);
  if (!got.length) return toast('Der Drucker meldet keine eingelegten Filamente.', true);
  const old = slots(), names = S.presets.filament.map(p => p.name);
  const n = Math.max(...got.map(x => x.index)) + 1;
  const sl = [], miss = [], empty = [];
  for (let i = 0; i < n; i++) {
    const g = got.find(x => x.index === i);
    const keep = old[i] || { name: old[0].name, color: DEFAULT_COLORS[i % 4] };
    if (!g) { sl.push({ ...keep, color: '#808080', empty: true }); empty.push(i + 1); continue; }
    const name = matchPreset(g, names);
    if (!name) miss.push(`${i + 1}: ${[g.vendor, g.type, g.sub].filter(Boolean).join(' ')}`);
    sl.push({ name: name || keep.name, color: g.color || keep.color });   // ohne empty-Marke
  }
  if (sl[0].name !== S.state.filament) { S.edits.filament = {}; await saveState({ filament: sl[0].name }); }
  await saveState({ slots: sl });
  fillSelect($('#sel-filament'), S.presets.filament, S.state.filament);
  updateDirtyNote();
  renderSlots();
  const lines = got.map(g => `Filament ${g.index + 1}: ${[g.vendor, g.type, g.sub].filter(Boolean).join(' ')}${g.remaining_g != null ? ` (noch ${g.remaining_g} g)` : ''}` +
    (sl[g.index] && matchPreset(g, names) ? ` → ${sl[g.index].name}` : ''));
  if (miss.length) lines.push(`Kein passendes Profil für ${miss.join(', ')} – bitte selbst wählen.`);
  const unit = /canvas|ams/i.test(r.source || '') ? 'Fach' : 'Kopf';
  if (empty.length) lines.push(`${unit} ${empty.join(', ')} ist leer – beim Malen nicht verwenden.`);
  dialog(`Vom Drucker übernommen (${r.source || 'Drucker'}):\n${lines.join('\n')}`);
}

async function addSlot() {
  const sl = slots();
  if (sl.length >= 4) return;
  sl.push({ name: S.state.filament, color: DEFAULT_COLORS[sl.length % 4] });
  await saveState({ slots: sl });
  renderSlots();
}

// Abstandsbereiche anzeigen, wenn im Prozess „Objekt für Objekt“ eingestellt ist
let procCache = { name: null, values: {} };
async function updateClearance() {
  try {
    const base = quickBase();
    if (procCache.name !== base && base) {
      procCache = { name: base, values: (await api(`presets/process/${enc(base)}`)).values };
    }
    const p = { ...procCache.values, ...procOverrides() };
    const m = { ...(S.machineValues || {}), ...S.edits.machine };
    const first = v => parseFloat(Array.isArray(v) ? v[0] : v);
    plate.setClearance({
      on: p.print_sequence === 'by object',
      r: first(m.extruder_clearance_radius) || 65,
      rod: first(m.extruder_clearance_height_to_rod) || 36,
      lid: first(m.extruder_clearance_height_to_lid) || 120,
      support: String(p.enable_support ?? '0'), supportType: String(p.support_type ?? ''),
    });
  } catch (_) { /* ignore */ }
}

const left = {};   // Profil → eigene Änderungen, die beim Wechsel zurückblieben
async function selectPreset(type, name) {
  if (!name) return;
  if (type === 'filament') {
    const sl = slots(), was = S.state.filament;
    sl[0] = { ...sl[0], name };
    // Liegt das bisherige Filament auch auf einem anderen Platz, gelten seine eigenen Werte dort weiter (und umgekehrt)
    for (const x of sl.slice(1)) {
      if (x.name === was && was !== name && Object.keys(S.edits.filament).length) x.set = { ...S.edits.filament };
      if (x.name === name) { if (x.set) left['filament' + name] = x.set; delete x.set; }
    }
    await saveState({ slots: sl });
  }
  if (S.state[type] !== name) {   // eigene Werte gehören zum Profil: beim Zurückwechseln gelten sie wieder
    const n = Object.keys(S.edits[type]).length, back = left[type + name];
    if (n) left[type + S.state[type]] = S.edits[type];
    S.edits[type] = back || {};
    if (back) toast(Object.keys(back).length === 1 ? 'Deine eigene Änderung zu diesem Profil gilt wieder' : `Deine ${Object.keys(back).length} eigenen Änderungen zu diesem Profil gelten wieder`);
    else if (n) toast(`${n === 1 ? 'Deine Änderung gehört' : `Deine ${n} Änderungen gehören`} zum vorigen Profil und ${n === 1 ? 'gilt' : 'gelten'} dort beim Zurückwechseln wieder`);
  }
  if (type !== 'filament') { S.dropped = null; droppedIn = {}; }
  await saveState({ [type]: name });
  if (type === 'machine') { S.edits.machine = {}; await loadDependent(true); }
  else fillSelect($('#sel-' + type), S.presets[type], name);
  updateDirtyNote();
  updateClearance();
}

setInterval(() => { const b = document.getElementById('btn-slice-all'); if (b) b.classList.toggle('hidden', plate.plates.count < 2); }, 800);

function updateDirtyNote() { renderSliceCard(); }

// ---------------------------------------------------------------- Schnellwahl (wie „Max. Qualität / Max. Speed“)
// Vorlagen und eigene Anpassungen je Druckerprofil: quick.js
// Kurzbeschreibung der Schnellwahl für Prozessfeld, Vorschau und Warteschlange ('' = nur Profil)
// Prozess-Werte fürs Slicen: Schnellwahl, darüber die ungespeicherten Änderungen (z. B. aus dem KI-Text-Import).
// Eigene Änderungen gewinnen immer – auch bei aktiver Schnellwahl (vorher wurden sie dort still ignoriert).
function procOverrides() {
  return { ...seamOverrides(), ...quickOverrides(), ...S.edits.process };
}
/** „Max. Speed“ nutzt höchstens 80 % des Materialflusses, den das Filamentprofil erlaubt: Reserve gegen Unterextrusion. */
const flowShare = () => (quickState().mode === 'speed' ? 0.8 : 1);
function quickLabel() {
  const q = quickState(), parts = [];
  if (q.mode !== 'profile' && QUICK[q.mode]) parts.push(QUICK[q.mode].label + (Object.keys(quickCustom(q.mode)).length ? ' (angepasst)' : ''));
  if (q.supports !== 'profile') parts.push('Stützen: ' + ($('#quick-supports')?.querySelector(`option[value="${q.supports}"]`)?.text || q.supports));
  if (q.brim !== 'profile') parts.push('Rand: ' + ($('#quick-brim')?.querySelector(`option[value="${q.brim}"]`)?.text || q.brim));
  if (q.ironing) parts.push('Glätten');
  if (q.waste) parts.push('Farbabfall sparen');
  return parts.join(' · ');
}

function renderQuick() {
  const q = quickState();
  $$('#quick-mode button').forEach(b => b.classList.toggle('on', b.dataset.mode === q.mode));
  $('#quick-supports').value = q.supports;
  $('#quick-brim').value = q.brim;
  $('#quick-ironing').checked = !!q.ironing;
  $('#quick-waste').checked = !!q.waste;
  $('#quick-seam').checked = S.state.hide_seam !== false;
  const sp = $('#sel-process');
  sp.disabled = q.mode !== 'profile';
  $('#proc-lock').classList.toggle('hidden', !sp.disabled);
  if (sp.disabled) $('#proc-lock').textContent = `Bestimmt gerade „${QUICK[q.mode]?.label || q.mode}“. Zum Wählen oben auf „Profil“ tippen.`;
  sp.querySelector('option[data-quick]')?.remove();
  if (q.mode !== 'profile' && QUICK[q.mode]) {
    const o = document.createElement('option');
    o.dataset.quick = '1';
    o.textContent = `⚡ ${QUICK[q.mode].label} (${quickBase()})`;
    sp.prepend(o);
    sp.selectedIndex = 0;
  } else if (S.state.process) sp.value = S.state.process;
  const parts = [];
  if (q.mode !== 'profile') {
    const n = Object.keys(quickCustom(q.mode)).length;
    parts.push(`Basis: ${quickBase()} – ${QUICK[q.mode].info}` + (n ? ` · ✎ ${n === 1 ? '1 eigener Wert' : n + ' eigene Werte'} für diesen Drucker` : ''));
  }
  if (q.supports !== 'profile') parts.push(`Stützen: ${$('#quick-supports').selectedOptions[0].text}`);
  if (q.brim !== 'profile') parts.push(`Rand: ${$('#quick-brim').selectedOptions[0].text}`);
  if (q.ironing) parts.push('Glätten der obersten Fläche');
  if (q.waste) parts.push('Farbabfall sparen: Spülen in die Füllung, mind. 3 Wände, 1 mm oben und unten (nur bei Mehrfarbdruck wirksam)');
  quickNote(parts);
  $('#quick-edit').classList.toggle('hidden', q.mode === 'profile' || !QUICK[q.mode]);
  renderSliceCard();
}

let droppedIn = {};   // je Schnellwahl die eigenen Werte, die beim Verlassen ersetzt wurden
async function setQuick(patch) {
  // Die letzte Auswahl zählt: eigene Prozess-Änderungen an Werten, die diese Schnellwahl (alt oder neu) setzt, fallen weg
  // und gelten beim Zurückwechseln wieder. Werte, die keine der beiden setzt, bleiben.
  const from = quickState().mode, mine = { ...S.edits.process }, before = quickOverrides();
  await saveState({ quick: { ...quickState(), ...patch } });
  const drop = Object.keys({ ...before, ...quickOverrides() }).filter(k => k in S.edits.process);
  if (drop.length) {
    S.dropped = Object.fromEntries(drop.map(k => [k, S.edits.process[k]]));  // in der Karte „Das gilt für diesen Slice“ zurückholbar
    drop.forEach(k => delete S.edits.process[k]);
    emit('edits-changed');
    toast(`Schnellwahl übernommen. Ersetzt: ${drop.slice(0, 2).map(plainName).join(', ')}${drop.length > 2 ? ` und ${drop.length - 2} weitere` : ''}`);
  }
  const to = quickState().mode;
  if (patch.mode && from !== to) droppedIn[from] = Object.fromEntries(drop.map(k => [k, mine[k]]));
  if (patch.mode && from !== to && droppedIn[to]) {   // zurück zur vorigen Wahl: Was du dort eingestellt hattest, gilt wieder
    const back = Object.fromEntries(Object.entries(droppedIn[to]).filter(([k]) => !(k in S.edits.process)));
    delete droppedIn[to];
    S.dropped = null;
    if (Object.keys(back).length) { Object.assign(S.edits.process, back); emit('edits-changed'); toast(`Deine Werte gelten wieder: ${Object.keys(back).slice(0, 3).map(plainName).join(', ')}`); }
  }
  renderQuick();
  updateClearance();
}

function bindQuick() {
  $$('#quick-mode button').forEach(b => b.addEventListener('click', () => setQuick({ mode: b.dataset.mode })));
  $('#quick-supports').addEventListener('change', e => setQuick({ supports: e.target.value }));
  $('#quick-brim').addEventListener('change', e => setQuick({ brim: e.target.value }));
  $('#quick-ironing').addEventListener('change', e => setQuick({ ironing: e.target.checked }));
  $('#quick-waste').addEventListener('change', e => setQuick({ waste: e.target.checked }));
  $('#quick-seam').addEventListener('change', async e => { await saveState({ hide_seam: e.target.checked }); emit('edits-changed'); });
}

const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

// ---------------------------------------------------------------- Name am Drucker (je Platte)
function bindSliceName() {
  const inp = $('#slice-name');
  const box = inp.closest('.slice-name');
  const mark = () => box.classList.toggle('empty', !inp.value.trim());
  const show = () => { inp.value = (S.state.plate_names || {})[plate.plates.active] || ''; mark(); };
  let t;
  inp.addEventListener('input', () => {
    mark();
    // Name sofort im Platten-Reiter oben zeigen
    const tab = document.querySelector('#plate-tabs button.on small.pname');
    if (tab) { const v = inp.value.trim(); tab.textContent = v; tab.classList.toggle('hidden', !v); }
    clearTimeout(t);
    t = setTimeout(() => saveState({ plate_names: { ...(S.state.plate_names || {}), [plate.plates.active]: inp.value.trim() } }), 400);
  });
  document.addEventListener('plate-shown', show);
  // Slice umbenannt: Die Platte hieß genauso, also soll der nächste Slice auch den neuen Namen bekommen
  on('job-renamed', ({ from, to }) => {
    const names = Object.fromEntries(Object.entries(S.state.plate_names || {}).map(([i, n]) => [i, n && n === from ? to : n]));
    if (JSON.stringify(names) === JSON.stringify(S.state.plate_names || {})) return;
    clearTimeout(t); saveState({ plate_names: names }).then(show);
    const tab = document.querySelector('#plate-tabs button.on small.pname');
    if (tab && names[plate.plates.active]) tab.textContent = names[plate.plates.active];
  });
  // Platte geleert: Der Name gehörte zum alten Teil
  let had = plate.plates.active + ':' + plate.partInfo().length;
  on('plate-changed', () => {
    const n = plate.partInfo().length, [p, k] = had.split(':');
    had = plate.plates.active + ':' + n;
    if (n || !+k || +p !== plate.plates.active || !(S.state.plate_names || {})[p]) return;
    clearTimeout(t); inp.value = ''; mark();
    saveState({ plate_names: { ...S.state.plate_names, [p]: '' } });
  });
  show();
}

// ---------------------------------------------------------------- Ist der letzte Slice noch aktuell?
// Kurzer Fingerabdruck von Teilen und Einstellungen je Platte; ändert sich etwas, steht „neu slicen“ da.
function plateSig(idx) {
  const sorted = o => Object.fromEntries(Object.entries(o || {}).sort(([a], [b]) => (a < b ? -1 : 1)));  // Reihenfolge ist keine Änderung
  const parts = plate.plateForSlicing(idx).map(({ uid, ...o }) => ({ ...o, ...(o.settings ? { settings: sorted(o.settings) } : {}), matrix: o.matrix.map(v => Math.round(v * 100) / 100) }));
  const t = JSON.stringify([parts, S.state.machine, quickBase(), sorted(procOverrides()), sorted(S.edits.filament), sorted(S.edits.machine), slots(), S.state.bed_type, S.state.flush_factor || 1, S.state.cooldown || 0, plate.zonesFor(idx)]);
  let h = 5381;
  for (let i = 0; i < t.length; i++) h = ((h * 33) ^ t.charCodeAt(i)) >>> 0;
  return `${t.length}-${h}`;
}
const slicedList = () => { try { return JSON.parse(localStorage.getItem('om_sliced')) || {}; } catch (_) { return {}; } };
function remember(idx, job, sig) {
  try { localStorage.setItem('om_sliced', JSON.stringify({ ...slicedList(), [idx]: { job, sig } })); } catch (_) { /* ignore */ }
  updateStale();
}
const SLICED = 'Gesliced ✔', CHANGED = 'Seit dem letzten Slicen geändert – bitte neu slicen.';
function updateStale() {
  const x = slicedList()[plate.plates.active], stale = !!x && plateSig(plate.plates.active) !== x.sig;
  const st = $('#slice-status');
  // Die Zeile gilt immer für die gerade gewählte Platte (Fehler und laufendes Slicen bleiben stehen)
  if ([SLICED, CHANGED].includes(st.textContent) || (!st.textContent && x && (!stale || (S.currentJob === x.job && plate.plateForSlicing().length)))) { st.className = x && !stale ? 'note ok' : 'note'; st.textContent = !x ? '' : stale ? CHANGED : SLICED; }
  $('#pv-stale').classList.toggle('hidden', !(stale && S.currentJob === x.job));
}

// ---------------------------------------------------------------- Slicen
async function slice(plateIdx = plate.plates.active, quiet = false) {
  if (!quiet && plateIdx === plate.plates.active && plate.plateForSlicing(plateIdx).length) {
    const btn = $('#btn-slice'), st = $('#slice-status'), was = [st.className, st.innerHTML];
    if (btn.disabled) return;
    btn.disabled = true;                                    // sofort sperren: mehrfaches Tippen ergibt nur einen Slice
    st.className = 'note'; st.textContent = 'Vorab-Check …';
    let go = true;
    try { go = await beforeSlice(); } catch (e) { console.error(e); } finally { btn.disabled = false; }
    if (!go) { [st.className, st.innerHTML] = was; return; }
  }
  const objs = plate.plateForSlicing(plateIdx);
  if (!objs.length) return toast(plate.objects.length ? 'Kein Teil liegt ganz auf der Platte' : 'Erst ein Modell hinzufügen', true);
  const outside = plate.objects.length - objs.length;
  if (outside && plateIdx === plate.plates.active && !quiet) {
    const miss = plate.partInfo(plateIdx).filter(p => !p.inside).map(p => `„${p.name}“`);
    if (miss.length && !(await dialog(`${miss.join(', ')} ${miss.length > 1 ? 'liegen' : 'liegt'} nicht ganz auf der Platte und ${miss.length > 1 ? 'werden' : 'wird'} nicht gedruckt.\n\nTipp: „Ordnen“ rechts neben der Platte rückt alle Teile zurecht.`, { okText: 'Ohne slicen' }))) return;
  }
  const btn = $('#btn-slice'), st = $('#slice-status');
  btn.disabled = true;
  const btnLabel = btn.innerHTML;
  st.className = 'note';
  st.textContent = 'Slice läuft auf dem Server …';
  try {
    const used = plateIdx === plate.plates.active ? { ...(await sliceSummary()), checks: await checkTexts() } : undefined;
    const sig = plateSig(plateIdx);
    const send = body => api('slice', { method: 'POST', json: body });
    const body = {
      objects: objs, machine: S.state.machine, process: quickBase(), filament: S.state.filament,
      filaments: slots(), flush_factor: S.state.flush_factor || 1, plate: plateIdx, flow: flowShare(), quick: quickLabel(), used, // „Das gilt für diesen Slice“ für die Vorschau
      name: ((S.state.plate_names || {})[plateIdx] || '').trim() || undefined, plates: plate.plates.count,
      cooldown: await cooldownFor(slots()), // Bett nach dem Druck langsam abkühlen (Minuten)
      keepout: plate.zonesFor(plateIdx), // Sperrzonen dieser Platte (liegendes Teil)
      bed_type: S.state.bed_type, orient: false, // Ausrichtung passiert vorher in der App (sichtbar, mit Anordnen)
      overrides: { machine: S.edits.machine, filament: S.edits.filament,
        // Schnellwahl, darüber ungespeicherte Änderungen (auch aus dem KI-Text-Import)
        process: procOverrides() },
      // Damit der Auftrag später aus „Aufträge“ neu bearbeitet werden kann
      restore: { plate: plate.snapshotPlate(plateIdx), edits: S.edits,
        state: Object.fromEntries(['machine', 'process', 'filament', 'slots', 'quick', 'bed_type', 'flush_factor'].map(k => [k, S.state[k]])) },
    };
    let job;
    try { job = await send(body); } catch (e) {
      // kurzer Netz-Aussetzer beim Abschicken (WLAN-Wechsel, Display an): einmal neu versuchen
      // bei Zeitüberschreitung NICHT wiederholen: der Job könnte schon angelegt sein (sonst doppelt gesliced)
      if (e.timeout) throw new Error('Zeitüberschreitung beim Abschicken – Verbindung zu langsam. Unter „Vorschau“ nachsehen, ob das Slicen trotzdem läuft.');
      if (!(e instanceof TypeError) && !/fetch|network|load/i.test(e.message)) throw e;
      st.textContent = 'Verbindung kurz weg – versuche erneut …';
      await new Promise(r => setTimeout(r, 2000));
      job = await send(body);
    }
    const t0 = Date.now();
    let j = job;
    const pre = plate.plates.count > 1 ? `Platte ${plateIdx + 1}/${plate.plates.count}: ` : '';
    let lostSince = 0;
    while (!['fertig', 'fehler'].includes(j.status)) {
      await new Promise(r => setTimeout(r, 700));
      // Verbindung kann kurz weg sein (Display aus, App im Hintergrund, WLAN-Wechsel) – der Server slict weiter
      try {
        j = await api('jobs/' + job.id);
        lostSince = 0;
      } catch (e) {
        if (!(e instanceof TypeError) && !/fetch|network|load/i.test(e.message)) throw e;
        lostSince = lostSince || Date.now();
        if (Date.now() - lostSince > 15 * 60000) throw new Error('Server seit 15 Minuten nicht erreichbar – das Ergebnis erscheint später unter „Vorschau“, falls das Slicen dort fertig wird.');
        st.innerHTML = `<div>${pre}Verbindung kurz unterbrochen – Slicen läuft auf dem Server weiter, verbinde neu …</div>`;
        await new Promise(r => setTimeout(r, 2000));
        continue;
      }
      const pr = j.progress || { percent: 0, text: 'Slice läuft' };
      st.innerHTML = `<div class="row space" style="margin:0"><span>${pre}${esc(pr.text)}</span><b>${pr.percent} %</b></div>` +
        `<div class="progress"><div style="width:${pr.percent}%"></div></div>` +
        `<div class="small muted">${Math.round((Date.now() - t0) / 1000)} s</div>`;
      btn.innerHTML = `<span class="bar" style="width:${pr.percent}%"></span>Slicen … ${pr.percent} %`;
    }
    if (j.status === 'fehler') throw Object.assign(new Error(j.error), { code: j.code });
    const warns = (j.result && j.result.warnings) || [];
    if (warns.length) {
      st.className = 'note warn';
      st.innerHTML = `<b>⚠ Fertig, mit ${warns.length === 1 ? 'einer Warnung' : warns.length + ' Warnungen'}:</b>` +
        warns.map(w => `<div>• ${esc(w)}</div>`).join('');
      toast(`⚠ ${warns.length === 1 ? '1 Warnung' : warns.length + ' Warnungen'} beim Slicen – siehe Vorschau`, true);
    } else {
      st.className = 'note ok';
      st.textContent = SLICED;
    }
    remember(plateIdx, job.id, sig);
    if (quiet) return job.id;
    await preview.refreshJobs(job.id);
    showView('preview');
    const sh = $('#view-preview .sheet'); (sh.scrollHeight > sh.clientHeight ? sh : $('#view-preview')).scrollTop = 0;   // neue Druckzeit zuerst
    return job.id;
  } catch (e) {
    showError(st, e, { arrange: () => plate.arrange(), slice: () => slice(plateIdx) });
    if (quiet) throw e;
  } finally { btn.disabled = false; btn.innerHTML = btnLabel; }
}

// ---------------------------------------------------------------- Grundformen & Text
let shapeKind = 'cube';
function bindShapes() {
  $$('#shape-kind button').forEach(b => b.addEventListener('click', () => {
    shapeKind = b.dataset.kind;
    $$('#shape-kind button').forEach(x => x.classList.toggle('on', x === b));
    $('#shape-dims').classList.toggle('hidden', shapeKind === 'text');
    $('#shape-text').classList.toggle('hidden', shapeKind !== 'text');
  }));
}

async function addShape() {
  const body = shapeKind === 'text'
    ? { kind: 'text', text: $('#shape-txt').value, height: +$('#shape-th').value, depth: +$('#shape-td').value, font: $('#shape-font').value }
    : { kind: shapeKind, x: +$('#shape-x').value, y: +$('#shape-y').value, z: +$('#shape-z').value };
  try {
    toast('Erzeuge …');
    await plate.addShape(body);
    $('#modal-shapes').classList.add('hidden');
    toast('Hinzugefügt');
  } catch (e) { toast(e.message, true); }
}

// ---------------------------------------------------------------- Projekte & Export
const escP = t => String(t ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
async function openProjects() {
  $('#modal-projects').classList.remove('hidden');
  const list = await api('projects').catch(() => []);
  $('#proj-list').innerHTML = list.map(p => `<div class="item" data-id="${escP(p.id)}"><span class="grow"><b>${escP(p.name)}</b><br>
      <small class="muted">${new Date(p.saved * 1000).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' })} · ${p.parts} Teile · ${p.plates} Platte(n)</small></span>
      <button data-open>Öffnen</button><button class="ghost danger" data-del>🗑</button></div>`).join('') || '<div class="muted">Noch keine Projekte gespeichert.</div>';
  $('#proj-list').querySelectorAll('.item').forEach(el => {
    el.querySelector('[data-open]').onclick = async () => {
      if (plate.objects.length && !(await dialog('Projekt öffnen? Die aktuelle Platte wird ersetzt (vorher ggf. speichern).', { okText: 'Öffnen' }))) return;
      await api(`projects/${el.dataset.id}/open`, { method: 'POST', json: {} });
      for (const t in S.edits) S.edits[t] = {};   // gehören zur alten Platte
      location.reload();
    };
    el.querySelector('[data-del]').onclick = async () => {
      if (!(await dialog('Projekt löschen?', { okText: 'Löschen' }))) return;
      await api(`projects/${el.dataset.id}`, { method: 'DELETE' });
      openProjects();
    };
  });
}

async function saveProject() {
  const name = $('#proj-name').value.trim();
  if (!name) return toast('Bitte einen Namen eingeben', true);
  await new Promise(r => setTimeout(r, 700));  // laufendes Speichern der Platte abwarten
  await api('projects', { method: 'POST', json: { name } });
  toast('Projekt gespeichert');
  $('#proj-name').value = '';
  openProjects();
}

async function exportPlate(kind) {
  const objs = plate.plateForSlicing();
  if (!objs.length) return toast('Keine Teile (ganz) auf der aktuellen Platte', true);
  const name = $('#proj-name').value.trim() || `Orca-Mobile-Platte-${plate.plates.active + 1}`;
  const make = () => kind === '3mf'
    ? api('export/3mf', { method: 'POST', json: { name, objects: objs, machine: S.state.machine, process: quickBase(), filament: S.state.filament,
        filaments: slots(), flush_factor: S.state.flush_factor || 1, bed_type: S.state.bed_type, flow: flowShare(),
        overrides: { machine: S.edits.machine, filament: S.edits.filament, process: procOverrides() } } })
    : api('export/stl', { method: 'POST', json: { name, objects: objs } });
  if ($('#exp-target .on')?.dataset.target === 'nas') {
    let made = null;  // bei „Überschreiben?“ nicht neu exportieren
    return saveToNas(`${kind.toUpperCase()} aufs NAS`, async (dir, overwrite) => {
      made ||= await make();
      return api('nas/save', { method: 'POST', json: { dir, export: made.file, overwrite } });
    });
  }
  toast('Exportiere …');
  try {
    const r = await make();
    const a = document.createElement('a');
    a.href = r.url; a.download = r.file.replace(/-[0-9a-f]{6}(\.\w+)$/, '$1');
    document.body.append(a); a.click(); a.remove();
    toast(`${kind.toUpperCase()} bereit (${(r.size / 1024).toFixed(0)} KB) – wird heruntergeladen`);
  } catch (e) { toast(e.message, true); }
}

async function deleteCurrentJob() {
  const id = S.currentJob;
  if (!id) return;
  if (!(await dialog(`Slice „${$('#pv-name').textContent}“ ${$('#pv-job').selectedOptions[0]?.textContent.match(/\d+\.\d+\.\d+, \d+:\d+/)?.[0].replace(/^/, 'vom ') || ''} löschen?`, { okText: 'Löschen', danger: true }))) return;
  try {
    await api('jobs/' + id, { method: 'DELETE' });
    S.currentJob = null;
    toast('Slice gelöscht');
    await preview.refreshJobs();
  } catch (e) { toast(e.message, true); }
}

async function sliceAll() {
  const ids = [];
  for (let i = 0; i < plate.plates.count; i++) {
    if (!plate.plateCount(i)) continue;
    $('#slice-status').textContent = `Platte ${i + 1} von ${plate.plates.count} …`;
    if (S.state.check_auto) { plate.showPlate(i); await solveAll(); }   // Vorschläge gelten je Platte
    try { ids.push(await slice(i, true)); } catch (e) { toast(`Platte ${i + 1}: ${e.message}`, true); return; }
  }
  if (!ids.length) return;
  await preview.refreshJobs(ids[0]);
  if (await dialog(`${ids.length} Platten gesliced. Alle in die Warteschlange? (Jeder Druck startet erst nach deiner Bestätigung „Platte leer“.)`, { okText: 'In Warteschlange' })) {
    await jobs.addToQueue(ids);
    showView('jobs');
  } else showView('preview');
}

// ---------------------------------------------------------------- Android: geteilte Dateien
function handleSharedFiles() {
  // Die Android-App lädt geteilte Dateien selbst hoch und ruft dann diese Funktion auf
  window.orcaAddUploaded = async infos => {
    for (const i of infos) await plate.addObject(i);
    showView('prepare');
    toast(`${infos.length} Modell(e) hinzugefügt`);
  };
  const p = new URLSearchParams(location.search).get('added');
  if (p) {
    try { window.orcaAddUploaded(JSON.parse(p)); } catch (_) { /* ignore */ }
    history.replaceState(null, '', location.pathname);
  }
}

boot();
