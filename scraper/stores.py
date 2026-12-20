"""Per supermarkt: haal de aanbiedingen van deze week op van de openbare aanbiedingenpagina's."""
import json
import re
from datetime import date
from urllib.parse import quote

from .common import Blocked, get, log, money, nuxt_data, parse_deal, promo, walk

MAANDEN = "jan feb mrt apr mei jun jul aug sep okt nov dec".split()


def tm(iso):
    """'2026-12-20' -> 't/m 20 dec'"""
    try:
        d = date.fromisoformat(str(iso)[:10])
        return f"t/m {d.day} {MAANDEN[d.month - 1]}"
    except ValueError:
        return ""


# ---------------- Jumbo ----------------
def jumbo(max_pages=300):
    jumbo.note = ""
    out, seen, total, empty = [], set(), None, 0
    for page in range(max_pages):
        if total is not None and page * 24 >= total:
            break
        url = "https://www.jumbo.com/producten/alle-aanbiedingen/" + (f"?offSet={page * 24}" if page else "")
        try:
            root = nuxt_data(get(url))
        except Blocked as e:  # Jumbo wil even niet meer: bewaar wat we hebben en stop netjes
            jumbo.note = f"gestopt bij pagina {page + 1}: {e}"
            break
        if root is None:
            empty += 1
            log("jumbo: geen productgegevens op", url)
            if empty >= 3:  # drie keer achter elkaar niets: dan stoppen we netjes
                jumbo.note = f"gestopt bij pagina {page + 1}: Jumbo gaf geen productgegevens meer"
                break
            continue
        if total is None:  # het totaal staat in de kop van de zoekresultaten
            for o in walk(root, lambda d: d.get("__typename") == "SearchResultPageHeader" and isinstance(d.get("count"), int)):
                total = o["count"]
                break
        new = 0
        for p in walk(root, lambda d: d.get("sku") and isinstance(d.get("price"), dict) and d.get("title")):
            if p["sku"] in seen:
                continue
            seen.add(p["sku"])
            new += 1
            pr = p["price"]
            was = (pr.get("price") or 0) / 100
            now = (pr.get("promoPrice") or 0) / 100
            promos = p.get("promotions") or []
            if not promos:
                continue
            pm = promos[0]
            text = " ".join(t.get("text", "") for t in (pm.get("tags") or []) if t)
            until = ((pm.get("durationTexts") or {}).get("shortTitle") or "")
            until = "t/m " + until.split("t/m", 1)[1].strip() if "t/m" in until else until
            # Jumbo geeft zelf de actieprijs per stuk: die is exacter dan zelf narekenen
            code = f"f{now:.2f}" if now and now < was else parse_deal(text, now, was)
            out.append(promo("jumbo", p["title"], code, text or "Aanbieding", until, key=p["sku"], now=now, was=was,
                             size=p.get("subtitle") or "", url="https://www.jumbo.com" + (p.get("link") or ""),
                             img=p.get("image") or ""))
        log(f"jumbo: pagina {page + 1}, {len(seen)} van {total or '?'} producten")
        # De volgorde kan tussen pagina's verschuiven, dus een pagina zonder nieuwe producten is geen reden om te stoppen.
        empty = empty + 1 if not new else 0
        if empty >= 3:
            jumbo.note = f"gestopt bij pagina {page + 1}: geen nieuwe producten meer"
            break
    if total and not jumbo.note:
        jumbo.note = f"{len(seen)} van {total} bekeken"
    return out


# ---------------- Albert Heijn ----------------
def _rsc_text(html):
    parts = []
    for m in re.finditer(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', html):
        try:
            parts.append(json.loads(m.group(1)))
        except json.JSONDecodeError:
            pass
    return "".join(parts)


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
    cats = _json_after(_rsc_text(html), '"bonusCategories":[')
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


# ---------------- Dirk ----------------
def dirk():
    root = nuxt_data(get("https://www.dirk.nl/aanbiedingen"))
    data = (root or {}).get("data") or {}
    groups = data.get("offers-currentOffers") or []
    out = []
    for g in groups:
        for o in g.get("offers") or []:
            until = tm(o.get("disclaimerEndDate"))
            text = o.get("bannerText") or ""
            for p in o.get("products") or o.get("articles") or []:
                info = p.get("productInformation") or {}
                now, was = money(p.get("offerPrice")), money(p.get("normalPrice"))
                code = parse_deal(text, now, was) or (f"f{now:.2f}" if now and was and now < was else "")
                label = text or (f"Nu {now:.2f}".replace(".", ",") if now else "Aanbieding")
                img = "https://web-fileserver.dirk.nl/" + quote(info["image"], safe="") + "?width=190" if info.get("image") else ""
                out.append(promo("dirk", info.get("headerText") or o.get("description"), code, label, until,
                                 key=p.get("productId"), now=now, was=was, size=info.get("packaging") or "", img=img))
    return out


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
    "aldi": {"urls": ["https://www.aldi.nl/aanbiedingen.html"]},
    "ekoplaza": {"anchor": "main article", "pages": 25, "urls": ["https://www.ekoplaza.nl/nl/aanbiedingen"]},
    "amazing": {"urls": ["https://amazingoriental.com/aanbiedingen/"]},
    "gall": {"urls": ["https://www.gall.nl/acties/"]},
    "action": {"anchor": "a[href*='/p/']", "regular": True, "pages": 30,
               "urls": ["https://www.action.com/nl-nl/weekactie/"] + [ACTION + c for c in (
                   "eten--drinken/", "persoonlijke-verzorging/", "huishouden/schoonmaakmiddelen/",
                   "huishouden/afwas---wasmiddelen/", "huishouden/toilet---keukenpapier/", "huisdieren/")]},
}

DEAL_RE = re.compile(r"(\d+\s*\+\s*\d+\s*gratis|2e\s*(voor\s*de\s*)?halve\s*prijs|2e\s*gratis|\d+\s*voor\s*€?\s*\d+([.,]\d{1,2})?|\d{1,2}\s*%\s*korting|-\s*\d{1,2}\s*%|-\s*\d{1,3}\s*cent|^voor\s*€?\s*\d)", re.I)
PRICE_RE = re.compile(r"^(?:normaal\s*)?€?\s*\d{1,3}[.,]\d{2}(\s*-\s*€?\s*\d{1,3}[.,]\d{2})?$", re.I)
SIZE_RE = re.compile(r"^(per\s|ca\.?\s)?[\d.,]+\s*(x\s*[\d.,]+\s*)?(g|gr|gram|kg|kilo|ml|cl|l|liter|stuks?|st)\b", re.I)


def parse_card(text):
    t = re.sub(r"(\d{1,3})\.\s*\|\s*(\d{2})(?!\d)", r"\1.\2", text)  # "2. | 09" -> "2.09"
    t = re.sub(r"(?:(?<=\|)|^)\s*(\d{1,3})\s*\|\s*(\d{2})\s*(?=\||$)", r" \1.\2 ", t)  # "1 | 33" -> "1.33"
    t = re.sub(r"(?:(?<=\|)|^)\s*(\d{1,3})\.\s*(?=\|)", r" \1.00 ", t)  # "59. |" -> "59.00"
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
    from .common import allowed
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


def card_store(page, store):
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
            if not new or "weekactie" in url:
                break
            page.wait_for_timeout(1500)
    out, seen = [], set()
    for c in cards:
        r = parse_card(c["text"])
        if not r:
            continue
        title, label, size, now, was = r
        if (title, now) in seen:
            continue
        seen.add((title, now))
        code = parse_deal(label, now, was)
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
            m2 = re.search(r"/product/([^/?#]+)", href)
            key = m2.group(1) if m2 else ""
        weekactie = regular and "weekactie" in (c.get("text") or "").lower()
        text = label or (f"Nu {now:.2f}".replace(".", ",") if was else ("Weekactie" if weekactie else ("" if regular else "Aanbieding")))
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
                log(f"{s}: overgeslagen ({e})")
                card_store.notes[s] = f"{type(e).__name__}: {str(e).splitlines()[0][:160]}"
            finally:
                page.close()
        b.close()
    return res
