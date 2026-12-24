// Spaarmand zonder internet. In de winkel is het bereik vaak slecht: dan laat deze hulp de app en de laatste prijzen zien
// die op je telefoon staan. Is er wel internet, dan komt alles gewoon van de site, dus nooit een oude versie.
const APP = "app-1", PRIJZEN = "prijzen-1";
const VAST = ["./", "letters/letters.css", "letters/sofia-latin.woff2", "letters/instrument-latin.woff2", "icon.svg", "manifest.webmanifest"];

self.addEventListener("install", e => e.waitUntil(caches.open(APP).then(c => c.addAll(VAST)).catch(() => {}).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(caches.keys()
  .then(l => Promise.all(l.filter(x => x != APP && x != PRIJZEN).map(x => caches.delete(x)))).then(() => self.clients.claim())));

self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method != "GET" || u.origin != location.origin || e.request.headers.has("range") || /^\/(?:api|bon|foto)\//.test(u.pathname) || u.pathname.endsWith("status.json")) return;
  e.respondWith(haal(e, u));
});

async function haal(e, u) {
  const pagina = e.request.mode == "navigate", thuis = pagina && /^\/(?:index\.html)?$/.test(u.pathname), sleutel = thuis ? "./" : u.pathname;
  const bak = u.pathname.startsWith("/prijzen/") ? PRIJZEN : APP;
  // Deze bestanden krijgen een andere naam als de inhoud verandert (zie scraper/verschil.py): wat al op de telefoon staat, is dus goed
  if (/^\/prijzen\/(?:basis|nieuw)\//.test(u.pathname) && e.request.cache != "reload") { const b = await caches.open(bak).then(c => c.match(sleutel)).catch(() => {}); if (b) return b; }
  const net = fetch(e.request).then(a => {
    if (a.ok && a.type == "basic" && !a.redirected) { const b = a.clone(), klaar = caches.open(bak).then(c => c.put(sleutel, b)).catch(() => {}); try { e.waitUntil(klaar); } catch (x) {} }
    return a;
  });
  const oud = () => caches.open(bak).then(c => c.match(sleutel));
  // Is het bereik heel traag, dan wachten we op de app zelf en op de datum van de prijzen niet langer dan vier tellen
  if (pagina || u.pathname == "/prijzen/index.json") {
    const wacht = new Promise(ok => setTimeout(async () => ok(await oud()), 4000));
    try { const a = await Promise.race([net, wacht]); if (a) return a; } catch (x) { const b = await oud(); if (b) return b; throw x; }
    return net;
  }
  try { return await net; } catch (x) { const b = await oud(); if (b) return b; throw x; }
}
