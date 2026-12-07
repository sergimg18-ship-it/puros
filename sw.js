/* Quadern de puros · service worker
   - _blob/ID: llegeix fotos/ID.enc (de la memòria cau si ja hi és: una foto no canvia mai)
     i la desxifra amb la clau que l'app ha desat en aquest mòbil.
   - La resta (la pàgina i dades.enc): primer el servidor, i si no hi ha connexió, l'última còpia. */
const C = 'puros-v4';
const CORE = ['./', 'app.js', 'app.css', 'manifest.webmanifest', 'icon-192.png', 'icon-512.png',
  'icon-maskable-512.png', 'apple-touch-icon.png', 'tex/cedre.webp', 'tex/caoba.webp', 'tex/cuir.webp',
  'tex/feltre.webp', 'tex/filigrana.webp', 'tex/paper-clar.webp', 'tex/paper-fosc.webp'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(C).then(c => c.addAll(CORE)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(k => Promise.all(k.filter(x => x.startsWith('puros-') && x !== C).map(x => caches.delete(x))))
    .then(() => self.clients.claim()));
});

let clauP = null;
function llegeixClau() {
  return new Promise(ok => {
    try {
      const r = indexedDB.open('puros-app', 1);
      r.onupgradeneeded = () => r.result.createObjectStore('k');
      r.onsuccess = () => {
        try {
          const g = r.result.transaction('k', 'readonly').objectStore('k').get('clau');
          g.onsuccess = () => ok(g.result || null);
          g.onerror = () => ok(null);
        } catch (e) { ok(null); }
      };
      r.onerror = () => ok(null);
    } catch (e) { ok(null); }
  });
}
function bytes(b64) {
  const s = atob(b64.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((b64.length + 3) % 4));
  return Uint8Array.from(s, c => c.charCodeAt(0));
}
function clau() {
  if (!clauP) clauP = llegeixClau().then(v => v ? crypto.subtle.importKey('raw', bytes(v), 'AES-GCM', false, ['decrypt']) : null);
  return clauP;
}
async function foto(id) {
  const k = await clau().catch(() => null);
  if (!k) { clauP = null; return new Response('', { status: 404 }); }
  const req = new Request('fotos/' + id + '.enc');
  const cau = await caches.open(C);
  let r = await cau.match(req);
  if (!r) {
    try {
      r = await fetch(req);
      if (r.ok) await cau.put(req, r.clone());
    } catch (e) { r = null; }
  }
  if (!r || !r.ok) return new Response('', { status: 404 });
  const b = new Uint8Array(await r.arrayBuffer());
  try {
    const pla = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: b.slice(4, 16) }, k, b.slice(16));
    return new Response(pla, { headers: { 'Content-Type': 'image/jpeg' } });
  } catch (e) {
    clauP = null;
    return new Response('', { status: 404 });
  }
}

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  const blob = url.origin === self.location.origin && /\/_blob\/([A-Za-z0-9][A-Za-z0-9._~-]{5,127})$/.exec(url.pathname);
  if (blob) return e.respondWith(foto(blob[1]));
  const mateix = url.origin === self.location.origin;
  if (!mateix && !/fonts\.(googleapis|gstatic)\.com$/.test(url.hostname)) return;
  e.respondWith(fetch(req, mateix ? { cache: 'no-cache' } : undefined).then(r => {
    if (r.ok || r.type === 'opaque') { const cp = r.clone(); caches.open(C).then(c => c.put(req, cp)); }
    return r;
  }).catch(() => caches.match(req, { ignoreSearch: true })
    .then(r => r || (req.mode === 'navigate' ? caches.match('./') : undefined))));
});
