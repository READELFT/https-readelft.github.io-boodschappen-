"""Volledige assortimenten van winkels die niet in de open dataset van Checkjebon staan.

Alleen openbare pagina's, met respect voor robots.txt en rustig tempo (zie common.get).
"""
import html as _html
import re

from .afdeling import van_pad
from .common import Blocked, allowed, log, money, DELAY

ALDI = "https://www.aldi.nl"


def _txt(s):
    return _html.unescape(re.sub(r"<[^>]+>|<!-- -->", "", s or "")).strip()


def _one(pattern, chunk):
    m = re.search(pattern, chunk, re.S)
    return _txt(m.group(1)) if m else ""


def _merk(t):
    """'LAY'S' -> 'Lay's', 'TRADER JOE'S' -> 'Trader Joe's'"""
    return re.sub(r"[^\W\d_]+(?:['’][^\W\d_]+)*", lambda m: m.group(0).capitalize(), t)


def parse_aldi_tiles(page):
    """Haalt de productkaartjes uit een (categorie)pagina van aldi.nl."""
    out = []
    for chunk in page.split('<div class="product-tile"')[1:]:
        name = _one(r'class="[^"]*product-name"[^>]*>(.*?)</h2>', chunk) or _one(r'<a title="([^"]+)"', chunk)
        now = money(_one(r'tag__label--price"[^>]*>(.*?)</span>', chunk))
        if not name or not now:
            continue
        brand = _one(r'class="[^"]*brand-name"[^>]*>(.*?)</p>', chunk)
        was = money(_one(r'tag__cross-price".*?<span>(.*?)</span>', chunk))
        promo = _one(r'data-testid="[^"]*tag-promo-label"[^>]*>(.*?)</span>', chunk)   # in de browser staat er nog een nummer voor
        n = re.match(r"^(\d+)\s*voor$", promo, re.I)   # '2 VOOR' 3.00: beide prijzen zijn voor het hele setje
        size = _one(r'tag__marker--salesunit"[^>]*>(.*?)</span>', chunk).replace("Inhoud:", "").strip()
        m = re.search(r'href="(https://www\.aldi\.nl/product/[^"]+)"', chunk)
        url = m.group(1) if m else ""
        m = re.search(r'src="(https://[^"]+)"', chunk)
        img = _html.unescape(m.group(1)) if m else ""
        m = re.search(r"-(\d{5,})\.html", url)
        out.append({
            "key": m.group(1) if m else "",
            "name": (_merk(brand) + " " + name).strip() if brand and brand.lower() not in name.lower() else name,
            "price": was if was > now else now,   # gewone prijs
            "now": now, "was": was if was > now else 0.0, "promo": promo,
            "size": size, "url": url, "img": img,
        })
        if n:
            setje(out[-1], int(n.group(1)))
    return out


def setje(it, n):
    """'2 VOOR 3.00' met een doorgestreepte 3.70: één kost 1.85 en twee kosten 3.00."""
    it["code"], it["text"] = f"n{n}:{it['now']:.2f}", f"{n} voor {it['now']:.2f}".replace(".", ",")
    it["los"] = bool(it["was"])          # False = we weten niet wat één stuk kost
    it["price"] = round((it["was"] or it["now"]) / n, 2)
    it["now"], it["was"] = it["price"], 0.0


DAGEN = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
WONEN = re.compile(r"keuken|kleding|badkamer|verlichting|wonen|slapen|slaapkamer|tuin|speelgoed|sport|klussen|elektronica|kantoor|decoratie|"
                   r"reizen|auto|fiets|gereedschap|multimedia|mode|schoenen|textiel|opberg|kerstversiering", re.I)


def aldi_acties(page, vandaag=None):
    """De aanbiedingen van deze week: [(product, afdeling)]. Wat pas later in de week begint, en spullen voor in huis, slaan we over."""
    from datetime import date
    dag = (vandaag or date.today()).weekday()
    uit, geldig, eten, kop = [], True, True, ""
    for deel in re.split(r'(?=<h2(?![^>]*product-name))', page):
        m = re.match(r"<h2[^>]*>(.*?)</h2>", deel, re.S)
        if m:
            kop = _txt(m.group(1))
            d = re.match(r"^vanaf\s+(\w+)", kop, re.I)
            if d and d.group(1).lower() in DAGEN:
                geldig, eten = DAGEN.index(d.group(1).lower()) <= dag, True
            else:
                eten = not WONEN.search(kop)
        if geldig and eten:
            uit += [(it, van_pad("https://www.aldi.nl/producten/" + re.sub(r"[^a-z0-9]+", "-", kop.lower()))) for it in parse_aldi_tiles(deel)]
    return uit


def aldi_catalog(max_pages=400):
    """Loopt alle productcategorieën van aldi.nl af. Geeft (producten, statustekst).

    Via een gewone browser (Playwright): aldi.nl stuurt simpele verzoeken eindeloos door."""
    import time
    from playwright.sync_api import sync_playwright
    start = ALDI + "/producten.html"
    todo, seen, items, folder, reden = [start], set(), {}, [], ""
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        ctx = b.new_context(locale="nl-NL", viewport={"width": 1280, "height": 1000})
        tab = ctx.new_page()
        try:
            _crawl(tab, todo, seen, items, max_pages, time)
            folder, reden = _folder(tab)
        finally:
            b.close()
    n = 0
    for it, afd in folder:
        k = it["key"] or it["url"] or it["name"]
        v = items.get(k)
        if v and it.get("code") and not it["los"]:   # '2 voor 4,50' zonder prijs voor één: die staat in het assortiment
            it["price"], it["los"] = v["price"], True
        if it.get("code") and not it["los"]:
            aantal = it["code"][1:].split(":")[0]
            it.update(name=f"{it['name']} ({aantal} stuks)", price=float(it["code"].split(":")[1]), code="", text="Weekactie", size="")
        if not it.get("code") and not it["was"]:
            it["text"] = "Weekactie"
        it["afd"] = (v or {}).get("afd") or afd
        items[k] = it
        n += 1
    log(f"aldi: {len(items)} producten uit {len(seen)} pagina's, {n} aanbiedingen")
    return list(items.values()), f"{n} aanbiedingen" + (f" (gestopt: {reden})" if reden else "") + f" · {len(items)} producten uit het assortiment ({len(seen)} pagina's)"


def _folder(tab):
    """De aanbiedingen van deze week, en als het niet lukt: waarom niet. We lezen de pagina zoals de browser hem heeft;
    de kale broncode opvragen lukt bij Aldi niet altijd."""
    import time
    url, reden = ALDI + "/aanbiedingen.html", ""
    if not allowed(url):
        return [], "mag niet van robots.txt"
    for poging in range(3):
        if poging:
            time.sleep(10 * poging)
        try:
            r = tab.goto(url, wait_until="domcontentloaded", timeout=60000)
            if r is not None and r.status in (401, 403, 429):
                return [], f"{url} gaf status {r.status}"
            if r is not None and r.status >= 400:
                reden = f"status {r.status}"
                continue
            for _ in range(5):   # soms komen de kaartjes een tel later
                tab.wait_for_timeout(1000)
                uit = aldi_acties(tab.content())
                if uit:
                    return uit, ""
            reden = "geen aanbiedingen op de pagina gevonden"
        except Exception as e:
            reden = (str(e) or type(e).__name__).splitlines()[0][:80]
        log(f"aldi: aanbiedingen niet gelezen ({reden})")
    return [], reden


def _crawl(tab, todo, seen, items, max_pages, time):
    try:
        while todo and len(seen) < max_pages:
            url = todo.pop(0)
            if url in seen:
                continue
            seen.add(url)
            if not allowed(url):
                raise Blocked(f"robots.txt staat {url} niet toe")
            try:
                resp = tab.goto(url, wait_until="domcontentloaded", timeout=60000)
            except Exception as e:  # één trage pagina mag de rest niet stoppen
                log(f"aldi: {url} overgeslagen ({str(e).splitlines()[0][:80]})")
                continue
            if resp is not None and resp.status in (401, 403, 429):
                raise Blocked(f"{url} gaf status {resp.status}")
            tab.wait_for_timeout(800)
            page = tab.content()
            time.sleep(DELAY)
            for it in parse_aldi_tiles(page):
                it["afd"] = van_pad(url)
                v = items.setdefault(it["key"] or it["url"] or it["name"], it)
                if len(url) > len(v.get("van", "")) and it["afd"]:   # de diepste afdeling zegt het meest
                    v["afd"], v["van"] = it["afd"], url
            for href in re.findall(r'href="((?:https://www\.aldi\.nl)?/producten/[a-z0-9/-]+\.html)"', page):
                full = href if href.startswith("http") else ALDI + href
                if full not in seen and full not in todo:
                    todo.append(full)
    except Blocked as e:
        log(f"aldi: gestopt ({e})")
