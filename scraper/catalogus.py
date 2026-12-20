"""Het volledige assortiment van winkels die automatische bezoekers toestaan.

Werkwijze per winkel:
1. de lijst met (sub)categoriepagina's zoeken, via de sitemap of via de menu's van de site;
2. elke categoriepagina openen in een echte browser, naar beneden scrollen en op "Meer weergeven" klikken
   tot alle producten er staan;
3. de productkaartjes uitlezen (zelfde lezer als voor de aanbiedingen).

Rustig en netjes: robots.txt wordt gerespecteerd, er zit een pauze tussen pagina's, en bij een blokkade
(status 401/403/429) stopt de winkel meteen. Elke run heeft een tijdslimiet per winkel; wat niet af komt,
gaat de volgende keer verder (de oudste pagina's eerst). Zo maakt het niet uit hoe lang een volledige ronde duurt.

Gebruik:  python -m scraper.catalogus jumbo        (één winkel; schrijft site/catalogus/jumbo.json)
"""
import json
import os
import re
import sys
import time
from urllib.parse import urljoin, urlparse

from .common import Blocked, allowed, log, previous, DELAY, SLOW
from .stores import CARD_JS, SCROLL_JS, parse_card

OUT = os.path.join(os.path.dirname(__file__), "..", "site", "catalogus")
MINUTES = float(os.environ.get("CATALOGUS_MINUTEN", "150"))   # tijd per winkel per run
KEEP_DAYS = 21                                                 # producten die zo lang niet gezien zijn, vervallen

# Per winkel: waar de categorieën te vinden zijn en hoe de productkaartjes eruitzien.
#   start + cat + leaf : beginpagina, links naar hoofdcategorieën (cat) en subcategorieën (leaf)
#   sitemap + leaf     : subcategorieën uit de sitemap; leaf="leaves" = de diepste categorieën
#   offset             : één lange productlijst met ?offSet=0, 24, 48, ...
#   anchor             : CSS-selector van één productkaartje (anders zoekt de lezer zelf naar prijzen)
STORES = {
    "jumbo": {"offset": "https://www.jumbo.com/producten/?offSet={n}", "step": 24, "max": 30000,
              "anchor": "article", "scroll": False},
    "dirk": {"start": "https://www.dirk.nl/boodschappen",
             "cat": r"^https://www\.dirk\.nl/boodschappen/[^/?#]+$",
             "leaf": r"^https://www\.dirk\.nl/boodschappen/[^/?#]+/[^/?#]+$", "anchor": "article"},
    "dekamarkt": {"start": "https://www.dekamarkt.nl/producten",
                  "cat": r"^https://www\.dekamarkt\.nl/producten/[^/?#]+$",
                  "leaf": r"^https://www\.dekamarkt\.nl/producten/[^/?#]+/[^/?#]+$", "anchor": "article"},
    "poiesz": {"start": "https://webwinkel.poiesz-supermarkten.nl/boodschappen",
               "cat": r"^https://webwinkel\.poiesz-supermarkten\.nl/boodschappen/(?!populaire)[^/?#]+$",
               "leaf": r"^https://webwinkel\.poiesz-supermarkten\.nl/boodschappen/[^/?#]+/[^/?#]+$",
               "anchor": ".product-card"},
    "spar": {"start": "https://www.spar.nl/boodschappen/",
             "cat": r"^https://www\.spar\.nl/boodschappen/[^/?#]+/$",
             "leaf": r"^https://www\.spar\.nl/boodschappen/[^/?#]+/[^/?#]+/$", "page": "p"},
    "vomar": {"sitemap": "https://www.vomar.nl/sitemap.xml",
              "leaf": r"^https://www\.vomar\.nl/producten/[^/?#]+/[^/?#]+$", "anchor": ".product-card"},
    "plus": {"sitemap": "https://www.plus.nl/ECP_Sitemap_Engine/rest/Sitemap/category", "leaf": "leaves",
             "within": r"^https://www\.plus\.nl/producten/"},
    "hoogvliet": {"sitemap": "https://hoogvliet.nl/sitemap-catalog.xml", "leaf": "leaves", "min_depth": 2},
    "ekoplaza": {"start": "https://www.ekoplaza.nl/nl/categorieen",
                 "cat": r"^https://www\.ekoplaza\.nl/nl/categorieen/[^/?#]+$",
                 "leaf": r"^https://www\.ekoplaza\.nl/nl/categorieen/[^/?#]+/[^/?#]+$",
                 "anchor": "main article"},
    "lidl": {"pages": ["https://www.lidl.nl/h/groenten-fruit/h10071012", "https://www.lidl.nl/h/vlees-gevogelte/h10095752",
                       "https://www.lidl.nl/h/kaas-zuivel-eieren/h10095761", "https://www.lidl.nl/h/ontbijtgranen-broodbeleg/h10096153",
                       "https://www.lidl.nl/h/dranken/h10071022", "https://www.lidl.nl/h/wijn-bier-sterke-drank/h10096268"]},
}

MORE_RE = r"^\s*(meer weergeven|meer tonen|toon meer( producten)?|meer producten( tonen| laden)?|laad meer|meer laden|load more|bekijk meer producten)\s*$"
MORE_JS = r"""
(re) => {
  const r = new RegExp(re, 'i');
  const b = [...document.querySelectorAll('button, a[role=button]')].find(e => r.test(e.innerText || '') && e.offsetParent !== null && !e.disabled
    && !e.closest('[id*=ookie],[class*=ookie],[id*=Cybot],[class*=consent],[id*=consent],dialog,[role=dialog]'));
  if (!b) return false;
  b.scrollIntoView({block: 'center'}); b.click(); return true;
}
"""
LINKS_JS = "() => [...document.querySelectorAll('a[href]')].map(a => a.href.split('#')[0].split('?')[0])"


# ---------------- categorieën vinden ----------------
def _sitemap_urls(page, url):
    resp = page.goto(url, wait_until="domcontentloaded", timeout=60000)
    if resp is not None and resp.status in (401, 403, 429):
        raise Blocked(f"{url} gaf status {resp.status}")
    text = resp.text() if resp is not None else page.content()
    return [u.replace("&amp;", "&") for u in re.findall(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\s\]]+)", text)]


def leaves_of(urls, min_depth=1):
    """De diepste categorieën: pagina's waar geen andere pagina onder hangt."""
    clean = sorted({u.rstrip("/") for u in urls})
    out = []
    for i, u in enumerate(clean):
        depth = len([p for p in urlparse(u).path.split("/") if p])
        if depth < min_depth:
            continue
        if i + 1 < len(clean) and clean[i + 1].startswith(u + "/"):
            continue
        out.append(u)
    return out


def _goto(page, url):
    if not allowed(url):
        raise Blocked(f"robots.txt staat {url} niet toe")
    resp = page.goto(url, wait_until="domcontentloaded", timeout=60000)
    if resp is not None and resp.status in (401, 403, 429):
        raise Blocked(f"{url} gaf status {resp.status}")
    page.wait_for_timeout(2500)
    return resp


def categories(page, cfg):
    if "pages" in cfg:
        return list(cfg["pages"])
    if "offset" in cfg:
        return []
    if "sitemap" in cfg:
        urls = _sitemap_urls(page, cfg["sitemap"])
        if cfg.get("within"):
            urls = [u for u in urls if re.match(cfg["within"], u)]
        if cfg["leaf"] == "leaves":
            # bij Hoogvliet staan producten (1 niveau diep) en categorieën door elkaar
            return leaves_of([u for u in urls if len([p for p in urlparse(u).path.split("/") if p]) >= cfg.get("min_depth", 1)],
                             cfg.get("min_depth", 1))
        return sorted({u for u in urls if re.match(cfg["leaf"], u)})
    _goto(page, cfg["start"])
    cats = sorted({u for u in page.evaluate(LINKS_JS) if re.match(cfg["cat"], u)})
    out = []
    for c in cats:
        time.sleep(DELAY)
        try:
            _goto(page, c)
        except Blocked:
            raise
        except Exception as e:
            log(f"  {c} overgeslagen ({str(e).splitlines()[0][:80]})")
            continue
        sub = sorted({u for u in page.evaluate(LINKS_JS) if re.match(cfg["leaf"], u) and u.startswith(c.rstrip("/") + "/")})
        out.extend(sub or [c])   # geen subcategorieën: dan de hoofdcategorie zelf
    return sorted(set(out))


# ---------------- één categoriepagina uitlezen ----------------
def read_page(page, url, cfg):
    _goto(page, url)
    last, same = None, 0
    for _ in range(150 if cfg.get("scroll", True) else 0):
        h = page.evaluate(SCROLL_JS)
        clicked = page.evaluate(MORE_JS, MORE_RE)
        page.wait_for_timeout(1200 if clicked else 800)
        same = 0 if h != last else same + 1   # niets nieuws erbij (ook niet na klikken): klaar
        if same >= 3:
            break
        last = h
    cards = page.evaluate(CARD_JS, cfg.get("anchor"))
    if not cards and cfg.get("anchor"):   # kaartjes zien er anders uit dan verwacht: laat de lezer zelf zoeken
        cards = page.evaluate(CARD_JS, None)
    return cards


def to_item(card, page_url):
    r = parse_card(card["text"])
    if not r:
        return None
    title, label, size, now, was = r
    first = card["text"].split("|")[0].strip()
    if first.isupper() and len(first) > 1 and first.lower() not in title.lower():   # merknaam in hoofdletters (Lidl)
        title = first.title() + " " + title
    href = card.get("href") or ""
    return {"n": title, "p": was or now, "now": now if was else 0, "l": label, "z": size,
            "u": href, "i": card.get("img") or "", "pg": page_url, "t": int(time.time())}


# ---------------- één winkel ----------------
def load_state(store):
    old = previous(f"catalogus/{store}.json") or {}
    return {"pages": old.get("pages") or {}, "items": old.get("items") or {}, "cursor": old.get("cursor") or 0}


def run_store(store, minutes=MINUTES):
    from playwright.sync_api import sync_playwright
    cfg = STORES[store]
    st = load_state(store)
    end = time.time() + minutes * 60
    done = blocked = 0
    note = ""
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        ctx = b.new_context(locale="nl-NL", viewport={"width": 1280, "height": 1000})
        page = ctx.new_page()
        try:
            if "offset" in cfg:   # één lange lijst: verder waar we de vorige keer waren
                start = int(st.get("cursor") or 0)
                if start >= cfg["max"]:
                    start = 0
                pages = [cfg["offset"].format(n=n) for n in range(start, cfg["max"], cfg["step"])]
            else:
                pages = categories(page, cfg)
                pages.sort(key=lambda u: st["pages"].get(u, 0))   # nooit of lang geleden bezocht eerst
            log(f"{store}: {len(pages)} categoriepagina's")
            empty_run = 0
            for url in pages:
                if time.time() > end:
                    note = "tijd op, volgende keer verder"
                    break
                time.sleep(SLOW.get(urlparse(url).netloc, DELAY))
                try:
                    cards = read_page(page, url, cfg)
                    if cfg.get("page") and cards:   # volgende pagina's: ?p=2, ?p=3, ... tot er niets nieuws meer komt
                        hrefs = {c.get("href") for c in cards}
                        for n in range(2, 80):
                            time.sleep(SLOW.get(urlparse(url).netloc, DELAY))
                            more = [c for c in read_page(page, f"{url}?{cfg['page']}={n}", cfg) if c.get("href") not in hrefs]
                            if not more:
                                break
                            hrefs.update(c.get("href") for c in more)
                            cards += more
                except Blocked:
                    raise
                except Exception as e:
                    log(f"  {url} overgeslagen ({str(e).splitlines()[0][:80]})")
                    continue
                items = [it for it in (to_item(c, url) for c in cards) if it]
                st["pages"][url] = int(time.time())
                for k in [k for k, v in st["items"].items() if v.get("pg") == url]:
                    del st["items"][k]
                for it in items:
                    st["items"][it["u"] or f"{it['n']}|{it['z']}"] = it
                done += 1
                if "offset" in cfg:
                    n = int(re.search(r"(\d+)$", url).group(1))
                    st["cursor"] = n + cfg["step"]
                    empty_run = empty_run + 1 if not items else 0
                    if empty_run >= 2:   # einde van de lijst: volgende keer weer vooraan beginnen
                        st["cursor"] = 0
                        note = "hele lijst rond"
                        break
                if done % 25 == 0:
                    log(f"  {store}: {done} pagina's, {len(st['items'])} producten")
        except Blocked as e:
            blocked = 1
            note = f"gestopt: {e}"
        finally:
            b.close()
    cutoff = time.time() - KEEP_DAYS * 86400
    st["items"] = {k: v for k, v in st["items"].items() if v.get("t", 0) >= cutoff}
    st["date"] = time.strftime("%Y-%m-%d")
    st["note"] = f"{len(st['items'])} producten; {done} pagina's bijgewerkt" + (f"; {note}" if note else "")
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, f"{store}.json"), "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, separators=(",", ":"))
    log(f"{store}: {st['note']}")
    return 2 if blocked and not done else 0


if __name__ == "__main__":
    rc = 0
    for s in sys.argv[1:] or list(STORES):
        rc = max(rc, run_store(s))
    sys.exit(0)
