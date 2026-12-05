// Orca Mobile – Hauptlogik: Navigation, Profilauswahl, Slicen
import { $, $$, api, enc, S, on, emit, saveState, toast } from './core.js';
import * as plate from './plate.js';
import * as preview from './preview.js';
import * as device from './device.js';
import * as settings from './settings.js';

async function boot() {
  try {
    [S.meta, S.state] = await Promise.all([api('meta'), api('state')]);
  } catch (e) {
    document.body.innerHTML = `<div class="sheet"><b>Server nicht erreichbar</b><p class="note err">${e.message}</p></div>`;
    return;
  }
  plate.initPlate();
  preview.initPreview();
  settings.initSettings();
  device.initDevice();
  bindUi();
  fillBedTypes();
  await loadPresets(true);
  await plate.restorePlate(S.state.plate);
  $('#opt-leveling').checked = !!S.state.leveling;
  $('#opt-timelapse').checked = !!S.state.timelapse;
  preview.refreshJobs().catch(() => {});
  handleSharedFiles();
}

// ---------------------------------------------------------------- Navigation
function showView(name) {
  $$('.view').forEach(v => v.classList.toggle('active', v.id === 'view-' + name));
  $$('#bottomnav button').forEach(b => b.classList.toggle('on', b.dataset.view === name));
  if (name === 'settings') settings.openSettings();
  if (name === 'device') device.loadFiles();
  window.dispatchEvent(new Event('resize'));
}

function bindUi() {
  $$('#bottomnav button').forEach(b => b.addEventListener('click', () => showView(b.dataset.view)));
  if (window.OrcaApp) { // in der Android-App: Tippen aufs Logo = Server-Einstellungen
    $('.brand').title = 'Server-Adresse ändern';
    $('.brand').addEventListener('click', () => window.OrcaApp.openSetup());
  }
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-act]');
    if (!b) return;
    const a = b.dataset.act;
    if (a === 'add') $('#file-input').click();
    else if (a === 'arrange') plate.arrange();
    else if (a === 'view-top') plate.setView('top');
    else if (a === 'view-iso') plate.setView('iso');
    else if (a === 'deselect') plate.select(null);
    else if (['rot-z', 'lay-flat', 'dup', 'del'].includes(a)) plate.objectAction(a);
    else if (a === 'slice') slice();
    else if (a === 'edit-process') { showView('settings'); settings.openSettings('process'); }
    else if (a === 'edit-filament') { showView('settings'); settings.openSettings('filament'); }
    else if (a === 'pv-top') preview.view('top');
    else if (a === 'pv-iso') preview.view('iso');
    else if (a === 'print') preview.sendToPrinter(true);
    else if (a === 'upload-only') preview.sendToPrinter(false);
    else if (a.startsWith('dev-') || a === 'cam') device.deviceAction(a);
    else if (a.startsWith('set-')) settings.settingsAction(a);
  });
  $('#file-input').addEventListener('change', async e => {
    await plate.uploadFiles([...e.target.files]);
    e.target.value = '';
  });
  $('#sel-machine').addEventListener('change', e => selectPreset('machine', e.target.value));
  $('#sel-process').addEventListener('change', e => selectPreset('process', e.target.value));
  $('#sel-filament').addEventListener('change', e => selectPreset('filament', e.target.value));
  $('#sel-bed').addEventListener('change', e => saveState({ bed_type: e.target.value }));
  on('select-preset', async ({ type, name, reload }) => {
    if (reload) await loadPresets(false);
    await selectPreset(type, name);
    settings.openSettings(type);
  });
  on('edits-changed', () => { updateDirtyNote(); updateClearance(); });
  on('save-state', p => saveState(p));
}

function fillBedTypes() {
  const m = S.meta.options.curr_bed_type;
  $('#sel-bed').innerHTML = m.enum_values.map((v, i) => `<option value="${v}">${m.enum_labels_de[i] || v}</option>`).join('');
  $('#sel-bed').value = S.state.bed_type;
}

// ---------------------------------------------------------------- Profile
function fillSelect(sel, list, value) {
  const usr = list.filter(p => !p.system), sys = list.filter(p => p.system);
  sel.innerHTML = (usr.length ? `<optgroup label="Eigene">${usr.map(p => `<option>${p.name}</option>`).join('')}</optgroup>` : '') +
    `<optgroup label="System">${sys.map(p => `<option>${p.name}</option>`).join('')}</optgroup>`;
  sel.value = value;
}

async function loadPresets(first) {
  S.presets.machine = await api('presets/machine');
  if (!S.presets.machine.some(p => p.name === S.state.machine)) S.state.machine = S.presets.machine[0]?.name;
  await loadDependent(first);
}

async function loadDependent() {
  const mach = S.state.machine;
  const md = await api(`presets/machine/${enc(mach)}`);
  S.machineValues = md.values;
  plate.setMachine({ ...md.values, ...S.edits.machine });
  S.presets.process = await api(`presets/process?machine=${enc(mach)}`);
  S.presets.filament = await api(`presets/filament?machine=${enc(mach)}`);
  const patch = {};
  if (!S.presets.process.some(p => p.name === S.state.process))
    patch.process = S.presets.process.find(p => p.name === md.values.default_print_profile)?.name || S.presets.process[0]?.name || '';
  if (!S.presets.filament.some(p => p.name === S.state.filament)) {
    const df = [].concat(md.values.default_filament_profile || [])[0];
    patch.filament = S.presets.filament.find(p => p.name === df)?.name || S.presets.filament[0]?.name || '';
  }
  if (Object.keys(patch).length) await saveState(patch);
  fillSelect($('#sel-machine'), S.presets.machine, S.state.machine);
  fillSelect($('#sel-process'), S.presets.process, S.state.process);
  fillSelect($('#sel-filament'), S.presets.filament, S.state.filament);
  updateDirtyNote();
  updateClearance();
}

// Abstandsbereiche anzeigen, wenn im Prozess „Objekt für Objekt“ eingestellt ist
let procCache = { name: null, values: {} };
async function updateClearance() {
  try {
    if (procCache.name !== S.state.process && S.state.process) {
      procCache = { name: S.state.process, values: (await api(`presets/process/${enc(S.state.process)}`)).values };
    }
    const p = { ...procCache.values, ...S.edits.process };
    const m = { ...(S.machineValues || {}), ...S.edits.machine };
    const first = v => parseFloat(Array.isArray(v) ? v[0] : v);
    plate.setClearance({
      on: p.print_sequence === 'by object',
      r: first(m.extruder_clearance_radius) || 65,
      rod: first(m.extruder_clearance_height_to_rod) || 36,
      lid: first(m.extruder_clearance_height_to_lid) || 120,
    });
  } catch (_) { /* ignore */ }
}

async function selectPreset(type, name) {
  if (!name) return;
  if (S.state[type] !== name) S.edits[type] = {};
  await saveState({ [type]: name });
  if (type === 'machine') { S.edits.machine = {}; await loadDependent(); }
  else fillSelect($('#sel-' + type), S.presets[type], name);
  updateDirtyNote();
  updateClearance();
}

function updateDirtyNote() {
  const n = ['process', 'filament', 'machine'].map(t => [t, Object.keys(S.edits[t]).length]).filter(x => x[1]);
  const names = { process: 'Prozess', filament: 'Filament', machine: 'Drucker' };
  $('#dirty-note').classList.toggle('hidden', !n.length);
  $('#dirty-note').textContent = n.length ? 'Ungespeicherte Änderungen: ' + n.map(([t, c]) => `${names[t]} (${c})`).join(', ') : '';
}

// ---------------------------------------------------------------- Slicen
async function slice() {
  const objs = plate.plateForSlicing();
  if (!objs.length) return toast(plate.objects.length ? 'Kein Teil liegt ganz auf der Platte' : 'Erst ein Modell hinzufügen', true);
  const outside = plate.objects.length - objs.length;
  if (outside) toast(`${outside} Teil(e) neben der Platte werden nicht gesliced`);
  const btn = $('#btn-slice'), st = $('#slice-status');
  btn.disabled = true;
  st.className = 'note';
  st.textContent = 'Slice läuft auf dem Server …';
  try {
    const job = await api('slice', { method: 'POST', json: {
      objects: objs, machine: S.state.machine, process: S.state.process, filament: S.state.filament,
      bed_type: S.state.bed_type, orient: $('#opt-orient').checked,
      overrides: { machine: S.edits.machine, process: S.edits.process, filament: S.edits.filament },
    } });
    const t0 = Date.now();
    let j = job;
    while (!['fertig', 'fehler'].includes(j.status)) {
      await new Promise(r => setTimeout(r, 1000));
      j = await api('jobs/' + job.id);
      st.textContent = `Slice läuft … ${Math.round((Date.now() - t0) / 1000)} s`;
    }
    if (j.status === 'fehler') throw new Error(j.error);
    st.className = 'note ok';
    st.textContent = 'Fertig ✔';
    await preview.refreshJobs(job.id);
    showView('preview');
  } catch (e) {
    st.className = 'note err';
    st.textContent = 'Fehler beim Slicen: ' + e.message;
  } finally { btn.disabled = false; }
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
