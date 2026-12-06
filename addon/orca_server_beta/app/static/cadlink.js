// Verknüpfung mit dem optionalen Add-on „Orca CAD“: „Bauen“ öffnen, fertige Teile auf die Platte legen
import { $$, api, S, toast } from './core.js';
import * as plate from './plate.js';

let cad = null;

export async function initCad() {
  try { cad = await api('cad'); } catch (_) { cad = null; }
  $$('.cad-only').forEach(el => el.classList.toggle('hidden', !cad?.available));
  await pullInbox();
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') pullInbox(); });
  addEventListener('focus', pullInbox);
  addEventListener('pageshow', e => { if (e.persisted) pullInbox(); });  // Zurück aus dem CAD (Seite aus dem Zwischenspeicher)
  window.__omCadReady = true;  // für automatische Tests
}

function cadBase() {
  // Über die HA-Seitenleiste / Nabu Casa: Ingress-Adresse des CAD-Add-ons (gleiche Anmeldung), sonst eigener Port
  if (cad.ingress_url && location.pathname.includes('/api/hassio_ingress/')) return location.origin + cad.ingress_url.replace(/\/?$/, '/');
  return `${location.protocol}//${location.hostname}:${cad.port}/`;
}

export function openCad({ design = '', replace = '' } = {}) {
  if (!cad?.available) return toast('Das Add-on „Orca CAD“ ist nicht installiert oder läuft nicht.', true);
  const q = new URLSearchParams({ back: location.href.split('#')[0].split('?')[0], orca: cad.self_url,
    colors: plate.colors().map(c => c.replace('#', '')).join(','), bed: plate.bedSize().join('x') });
  if (design) q.set('design', design);
  if (replace) q.set('replace', replace);
  plate.persist();
  location.href = cadBase() + '?' + q.toString();
}

export async function editInCad() {
  const o = plate.selectedObject();
  if (!o) return;
  try {
    toast('Übergebe an Orca CAD …');
    const r = await api('cad/edit', { method: 'POST', json: { id: o.id, name: o.name } });
    openCad({ design: r.design, replace: o.uid });
  } catch (e) { toast(e.message, true); }
}

let pulling = false;
async function pullInbox() {
  if (pulling || !S.state) return;
  pulling = true;
  try {
    const items = await api('cad/inbox');
    let last = null;
    const undo = [];
    for (const it of items) {
      const old = it.replace && plate.objects.find(o => o.uid === it.replace);
      const before = old && { id: old.id, name: old.name, extruder: old.extruder };
      const rep = old && await plate.replaceModel(it.replace, it.info);
      if (rep) { last = rep; undo.push({ uid: rep.uid, before }); continue; }
      last = await plate.addObject(it.info);
      undo.push({ uid: last.uid, added: true });
    }
    if (last) {
      plate.select(last);
      undoToast(items.length > 1 ? `${items.length} Teile aus Orca CAD übernommen` : `„${last.name}“ aus Orca CAD ${undo[0].added ? 'übernommen' : 'aktualisiert'}`, undo);
    }
  } catch (_) { /* Server kurz weg – beim nächsten Mal */ } finally { pulling = false; }
}

// Hinweis mit „Rückgängig“: neues Teil wieder weg bzw. das alte Teil zurück (8 s lang)
let undoT = null;
function undoToast(text, undo) {
  let el = document.getElementById('cad-undo');
  if (!el) {
    el = document.createElement('div');
    el.id = 'cad-undo';
    el.style.cssText = 'position:fixed;left:50%;bottom:calc(var(--nav-h,62px) + 14px);transform:translateX(-50%);z-index:90;display:flex;gap:10px;align-items:center;background:#2f353a;border:1px solid #3a4046;border-radius:12px;padding:8px 8px 8px 14px;max-width:92vw;font-size:14px';
    document.body.appendChild(el);
  }
  el.innerHTML = '<span></span><button class="primary" style="min-height:36px">↶ Rückgängig</button>';
  el.querySelector('span').textContent = text;
  el.classList.remove('hidden');
  clearTimeout(undoT);
  undoT = setTimeout(() => el.classList.add('hidden'), 8000);
  el.querySelector('button').onclick = async () => {
    el.classList.add('hidden');
    for (const u of undo.reverse()) {
      const o = plate.objects.find(x => x.uid === u.uid);
      if (!o) continue;
      if (u.added) { plate.select(o); await plate.objectAction('del'); }
      else await plate.replaceModel(u.uid, u.before);
    }
    toast('Rückgängig gemacht');
  };
}
