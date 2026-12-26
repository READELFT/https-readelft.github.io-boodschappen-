// Foto van een kassabon -> winkel, datum, producten, korting en totaal. Voor bonnen die de telefoon zelf niet goed kan lezen (gekreukt, vaag).
// Alleen als iemand daar zelf ja op zegt. Met de gratis Workers AI van Cloudflare. De app vraagt het drie keer met een andere bewerking van de foto, en gelooft alleen wat twee keer hetzelfde is en optelt tot het totaal.
// Privacy: we bewaren niets. Geen foto, geen antwoord, geen IP-adres.
//
// POST /api/bon     één tot zes regels "data:image/jpeg;base64,..." van dezelfde bon -> {b: {winkel, datum, totaal, regels: [[naam, aantal, bedrag], ...], korting: [[naam, bedrag], ...], statiegeld}}
// Mistral is getest en eruit gehaald: die verzon bij een vage foto een hele bon.
const MODEL = "@cf/google/gemma-4-26b-a4b-it";

const VRAAG = `This is a receipt from a Dutch supermarket. If there is more than one photo, they all show the SAME receipt: parts of it, or close-ups. Combine them, use the sharpest photo for each line, and list each product once. A close-up can show only the names (left side) or only the amounts (right side): pair them line by line, from top to bottom. If you cannot tell which amount belongs to a product, write ? for it. The paper can be crumpled.
Copy the receipt as lines, exactly in this form, with nothing before or after:
SHOP|name of the shop
DATE|dd-mm-yyyy
ITEM|product name as printed|quantity|amount
DISCOUNT|text as printed|amount
DEPOSIT|amount
TOTAL|amount
Rules: one ITEM line for every product, from top to bottom. amount = the amount at the end of that product's line, for all pieces together, with a dot: 2.99. quantity = 1 unless the receipt prints another quantity. A line such as 2 x 1,05 belongs to the product next to it. DISCOUNT for korting, bonus, actie, voordeel: amount without a minus sign. DEPOSIT for statiegeld or emballage; returned bottles are negative. TOTAL = the amount to pay (Totaal), not the subtotal and not the VAT table.
Copy what is printed. Never change an amount to make the sum fit, and never invent a product. If an amount cannot be read, write ? for it. Do not copy payment details, card numbers or names of people. If this is not a receipt, write only: GEEN`;

const antwoord = (d, s = 200) => new Response(JSON.stringify(d), { status: s, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" } });
const kort = (x, n) => String(x ?? "").replace(/[\u0000-\u001f<>]/g, " ").replace(/\s+/g, " ").trim().slice(0, n);
const geld = x => { const m = String(x ?? "").replace(/[€\s]|eur/gi, "").replace(",", ".").match(/^(-?)(\d{1,4}(?:\.\d{1,2})?)(-?)$/); return m ? +((m[1] || m[3] ? -1 : 1) * m[2]).toFixed(2) : null; };

// Ruim genoeg voor een grote organisatie, waar alle teams vaak hetzelfde internetadres hebben
const teller = new Map();
function teveel(ip, nu = Date.now()) {
  const l = (teller.get(ip) || []).filter(t => nu - t < 36e5);
  if (l.length >= 900 || l.filter(t => nu - t < 6e4).length >= 90) return true;
  l.push(nu);
  teller.set(ip, l);
  if (teller.size > 2000) teller.delete(teller.keys().next().value);
  return false;
}

export function lees(t) {
  const b = { winkel: "", datum: "", totaal: 0, regels: [], korting: [], statiegeld: 0 };
  for (const x of String(t || "").split("\n")) {
    const d = x.replace(/^[\s\-*`]+/, "").split("|").map(y => y.trim()), w = d[0].toUpperCase();
    if (w == "SHOP") b.winkel = kort(d[1], 40);
    else if (w == "DATE") { const m = (d[1] || "").match(/^(\d{1,2})[-\/.](\d{1,2})[-\/.](20\d\d)$/); if (m) b.datum = `${m[3]}-${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")}`; }
    else if (w == "TOTAL") b.totaal = Math.max(0, geld(d.at(-1)) || 0);
    else if (w == "DEPOSIT") b.statiegeld = +(b.statiegeld + (geld(d.at(-1)) || 0)).toFixed(2);
    else if (w == "DISCOUNT") { const v = Math.abs(geld(d.at(-1)) || 0); if (v) b.korting.push([kort(d[1], 60), v]); }
    else if (w == "ITEM" && d.length >= 3 && b.regels.length < 120) { const n = kort(d[1], 60).replace(/\d{9,}/g, ""), v = geld(d.at(-1)), q = d.length > 3 ? parseInt(d[2], 10) : 1; if (/^\W*(retour\s*)?(statiegeld|emballage)/i.test(n)) b.statiegeld = +(b.statiegeld + (v || 0)).toFixed(2); // soms staat statiegeld tussen de producten
      else if (v < 0) b.korting.push([n, -v]);
      else if (n.length > 1) b.regels.push([n, q > 0 && q < 100 ? q : 1, v === null ? 0 : v]); }
  }
  // "UW VOORDEEL 3,57" is de optelling van de kortingen erboven, geen extra korting
  b.korting = b.korting.filter(([n, v], i) => { const o = b.korting.filter((x, k) => k != i).reduce((a, x) => a + x[1], 0); return !(/voordeel|bespaar|totaal/i.test(n) && Math.abs(o - v) < .006); });
  return b;
}

export async function onRequestPost({ request, env }) {
  const u = new URL(request.url);
  let van = "";
  try { van = new URL(request.headers.get("origin") || "").host; } catch (e) { /* geen herkomst */ }
  if (van !== u.host) return antwoord({ fout: "herkomst" }, 403);
  if (!env.AI) return antwoord({ fout: "ai" }, 503);
  if (+(request.headers.get("content-length") || 0) > 5e6) return antwoord({ fout: "groot" }, 413);
  if (teveel(request.headers.get("cf-connecting-ip") || "")) return antwoord({ fout: "druk" }, 429);
  const f = (await request.text()).split("\n").slice(0, 6);
  if (!f.every(x => /^data:image\/jpeg;base64,[A-Za-z0-9+/]{100,}/.test(x.slice(0, 200)))) return antwoord({ fout: "foto" }, 400);
  const x = { messages: [{ role: "user", content: [{ type: "text", text: VRAAG }, ...f.map(url => ({ type: "image_url", image_url: { url } }))] }], max_tokens: 3000, temperature: 0, chat_template_kwargs: { enable_thinking: false } };
  try {
    const r = await env.AI.run(MODEL, x);
    const u = r?.usage || {}; // u = hoeveel de AI hiervoor nodig had (in, uit), om de kosten te kunnen meten
    return antwoord({ b: lees(r?.choices?.[0]?.message?.content ?? r?.response ?? ""), u: [u.prompt_tokens || 0, u.completion_tokens || 0] });
  } catch (e) {
    return /neuron|daily free|allocation|\b4006\b/i.test(String(e?.message || e)) ? antwoord({ fout: "op" }, 429) : antwoord({ fout: "ai" }, 502);
  }
}

export const onRequest = () => antwoord({ fout: "alleen POST" }, 405);
