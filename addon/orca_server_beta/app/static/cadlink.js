// Verknüpfung mit dem optionalen Add-on „Orca CAD“: „Bauen“ öffnen, fertige Teile auf die Platte legen
import { $$, api, S, toast } from './core.js';
import * as plate from './plate.js';

let cad = null;

export async function refreshCad() { // beim Start und beim Öffnen von ＋ (CAD evtl. erst später gestartet)
  try { cad = await api('cad'); } catch (_) { cad = null; }
  $$('.cad-only').forEach(el => el.classList.toggle('hidden', !cad?.available));
}

export async function initCad() {
  await refreshCad();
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

export async function openCad({ design = '', replace = '' } = {}) {
  if (!cad?.available) await refreshCad();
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
    let updated = 0;
    for (const it of items) {
      const rep = it.replace && await plate.replaceModel(it.replace, it.info);
      if (rep) { last = rep; updated++; } else last = await plate.addObject(it.info);
    }
    if (last) {
      plate.select(last);
      toast(items.length > 1 ? `${items.length} Teile aus Orca CAD übernommen` : `„${last.name}“ aus Orca CAD ${updated ? 'aktualisiert' : 'übernommen'}`);
    }
  } catch (_) { /* Server kurz weg – beim nächsten Mal */ } finally { pulling = false; }
}

