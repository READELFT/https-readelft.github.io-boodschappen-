// Winkels uit de buurt die zelf hun prijzen invullen (spaarmand.nl/mijn-winkel). De database geeft alleen goedgekeurde winkels en prijzen van de laatste acht dagen.
// Dit tussenstation onthoudt het antwoord vijf minuten: zo hoeft niet elke bezoeker naar de database, en ziet die ook geen IP-adressen van bezoekers.
//
// GET /api/buurt -> [{i, n, a, la, lo, p: [[naam, prijs, maat, afdeling, actieprijs, tot], ...]}, ...]
const ADRES = "https://uvucjpvsrgwmxnhprivc.supabase.co/rest/v1/rpc/winkel_open";
const OPENBAAR = "sb_publishable__dNaVdluUfzf2Ujoogu82g_WhQJtPPd";   // deze sleutel is openbaar en staat ook in de app
const geef = (d, s, bewaar) => new Response(JSON.stringify(d), { status: s, headers: { "content-type": "application/json; charset=utf-8", "cache-control": bewaar ? "public, max-age=300" : "no-store" } });

export async function onRequestGet({ request, waitUntil }) {
  const sleutel = new Request(new URL("/api/buurt", request.url)), bak = typeof caches == "undefined" ? null : caches.default;
  const oud = bak && await bak.match(sleutel).catch(() => null);
  if (oud) return oud;
  try {
    const r = await fetch(ADRES, { method: "POST", headers: { apikey: OPENBAAR, "content-type": "application/json" }, body: "{}" });
    const d = r.ok ? await r.json() : null;
    if (!Array.isArray(d)) return geef([], r.status == 404 ? 200 : 503, false);
    const a = geef(d, 200, true);
    if (bak) waitUntil(bak.put(sleutel, a.clone()).catch(() => {}));
    return a;
  } catch (e) {
    return geef([], 503, false);
  }
}
