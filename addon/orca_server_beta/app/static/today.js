// Startkarte auf der leeren Platte: was läuft gerade, was braucht Aufmerksamkeit? Höchstens zwei Zeilen, jede führt per Tipp hin.
import { $, S, on, emit } from './core.js';
import { loadedSpools, LOW } from './spools.js';

let printer = null, queue = null, wet = [];
const esc = v => String(v ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const clock = sec => new Date(Date.now() + sec * 1000).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });

export function initToday() {
  on('printer-status', s => { printer = s; render(); });
  on('queue-state', q => { queue = q; render(); });
  on('humidity-wet', w => { wet = w; render(); });
  on('spools', render);
}

function rows() {
  const out = [], s = printer, q = queue;
  const busy = s?.connected && ![0, 8, 9].includes(s.state_code) && s.state_code != null;
  if (busy && q?.first_layer) out.push(['device', '🔎', 'Erste Schicht fertig: Haftet alles?']);
  else if (busy) {
    const left = s.state_code === 13 && s.total_ticks && s.ticks != null ? s.total_ticks - s.ticks : null;
    out.push(['device', '🖨', `<b>${esc(s.state)}</b>${s.progress != null && s.state_code === 13 ? ` · ${s.progress} %` : ''}${left > 60 ? ` · fertig gegen ${clock(left)}` : ''}`]);
  } else if (q?.awaiting_clear) out.push(['jobs', '🧹', 'Bitte Platte abräumen']);
  for (const x of Object.values(loadedSpools())) if (x.left < LOW) out.push(['spools', '🧵', `${esc(x.name)}: noch ${Math.round(x.left)} g`]);
  for (const b of wet) out.push(['hum', '💧', `${esc(b.name)}: zu feucht (${Math.round(b.humidity)} %)`]);
  const top = out.slice(0, 2);
  if (top.length < 2 && !busy && q?.last) top.push(['again', '↻', `„${esc(q.last.name)}“ nochmal drucken`]);
  return top;
}

let shown = '';
function render() {
  if (!S.state) return;
  const html = rows().map(([to, icon, text]) => `<button class="today-row" data-act="today-${to}"><span>${icon}</span><span class="grow">${text}</span><span class="muted">›</span></button>`).join('');
  if (html === shown) return;   // sonst verschwindet der Knopf unter dem Finger
  shown = html;
  $('#today').innerHTML = html;
}

export function todayAction(act) {
  const to = act.slice(6);
  if (to === 'again') { if (queue?.last) emit('print-again', queue.last.job); return; }
  emit('goto', to);
}
