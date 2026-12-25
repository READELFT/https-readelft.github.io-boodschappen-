// Foto van een prijslijst, kassabon, kassascherm of prijskaartjes -> alle producten met hun prijs. Voor winkeliers (site/mijn-winkel.html). Met de gratis Workers AI van Cloudflare.
// De pagina vraagt elke foto aan twee verschillende modellen (m=0 en m=1). Alleen een prijs die ze allebei zien, telt als goed; de rest kijkt de winkelier na.
// Privacy: we bewaren niets. Geen foto, geen antwoord, geen IP-adres.
//
// POST /api/prijslijst?m=0   data:image/jpeg;base64,...   -> {r: [[naam, maat, prijs, barcode, nederlands], ...]}
// POST /api/prijslijst?m=0   ["Kuru fasulye", ...]        -> {w: ["witte bonen", ...]}   het Nederlandse woord waar klanten op zoeken
const MODELLEN = ["@cf/google/gemma-4-26b-a4b-it", "@cf/mistralai/mistral-small-3.1-24b-instruct"];

const LIJST = `The photo shows prices of a small food shop in the Netherlands: a price list, a till report, a till screen, a receipt or shelf labels. Copy EVERY product with its selling price, from top to bottom.
Write one product per line, exactly in this form, with nothing before or after the list:
name|size|price|barcode|dutch
name = the product name as printed, in the same language and letters. Do not translate or correct it. Leave the size out.
size = the size or unit if printed, like 500 g, 1 kg, 1 l, 6 x 200 ml, per stuk. Otherwise empty.
price = the selling price for customers, with a dot: 1.49. If there is a purchase price (inkoop, alis) and a selling price (verkoop, satis), take the selling price. On a receipt line with a quantity, take the price of one. If you cannot read it with certainty, leave it empty. Never guess a price.
barcode = the 8 to 14 digit barcode if printed. Otherwise empty.
dutch = the plain Dutch word people would type to find this product, one to three words, such as: witte bonen, rode linzen, yoghurt, zonnebloemolie. Use the plural for loose fruit and vegetables: uien, tomaten, bananen. Empty if you do not know what it is.
Skip totals, VAT, discounts, payments, dates, shop names and headings. If there are no products with prices, write only: GEEN`;

const WOORD = l => `These are product names from a small food shop in the Netherlands, often Turkish, Arabic, Polish or shortened. For each one, give the plain Dutch word people would type to find it, one to three words, such as: witte bonen, rode linzen, yoghurt, zonnebloemolie. Use the plural for loose fruit and vegetables: uien, tomaten, bananen. The answer must be Dutch, never Turkish, Polish or English. Write one line per product as number|word and nothing else. Leave the word empty if you do not know what it is.
${l.map((x, i) => `${i + 1}|${x}`).join("\n")}`;

const antwoord = (d, s = 200) => new Response(JSON.stringify(d), { status: s, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" } });
const kort = (x, n) => String(x ?? "").replace(/[\u0000-\u001f<>]/g, " ").replace(/\s+/g, " ").trim().slice(0, n);

// Niet meer dan 30 vragen per minuut en 200 per uur vanaf één plek. Staat alleen even in het geheugen.
const teller = new Map();
function teveel(ip, nu = Date.now()) {
  const l = (teller.get(ip) || []).filter(t => nu - t < 36e5);
  if (l.length >= 200 || l.filter(t => nu - t < 6e4).length >= 30) return true;
  l.push(nu);
  teller.set(ip, l);
  if (teller.size > 2000) teller.delete(teller.keys().next().value);
  return false;
}

export function regels(t) {
  const uit = [];
  for (const x of String(t || "").split("\n")) {
    const d = x.replace(/^[\s\-*|]*(?=[^|\s])/, "").split("|");
    if (d.length < 3) continue;
    const naam = kort(d[0], 60), p = d[2].replace(/[€\s]/g, "").replace(",", "."), ean = (d[3] || "").replace(/\D/g, "");
    if (naam.length < 2 || /^name$/i.test(naam) || !/\p{L}{2}/u.test(naam)) continue;
    const prijs = /^\d{1,3}(\.\d{1,2})?$/.test(p) && +p >= .05 && +p <= 500 ? +(+p).toFixed(2) : 0;
    uit.push([naam, kort(d[1], 20), prijs, /^\d{8,14}$/.test(ean) ? ean : "", kort(d[4], 40).toLowerCase()]);
    if (uit.length >= 150) break;
  }
  return uit;
}

export async function onRequestPost({ request, env }) {
  const u = new URL(request.url);
  let van = "";
  try { van = new URL(request.headers.get("origin") || "").host; } catch (e) { /* geen herkomst */ }
  if (van !== u.host) return antwoord({ fout: "herkomst" }, 403);   // alleen vanaf onze eigen site
  if (!env.AI) return antwoord({ fout: "ai" }, 503);
  if (+(request.headers.get("content-length") || 0) > 15e5) return antwoord({ fout: "groot" }, 413);
  if (teveel(request.headers.get("cf-connecting-ip") || "")) return antwoord({ fout: "druk" }, 429);
  const t = await request.text(), model = MODELLEN[u.searchParams.get("m") == "1" ? 1 : 0];
  let inhoud, namen = null;
  if (/^data:image\/jpeg;base64,[A-Za-z0-9+/]{500,}/.test(t.slice(0, 600))) inhoud = [{ type: "text", text: LIJST }, { type: "image_url", image_url: { url: t } }];
  else {
    try { namen = JSON.parse(t).slice(0, 60).map(x => kort(x, 60)); } catch (e) { return antwoord({ fout: "foto" }, 400); }
    if (!namen.length) return antwoord({ w: [] });
    inhoud = WOORD(namen);
  }
  const x = { messages: [{ role: "user", content: inhoud }], max_tokens: namen ? 900 : 4000, temperature: 0 };
  if (model.includes("gemma")) x.chat_template_kwargs = { enable_thinking: false };
  try {
    const r = await env.AI.run(model, x), uit = r?.choices?.[0]?.message?.content ?? r?.response ?? "";
    if (!namen) return antwoord({ r: regels(uit) });
    const w = namen.map(() => "");
    for (const y of String(uit).split("\n")) { const m = y.match(/^\s*(\d+)\s*\|\s*(.*)$/); if (m && w[m[1] - 1] === "") w[m[1] - 1] = kort(m[2].replace(/.*\|/, ""), 40).toLowerCase(); }
    return antwoord({ w });
  } catch (e) {
    const m = String(e?.message || e);
    return /neuron|daily free|allocation|\b4006\b/i.test(m) ? antwoord({ fout: "op" }, 429) : antwoord({ fout: "ai" }, 502);
  }
}

export const onRequest = () => antwoord({ fout: "alleen POST" }, 405);
