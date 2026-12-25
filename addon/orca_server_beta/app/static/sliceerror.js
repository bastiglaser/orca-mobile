// Fehler beim Slicen: kurzer Klartext und genau ein Knopf, der zur Lösung führt. Codes: CLI_ERRORS in slicer.py
import { $, reveal } from './core.js';

const PLACE = [-21, -50, -52, -63, -64, -101], VALUES = [-5, -18, -51, -65];

/** {text, fixText, fix} – fix fehlt, wenn es keine eindeutige Lösung gibt. h: {arrange, slice} */
export function explain(e, h) {
  const offline = e instanceof TypeError || /failed to fetch/i.test(e.message);
  if (offline) return { text: 'Server nicht erreichbar. Läuft das Add-on „Orca Server“? Ist das Handy im selben Netz?', fixText: 'Nochmal versuchen', fix: h.slice };
  const text = e.message || 'Unbekannter Fehler';
  if (PLACE.includes(e.code)) return { text, fixText: 'Anordnen und neu slicen', fix: () => { h.arrange(); return h.slice(); } };
  if (e.code === -61) return { text, fixText: 'Druckplatte wählen', fix: () => show($('#sel-bed')) };
  if (e.code === -62) return { text, fixText: 'Filamente ansehen', fix: () => show($('#slots')) };
  if (VALUES.includes(e.code)) return { text, fixText: 'Geänderte Werte ansehen', fix: () => { $('#slice-card').open = true; show($('#slice-card')); } };
  if (/neu gestartet/.test(text)) return { text, fixText: 'Nochmal slicen', fix: h.slice };
  return { text };
}

function show(el) { document.querySelector('[data-act=deselect]')?.click(); reveal(el); el.scrollIntoView({ block: 'center' }); el.focus?.(); }

/** Meldung samt Knopf in das Statusfeld schreiben. */
export function showError(st, e, h) {
  const x = explain(e, h), [head, ...rest] = x.text.split('\n');
  st.className = 'note err';
  st.textContent = '';
  st.append(Object.assign(document.createElement('b'), { textContent: 'Slicen hat nicht geklappt' }), document.createElement('br'), head);
  if (rest.length) {
    const d = document.createElement('details');
    d.append(Object.assign(document.createElement('summary'), { textContent: 'Einzelheiten' }), rest.join('\n'));
    d.style.whiteSpace = 'pre-line';
    st.append(d);
  }
  if (x.fix) {
    const b = Object.assign(document.createElement('button'), { className: 'primary small-btn', textContent: x.fixText });
    b.onclick = () => x.fix();
    const row = Object.assign(document.createElement('div'), { className: 'row' });
    row.append(b);
    st.append(row);
  }
}
