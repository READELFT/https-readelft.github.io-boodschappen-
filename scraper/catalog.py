"""Volledige assortimenten van winkels die niet in de open dataset van Checkjebon staan.

Alleen openbare pagina's, met respect voor robots.txt en rustig tempo (zie common.get).
"""
import html as _html
import re

from .common import Blocked, allowed, log, money, DELAY

ALDI = "https://www.aldi.nl"


def _txt(s):
    return _html.unescape(re.sub(r"<[^>]+>|<!-- -->", "", s or "")).strip()


def _one(pattern, chunk):
    m = re.search(pattern, chunk, re.S)
    return _txt(m.group(1)) if m else ""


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
        promo = _one(r'data-testid="tag-promo-label"[^>]*>(.*?)</span>', chunk)
        size = _one(r'tag__marker--salesunit"[^>]*>(.*?)</span>', chunk).replace("Inhoud:", "").strip()
        m = re.search(r'href="(https://www\.aldi\.nl/product/[^"]+)"', chunk)
        url = m.group(1) if m else ""
        m = re.search(r'src="(https://[^"]+)"', chunk)
        img = _html.unescape(m.group(1)) if m else ""
        m = re.search(r"-(\d{5,})\.html", url)
        out.append({
            "key": m.group(1) if m else "",
            "name": (brand.title() + " " + name).strip() if brand and brand.lower() not in name.lower() else name,
            "price": was if was > now else now,   # gewone prijs
            "now": now, "was": was if was > now else 0.0, "promo": promo,
            "size": size, "url": url, "img": img,
        })
    return out


def aldi_catalog(max_pages=400):
    """Loopt alle productcategorieën van aldi.nl af. Geeft (producten, statustekst).

    Via een gewone browser (Playwright): aldi.nl stuurt simpele verzoeken eindeloos door."""
    import time
    from playwright.sync_api import sync_playwright
    start = ALDI + "/producten.html"
    todo, seen, items = [start], set(), {}
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        ctx = b.new_context(locale="nl-NL", viewport={"width": 1280, "height": 1000})
        tab = ctx.new_page()
        try:
            _crawl(tab, todo, seen, items, max_pages, time)
        finally:
            b.close()
    log(f"aldi: {len(items)} producten uit {len(seen)} pagina's")
    return list(items.values()), f"{len(items)} producten uit het assortiment ({len(seen)} pagina's)"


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
                items.setdefault(it["key"] or it["url"] or it["name"], it)
            for href in re.findall(r'href="((?:https://www\.aldi\.nl)?/producten/[a-z0-9/-]+\.html)"', page):
                full = href if href.startswith("http") else ALDI + href
                if full not in seen and full not in todo:
                    todo.append(full)
    except Blocked as e:
        log(f"aldi: gestopt ({e})")
