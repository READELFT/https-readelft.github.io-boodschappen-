"""Per supermarkt: haal de aanbiedingen van deze week op van de openbare aanbiedingenpagina's."""
import json
import re
import time
from datetime import date
from urllib.parse import urlparse

from . import lezers as L
from .common import Blocked, actie_tekst, allowed, get, log, money, parse_deal, prijs_en_actie, promo, rsc_text, wachttijd

MAANDEN = "jan feb mrt apr mei jun jul aug sep okt nov dec".split()


def tm(iso):
    """'2026-12-20' -> 't/m 20 dec'"""
    try:
        d = date.fromisoformat(str(iso)[:10])
        return f"t/m {d.day} {MAANDEN[d.month - 1]}"
    except ValueError:
        return ""


def van_lezer(store, items, los="Aanbieding"):
    """Van de producten van een lezer (zie lezers.py) naar aanbiedingen. los = tekst als de winkel geen oude prijs noemt."""
    out = []
    for x in items:
        prijs, code = prijs_en_actie(x["p"], x.get("now") or 0, x.get("l"))
        if not code and not los:
            continue
        out.append(promo(store, x["n"], code, actie_tekst(code, x.get("l"), prijs) if code else los, x.get("tm"), key=x["k"], was=prijs,
                         size=x.get("z"), url=x.get("u"), img=x.get("i"), vast=True, afd=x.get("c"), ean=x.get("e")))
    return out


# ---------------- Jumbo ----------------
def jumbo(max_pages=400):
    """Alleen nodig als ons eigen assortiment van Jumbo niet van vannacht is: daar staan alle acties al in."""
    jumbo.note = ""
    items, totaal, leeg = {}, None, 0
    for n in range(max_pages):
        if totaal is not None and n * 24 >= totaal:
            break
        url = "https://www.jumbo.com/producten/alle-aanbiedingen/" + (f"?offSet={n * 24}" if n else "")
        try:
            p = L.jumbo(get(url))
        except Blocked as e:  # Jumbo wil even niet meer: bewaar wat we hebben en stop netjes
            jumbo.note = f"gestopt bij pagina {n + 1}: {e}"
            break
        nieuw = [x for x in p.items if x["k"] not in items] if p else []
        items.update((x["k"], x) for x in nieuw)
        totaal = p.totaal if p and p.totaal else totaal
        # De volgorde kan tussen pagina's verschuiven, dus één pagina zonder nieuwe producten is geen reden om te stoppen.
        leeg = 0 if nieuw else leeg + 1
        if leeg >= 3:
            jumbo.note = f"gestopt bij pagina {n + 1}: geen nieuwe producten meer"
            break
    if totaal and not jumbo.note:
        jumbo.note = f"{len(items)} van {totaal} bekeken"
    return van_lezer("jumbo", items.values(), "")


# ---------------- Albert Heijn ----------------
def _json_after(text, marker):
    i = text.find(marker)
    if i < 0:
        return None
    s = text[i + len(marker) - 1:]  # begint bij [ of {
    depth, in_s, esc = 0, False, False
    for e, c in enumerate(s):
        if in_s:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_s = False
            continue
        if c == '"':
            in_s = True
        elif c in "[{":
            depth += 1
        elif c in "]}":
            depth -= 1
            if depth == 0:
                return json.loads(s[: e + 1])
    return None


def ah(max_groups=400):
    html = get("https://www.ah.nl/bonus")
    cats = _json_after(rsc_text(html), '"bonusCategories":[')
    if not cats:
        log("ah: bonusoverzicht niet gevonden")
        return []
    promos, ids = [], set()
    for c in cats:
        for p in c.get("promotions") or []:
            if p.get("id") not in ids:
                ids.add(p.get("id"))
                promos.append(p)
    log(f"ah: {len(promos)} bonusacties")
    out, groups = [], 0
    for p in promos:
        labels = p.get("promotionLabels") or []
        text = " ".join(x for l in labels for x in (l.get("topText"), l.get("centerText"), l.get("bottomText")) if x)
        price = p.get("price") or {}
        now = money(((price.get("now") or {}).get("amount")))
        was = money(((price.get("was") or {}).get("amount")))
        code = f"f{now:.2f}" if p.get("product") and now and was and now < was else parse_deal(text, now, was)
        if text.strip().lower() == "bonus" and now and was:
            text = f"Bonus: nu {now:.2f}".replace(".", ",")
        until = tm(p.get("periodEnd"))
        prod = p.get("product")
        pimg = next((i.get("url") for i in (p.get("images") or []) if i.get("url")), "")
        if prod and prod.get("webPath"):
            m = re.search(r"/(wi\d+)/", prod["webPath"])
            out.append(promo("ah", prod.get("title") or p.get("title"), code, text, until, key=m.group(1) if m else "",
                             now=now, was=was, size=p.get("salesUnitSize") or "", url="https://www.ah.nl" + prod["webPath"], img=pimg))
            continue
        if not p.get("webPath") or groups >= max_groups:
            continue
        groups += 1
        try:
            gh = get("https://www.ah.nl" + p["webPath"])
        except Blocked as e:
            log("ah:", e)
            break
        found = list(dict.fromkeys(re.findall(r"/producten/product/(wi\d+)/([a-z0-9-]+)", gh)))
        for wi, slug in found:
            out.append(promo("ah", slug.replace("-", " "), code, text, until, key=wi,
                             url=f"https://www.ah.nl/producten/product/{wi}/{slug}"))
        if not found:  # geen losse producten gevonden: bewaar de actie zelf
            out.append(promo("ah", p.get("title"), code, text, until, now=now, was=was, url="https://www.ah.nl" + p["webPath"]))
    return out


# ---------------- Winkels waar alles precies in de broncode staat ----------------
def dirk():
    return van_lezer("dirk", L.detail_acties(get("https://www.dirk.nl/aanbiedingen"), "dirk.nl") or [])


def dekamarkt(haal):
    return van_lezer("dekamarkt", L.detail_acties(haal("https://www.dekamarkt.nl/aanbiedingen"), "dekamarkt.nl") or [])


def amazing(haal):
    return van_lezer("amazing", L.amazing(haal("https://amazingoriental.com/aanbiedingen/")))


def gall(haal):
    """De actiepagina laat er 24 zien en vervolgpagina's mogen niet van hun robots.txt. De pagina's per soort drank mogen wel."""
    uit, rij = {}, ["https://www.gall.nl/acties/"]
    for n, url in enumerate(rij):   # na de eerste pagina wordt de rij langer
        try:
            html = haal(url)
        except Blocked:
            if not uit:
                raise
            break
        if n == 0:
            rij += L.gall_soorten(html)
        for x in L.gall(html):
            uit.setdefault(x["k"], x)
    return van_lezer("gall", uit.values(), "")


BRON = {"dekamarkt": dekamarkt, "amazing": amazing, "gall": gall}


def bron_van(page):
    """Geeft een functie die de broncode van een adres ophaalt, rustig en zonder foto's, reclame en scripts te laden."""
    page.route("**/*", lambda r: r.fallback() if r.request.resource_type == "document" else r.abort())
    al = []

    def haal(url):
        if not allowed(url):
            raise Blocked(f"robots.txt staat {url} niet toe")
        for poging in (1, 2):
            if al:
                time.sleep(wachttijd(urlparse(url).netloc) * poging)
            al.append(url)
            try:
                r = page.goto(url, wait_until="domcontentloaded", timeout=90000)
            except Exception as e:
                log(f"  {url}: {str(e).splitlines()[0][:80]}")
                continue
            if r is not None and r.status in (401, 403, 429):
                raise Blocked(f"{url} gaf status {r.status}")
            if r is not None and r.status < 400:
                try:
                    return r.text()
                except Exception:   # een enkele keer is het antwoord al weg; de browser heeft de pagina dan nog wel
                    return page.content()
        return ""
    return haal


# ---------------- Winkels waar we de zichtbare kaarten lezen (met een echte browser) ----------------
CARD_JS = r"""
(anchor) => {
  const root = document.querySelector('main') || document.body;
  if (anchor) {  // winkels waar elke productkaart een link is (zoals Action)
    return [...document.querySelectorAll(anchor)].filter(a => /\d/.test(a.innerText)).map(a => {
      const im = [...a.querySelectorAll('img')].map(i => i.currentSrc || i.src || i.dataset.src || '').find(u => u.startsWith('https://'));
      const ln = a.href ? a : a.querySelector('a[href]');
      return { text: a.innerText.replace(/\s*\n\s*/g, ' | '), href: ln ? ln.href : '', img: im || '' };
    });
  }
  const isPrice = e => /^\s*€?\s*\d{1,3}[.,]\s*\d{2}\s*$/.test(e.innerText || '');
  const els = [...root.querySelectorAll('*')].filter(e => e.children.length <= 3 && isPrice(e) && !(e.parentElement && isPrice(e.parentElement)));
  const set = new Set(els), seen = new Set(), out = [];
  const n = x => { let k = 0; for (const e of x.querySelectorAll('*')) if (set.has(e)) k++; return k; };
  for (const p of els) {
    let c = p;
    const a0 = p.closest('a[href]');
    if (a0 && a0 !== root && n(a0) <= 3) c = a0;  // kaart is zelf een link: neem die hele link
    else while (c.parentElement && c.parentElement !== root) {
      if (n(c.parentElement) > 2) break;
      c = c.parentElement;
    }
    if (seen.has(c)) continue;
    seen.add(c);
    const a = c.matches('a[href]') ? c : (c.querySelector('a[href]') || c.closest('a[href]'));
    const im = [...c.querySelectorAll('img')].map(i => i.currentSrc || i.src || i.dataset.src || '').find(u => u.startsWith('https://'));
    out.push({ text: c.innerText.replace(/\s*\n\s*/g, ' | '), href: a ? a.href : '', img: im || '' });
  }
  return out;
}
"""

SCROLL_JS = r"""
() => {
  const se = document.scrollingElement || document.documentElement;
  const els = [se, ...document.querySelectorAll('*')].filter(e => e && e.scrollHeight > e.clientHeight + 200 &&
    (e === se || /(auto|scroll)/.test(getComputedStyle(e).overflowY)));
  for (const e of els) e.scrollBy(0, 2000);
  return els.map(e => Math.round(e.scrollTop) + ':' + e.scrollHeight).join(',') + '|' + document.querySelectorAll('a[href]').length;
}
"""

# Per winkel: welke pagina's, of de kaarten links zijn (anchor), en of het om gewone prijzen gaat (regular)
ACTION = "https://www.action.com/nl-nl/c/"
CARD_STORES = {
    "dekamarkt": {"urls": ["https://www.dekamarkt.nl/aanbiedingen"]},
    "hoogvliet": {"urls": ["https://www.hoogvliet.com/aanbiedingen"]},
    "plus": {"urls": ["https://www.plus.nl/aanbiedingen"]},
    "ekoplaza": {"anchor": "main article", "pages": 25, "urls": ["https://www.ekoplaza.nl/nl/aanbiedingen"]},
    "amazing": {"urls": ["https://amazingoriental.com/aanbiedingen/"]},
    "gall": {"urls": ["https://www.gall.nl/acties/"]},
    "action": {"anchor": "a[href*='/p/']", "regular": True, "pages": 30,
               "urls": [ACTION + c for c in ("eten--drinken/", "huishouden/schoonmaakmiddelen/", "huishouden/wasmiddelen/", "huishouden/toilet---keukenpapier/",
                                             "persoonlijke-verzorging/", "huisdieren/dierenvoeding/")]},   # reserve: normaal leest catalogus.py Action
}

DEAL_RE = re.compile(r"(\d+\s*\+\s*\d+\s*gratis|2e\s*(voor\s*de\s*)?halve\s*prijs|2e\s*gratis|\d+\s*voor\s*€?\s*\d+([.,]\d{1,2})?|\d{1,2}\s*%\s*korting|-\s*\d{1,2}\s*%|-\s*\d{1,3}\s*cent|^voor\s*€?\s*\d)", re.I)
PRICE_RE = re.compile(r"^(?:normaal\s*)?€?\s*\d{1,3}[.,]\d{2}(\s*-\s*€?\s*\d{1,3}[.,]\d{2})?$", re.I)
SIZE_RE = re.compile(r"^(per\s|ca\.?\s)?[\d.,]+\s*(x\s*[\d.,]+\s*)?(g|gr|gram|kg|kilo|kilogram|ml|milliliter|cl|centiliter|l|ltr|liter|stuks?|st)\b", re.I)


def parse_card(text):
    t = re.sub(r"(\d{1,3})\.\s*\|\s*(\d{2})(?!\d)", r"\1.\2", text)  # "2. | 09" -> "2.09"
    t = re.sub(r"(?:(?<=\|)|^)\s*(\d{1,3})\s*\|\s*(\d{2})\s*(?=\||$)", r" \1.\2 ", t)  # "1 | 33" -> "1.33"
    segs = [s.strip() for s in t.split("|") if s.strip()]
    prices, label, size, title = [], "", "", ""
    for s in segs:
        if PRICE_RE.match(s):
            prices.append(money(re.sub(r"[^\d.,]", "", s.split("-")[0])))
        elif DEAL_RE.search(s) and not label:
            label = s
        elif SIZE_RE.match(s) and not size:
            size = s
        elif not size and re.search(r"\s-\s*[\d.,]+\s*(g|gr|gram|kg|ml|cl|l|liter|stuks?)$", s, re.I):
            size = s.rsplit("-", 1)[1].strip()  # "Griekenland - 2.3 kg" (Ekoplaza)
    for s in segs:
        if PRICE_RE.match(s) or s == label or s == size or len(s) < 3:
            continue
        if s.isupper() or s.lower().startswith(("per ", "kg =", "l =", "van €", "bijv", "op=op", "t/m", "vanaf", "€", "normaal", "weekactie", "aanbieding")):
            continue
        if not re.search(r"[a-zA-Z]{3}", s) or re.match(r"^[\d.,]+ van 5$", s) or re.match(r"^\(\d+\)$", s):
            continue
        title = s
        break
    if not title or not prices:
        return None
    # meestal eerst de actieprijs en dan de oude prijs, soms andersom (bijv. bij webwinkels): de laagste is 'nu'
    two = prices[:2]
    now = min(two)
    was = max(two) if len(two) > 1 and max(two) > now else 0.0
    return title, label, size, now, was


def _load(page, url, anchor):
    if not allowed(url):
        raise Blocked(f"robots.txt staat {url} niet toe")
    resp = page.goto(url, wait_until="domcontentloaded", timeout=60000)
    if resp is not None and resp.status in (401, 403, 429):
        raise Blocked(f"{url} gaf status {resp.status}")
    page.wait_for_timeout(3500)
    last, same = None, 0
    for _ in range(120):  # rustig naar beneden scrollen zodat alles laadt (ook in een binnenvak, zoals bij Plus)
        h = page.evaluate(SCROLL_JS)
        page.wait_for_timeout(900)
        same = same + 1 if h == last else 0
        if same >= 3:
            break
        last = h
    return page.evaluate(CARD_JS, anchor)


# Voor de naam staat soms nog een prijs of actie: 'Per Zak 6.99 Nalys Toiletpapier', '25% Korting Hertog Jan'
VOORAF = re.compile(r"^(\d+\s*%\s*korting|(per|nu)\s+(stuk|pak|zak|fles|krat|bak|doos|kuipje|kilo|net|schaal|set|\d+\s*\w+)|\d+[.,]\d{2})\s+", re.I)


def card_store(page, store):
    if store in BRON:
        try:
            out = BRON[store](bron_van(page))
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            log(f"{store}: broncode niet te lezen ({e}), verder met de kaartjes")
            out = []
        if out:
            card_store.notes[store] = ""
            return out
        page.unroute("**/*")
    cfg = CARD_STORES[store]
    anchor, regular = cfg.get("anchor"), cfg.get("regular", False)
    cards, hrefs, diag = [], set(), []
    for url in cfg["urls"]:
        for n in range(1, cfg.get("pages", 1) + 1):
            got = _load(page, url if n == 1 else f"{url}?page={n}", anchor)
            if n == 1 and not diag:  # wat de pagina liet zien, voor als er niets uitkomt
                diag.append(f"{len(got)} kaarten op {page.url[:70]}, titel '{page.title()[:50]}'")
                if got:
                    diag.append("voorbeeld: " + got[0]["text"][:120])
            new = [c for c in got if (c.get("href") or c["text"]) not in hrefs]
            for c in new:
                hrefs.add(c.get("href") or c["text"])
            cards.extend(new)
            if not new:
                break
            page.wait_for_timeout(1500)
    out, seen = [], set()
    for c in cards:
        r = parse_card(c["text"])
        if not r or re.search(r"\balleen online\b", c["text"], re.I):   # geldt niet in de winkel
            continue
        title, label, size, now, was = r
        while VOORAF.match(title):
            title = VOORAF.sub("", title, count=1)
        if (title, now) in seen or len(title) < 3:
            continue
        seen.add((title, now))
        code = parse_deal(label, now, was) if not re.search(r"\bonline\b", label or "", re.I) else ""
        label = re.sub(r"\s*OP\s*=\s*OP\s*", " ", label or "", flags=re.I).strip()
        m = re.search(r"(\d+)\s*voor", label, re.I)
        if m and was:  # bij "2 voor 3,50" staan beide prijzen meestal voor het hele setje
            was = round(was / int(m.group(1)), 2)
        if not code and was:
            code = f"f{now:.2f}"
        key = ""
        href = c.get("href") or ""
        if store == "plus":
            m2 = re.search(r"/product/.*?-(\d+)$", href)
            key = m2.group(1) if m2 else ""
        elif store == "aldi":
            m2 = re.search(r"-(\d{5,})\.html", href)
            key = m2.group(1) if m2 else ""
        elif store == "hoogvliet":
            m2 = re.search(r"/product/[^/?#]*?-(\d{6,})(?:[/?#]|$)", href)
            key = m2.group(1) if m2 else ""
        weekactie = regular and "weekactie" in (c.get("text") or "").lower()
        text = actie_tekst(code, label, was or now) if code else ("Weekactie" if weekactie else ("" if regular else "Aanbieding"))
        out.append(promo(store, title, code, text, "", key=key, now=now, was=was, size=size, url=href, img=c.get("img") or ""))
    card_store.notes[store] = "" if out else "; ".join(diag)
    return out


card_store.notes = {}


def card_stores(stores):
    from playwright.sync_api import sync_playwright
    res = {}
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        ctx = b.new_context(locale="nl-NL", viewport={"width": 1280, "height": 1000})
        for s in stores:
            page = ctx.new_page()
            try:
                res[s] = card_store(page, s)
                log(f"{s}: {len(res[s])} aanbiedingen")
            except Exception as e:  # één winkel die faalt mag de rest niet stoppen
                fout = (str(e) or type(e).__name__).splitlines()[0][:160]
                log(f"{s}: overgeslagen ({fout})")
                card_store.notes[s] = f"{type(e).__name__}: {fout}"
            finally:
                page.close()
        b.close()
    return res
