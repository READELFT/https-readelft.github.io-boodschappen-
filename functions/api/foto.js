// Foto van een product -> wat is het? Met Workers AI van Cloudflare.
// Kosten: niets. Elke dag zijn 10.000 "neuronen" gratis, dat zijn ongeveer 1.000 foto's. Daarna geeft Cloudflare een foutmelding tot de volgende dag (1 uur 's nachts); er komt nooit een rekening.
// Privacy: we bewaren niets. Geen foto, geen antwoord, geen IP-adres.
//
// POST /api/foto            foto=<jpeg>                 -> {merk, naam, soort, inhoud, tekst}
// POST /api/foto            foto=<jpeg>, lijst=[namen]  -> {nr:[...], lijkt:[...]}   welke van deze producten is het? (nummers vanaf 1)
const MODELLEN = ["@cf/google/gemma-4-26b-a4b-it", "@cf/google/gemma-4-26b-a4b-it", "@cf/mistralai/mistral-small-3.1-24b-instruct"];   // doet de eerste het niet, dan de volgende

const WAT = `You recognise groceries in photos for a Dutch supermarket price app. Answer with JSON only, no explanation:
{"merk":"","naam":"","soort":"","inhoud":"","tekst":""}
merk = the brand, written as it is known in the Netherlands (Coca-Cola, not Coke). Empty for loose fruit, vegetables, bread, meat and other food without a package.
naam = the product name in Dutch, as a Dutch supermarket lists it, without the brand, with type, flavour and variant. Examples: "naturel chips", "halfvolle melk", "gezeefde tomaten", "bananen", "volkorenbrood", "kipfilet".
soort = the plain Dutch word people write on a shopping list for this product, one or two words. Examples: "chips", "melk", "bananen", "brood". Use the plural for loose fruit and vegetables.
inhoud = the net content, only if you can read it on the package. Otherwise empty.
tekst = the largest words printed on the package, exactly as printed.
Food without a package counts too: loose fruit, vegetables, bread, pastries, meat, fish, cheese, eggs. Always name it. For a cooked dish, name the dish.
If there are several products, take the one that is largest or in the middle.
Only if the photo shows nothing that a supermarket sells, leave everything empty.`;

const WELKE = l => `Which product from this list is the one in the photo?
${l}
Compare the brand, the type, the flavour and the variant. Answer with JSON only: {"nr":[],"lijkt":[]}
nr = the numbers of the products that are really the same product as in the photo, best match first. They may differ in size only. Leave it empty if the brand, type or flavour is different.
lijkt = at most 3 numbers of other products from the list that come closest.`;

const antwoord = (d, s = 200) => new Response(JSON.stringify(d), { status: s, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" } });

// Niet meer dan 60 vragen per minuut en 500 per uur vanaf één plek (in een woonvorm delen veel mensen één internet). Staat alleen even in het geheugen.
const teller = new Map();
function teveel(ip, nu = Date.now()) {
  const l = (teller.get(ip) || []).filter(t => nu - t < 36e5);
  if (l.length >= 500 || l.filter(t => nu - t < 6e4).length >= 60) return true;
  l.push(nu);
  teller.set(ip, l);
  if (teller.size > 5000) teller.delete(teller.keys().next().value);
  return false;
}

const kort = (x, n) => (typeof x == "string" || typeof x == "number" ? String(x) : "").replace(/[\u0000-\u001f<>]/g, " ").replace(/\s+/g, " ").trim().slice(0, n);

function lees(t) {   // het model zet er soms ```json omheen
  const m = /\{[\s\S]*\}/.exec(t || "");
  if (!m) return null;
  try { return JSON.parse(m[0]); } catch (e) { return null; }
}

// Soms blijft de AI hangen. Is er na 4,5 tel geen antwoord, of ging het mis, dan vragen we het nog eens. Het eerste goede antwoord telt.
function vraag(env, url, tekst, max) {
  const poging = async model => {
    const x = { messages: [{ role: "user", content: [{ type: "text", text: tekst }, { type: "image_url", image_url: { url } }] }], max_tokens: max, temperature: 0 };
    if (model.includes("gemma")) x.chat_template_kwargs = { enable_thinking: false };
    const r = await env.AI.run(model, x), t = r?.choices?.[0]?.message?.content ?? r?.response, d = t && typeof t == "object" ? t : lees(t);
    if (!d) throw Error("geen antwoord");
    return d;
  };
  return new Promise(klaar => {
    let n = 0, open = 0, klok = 0, fout = "ai";
    const eind = r => { clearTimeout(klok); clearTimeout(max13); klaar(r); }, max13 = setTimeout(() => eind({ fout }), 13000);
    const volgende = () => {
      clearTimeout(klok);
      if (n >= MODELLEN.length) { if (!open) eind({ fout }); return; }
      open++;
      klok = setTimeout(volgende, 4500);
      poging(MODELLEN[n++]).then(d => eind({ d }), e => {
        const m = String(e?.message || e);
        open--;
        if (/neuron|daily free|allocation|\b4006\b/i.test(m)) return eind({ fout: "op" });   // voor vandaag op
        if (/capacity|too many requests|rate limit|\b3040\b|\b429\b/i.test(m)) fout = "druk";
        volgende();
      });
    };
    volgende();
  });
}

export async function onRequestPost({ request, env }) {
  const u = new URL(request.url);
  let van = "";
  try { van = new URL(request.headers.get("origin") || "").host; } catch (e) { /* geen herkomst */ }
  if (van !== u.host) return antwoord({ fout: "herkomst" }, 403);   // alleen vanaf onze eigen site
  if (!env.AI) return antwoord({ fout: "ai" }, 503);
  if (+(request.headers.get("content-length") || 0) > 7e5) return antwoord({ fout: "groot" }, 413);
  if (teveel(request.headers.get("cf-connecting-ip") || "")) return antwoord({ fout: "druk" }, 429);
  let foto, lijst = null;
  try {
    const f = await request.formData();
    foto = f.get("foto");
    if (f.get("lijst")) lijst = JSON.parse(f.get("lijst")).slice(0, 24).map(x => kort(x, 100));
  } catch (e) { return antwoord({ fout: "foto" }, 400); }
  if (!foto || typeof foto == "string" || foto.type !== "image/jpeg" || foto.size < 500 || foto.size > 6e5) return antwoord({ fout: "foto" }, 400);
  const b = new Uint8Array(await foto.arrayBuffer());
  let t = "";
  for (let i = 0; i < b.length; i += 8192) t += String.fromCharCode.apply(null, b.subarray(i, i + 8192));
  const url = "data:image/jpeg;base64," + btoa(t);
  const r = await vraag(env, url, lijst ? WELKE(lijst.map((x, n) => `${n + 1}. ${x}`).join("\n")) : WAT, lijst ? 90 : 220);
  if (r.fout) return antwoord({ fout: r.fout }, r.fout == "op" || r.fout == "druk" ? 429 : 502);
  if (lijst) {
    const nrs = l => [...new Set(Array.isArray(l) ? l : [])].filter(n => Number.isInteger(n) && n > 0 && n <= lijst.length).slice(0, 8);
    return antwoord({ nr: nrs(r.d.nr), lijkt: nrs(r.d.lijkt) });
  }
  return antwoord({ merk: kort(r.d.merk, 60), naam: kort(r.d.naam, 90), soort: kort(r.d.soort, 40), inhoud: kort(r.d.inhoud, 30), tekst: kort(r.d.tekst, 160) });
}

export const onRequest = () => antwoord({ fout: "alleen POST" }, 405);
