"""Kruidvat: drogisterij-boodschappen (toiletpapier, wasmiddel, tandpasta, luiers, ...).

- De productlijst komt uit de openbare sitemap van Kruidvat (robots.txt staat die toe).
- Per product lezen we de productpagina; prijs, actie, barcode (EAN) en foto staan daarin.
- Omdat dit veel pagina's zijn, doen we dit één keer per week (maandag) in een rustig tempo.
  Op andere dagen gebruiken we de lijst van maandag, die op de website wordt bewaard (kruidvat.json).
"""
import gzip
import json
import os
import re
from datetime import date

import requests

from .common import Blocked, _session, allowed, get, log, money, parse_deal, promo

# Kruidvat en Trekpleister draaien op hetzelfde systeem. Per winkel: website en de weekdag waarop we alles ophalen.
SHOPS = {"kruidvat": ("https://www.kruidvat.nl", 0), "trekpleister": ("https://www.trekpleister.nl", 1)}
# Alleen producten die je als 'boodschappen' koopt (op basis van woorden in de productlink)
KEYWORDS = ("toiletpapier", "keukenpapier", "keukenrol", "tissue", "zakdoek", "wasmiddel", "wasverzachter", "waspoeder",
            "wascapsule", "vaatwas", "afwasmiddel", "allesreiniger", "schoonmaak", "wc-reiniger", "wc-blok", "ontkalker",
            "vuilniszak", "afvalzak", "tandpasta", "tandenborstel-", "mondwater", "flosdraad", "shampoo", "conditioner",
            "douchegel", "doucheschuim", "handzeep", "zeep", "deodorant", "scheergel", "scheerschuim", "scheermes",
            "maandverband", "inlegkruis", "tampon", "luier", "billendoek", "babydoek", "zuigelingenvoeding",
            "opvolgmelk", "peutermelk", "babyvoeding", "wattenschijf", "wattenstaaf", "zonnebrand", "bodylotion",
            "pleister", "vitamine", "drop", "snoep", "chocolade", "kauwgom", "frisdrank", "energy", "koffie", "thee")


def _get_bytes(url):
    if not allowed(url):
        raise Blocked(f"robots.txt staat {url} niet toe")
    r = _session.get(url, timeout=60)
    if r.status_code in (401, 403, 429):
        raise Blocked(f"{url} gaf status {r.status_code}")
    r.raise_for_status()
    data = r.content
    return gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data


def product_urls(limit, base):
    index = _get_bytes(base + "/sitemap.xml").decode("utf-8", "replace")
    maps = [u for u in re.findall(r"<loc>([^<]+)</loc>", index) if "Product-nl" in u]
    urls = []
    for m in maps:
        xml = _get_bytes(m.replace("&amp;", "&")).decode("utf-8", "replace")
        for u in re.findall(r"<loc>([^<]+/p/\d+)</loc>", xml):
            slug = u.rsplit("/p/", 1)[0].rsplit("/", 1)[-1]
            if any(k in slug for k in KEYWORDS):
                urls.append(u)
    urls = list(dict.fromkeys(urls))
    log(f"{base}: {len(urls)} boodschappen-producten in de sitemap, we bekijken er maximaal {limit}")
    return urls[:limit]


def _find_product(state, code):
    stack = [state]
    while stack:
        o = stack.pop()
        if isinstance(o, dict):
            if str(o.get("code")) == code and isinstance(o.get("price"), dict) and o.get("name"):
                return o
            stack.extend(o.values())
        elif isinstance(o, list):
            stack.extend(o)
    return None


def _promo_text(p):
    for key in ("topPromotion", "markdownPromotion"):
        tp = p.get(key)
        if isinstance(tp, dict):
            for f in ("description", "title", "name", "label"):
                if tp.get(f):
                    return re.sub(r"<[^>]+>", "", str(tp[f])).strip()
        elif isinstance(tp, str) and tp.strip():
            return re.sub(r"<[^>]+>", "", tp).strip()
    for pr in p.get("promotions") or []:
        if isinstance(pr, dict):
            for f in ("description", "title", "name"):
                if pr.get(f):
                    return re.sub(r"<[^>]+>", "", str(pr[f])).strip()
    return ""


def parse_product(html, url, base="https://www.kruidvat.nl"):
    m = re.search(r'<script[^>]*id="spartacus-app-state"[^>]*>(.*?)</script>', html, re.S)
    code = url.rsplit("/p/", 1)[-1]
    if not m:
        return None
    raw = m.group(1)
    try:
        state = json.loads(raw)
    except json.JSONDecodeError:  # oudere Angular-versies coderen de aanhalingstekens
        try:
            state = json.loads(raw.replace("&q;", '"').replace("&a;", "&").replace("&l;", "<").replace("&g;", ">").replace("&s;", "'"))
        except json.JSONDecodeError:
            return None
    p = _find_product(state, code)
    if not p:
        return None
    price = p.get("price") or {}
    now, was = money(price.get("value")), money(price.get("oldValue"))
    text = _promo_text(p)
    if was and now < was:  # de actieprijs staat er al: die is het exactst
        code_ = f"f{now:.2f}"
        text = text or f"Van {was:.2f} voor {now:.2f}".replace(".", ",")
    else:
        code_ = parse_deal(text, 0, 0) if text else ""
    img = ""
    for i in (p.get("images") or []) + (p.get("galleryImages") or []):
        if isinstance(i, dict) and i.get("format") in ("product", "list") and i.get("url"):
            img = i["url"] if i["url"].startswith("http") else base + i["url"]
            break
    size = ""
    for a in p.get("extendedAttributes") or []:
        if isinstance(a, dict) and a.get("code") in ("contentAmount", "content", "inhoud") and a.get("value"):
            size = str(a["value"])
    return {"name": p.get("name"), "price": was or now, "now": now, "code": code_, "text": text if code_ else "",
            "ean": str(p.get("ean") or ""), "img": img, "url": url, "size": size}


def scrape(limit, base):
    items = []
    for n, u in enumerate(product_urls(limit, base), 1):
        try:
            it = parse_product(get(u), u, base)
        except Blocked as e:
            log(f"kruidvat: gestopt ({e})")
            break
        except Exception as e:  # één kapotte pagina mag de rest niet stoppen
            log(f"kruidvat: {u} overgeslagen ({type(e).__name__})")
            continue
        if it and it["price"]:
            items.append(it)
        if n % 100 == 0:
            log(f"kruidvat: {n} pagina's, {len(items)} producten")
    return items


def kruidvat(out_dir, shop="kruidvat"):
    """Geeft (lijst met producten, statustekst)."""
    base, weekday = SHOPS[shop]
    CACHE_NAME = f"{shop}.json"
    site = os.environ.get("SITE_URL", "")
    cache = None
    if site:
        try:
            r = requests.get(site.rstrip("/") + "/" + CACHE_NAME, timeout=60)
            cache = r.json() if r.ok else None
        except (requests.RequestException, ValueError):
            cache = None
    note = f"lijst van {cache.get('fetched', '?')}" if cache else ""
    if not cache or (date.today().weekday() == weekday and cache.get("fetched") != date.today().isoformat()) or os.environ.get("KRUIDVAT_FORCE") == "1":
        try:
            items = scrape(int(os.environ.get("KRUIDVAT_MAX", "1000")), base)
            if items:
                cache, note = {"fetched": date.today().isoformat(), "items": items}, "vandaag opgehaald"
        except Exception as e:
            note = f"ophalen mislukt: {str(e)[:150]}" + (f", {note}" if note else "")
    if not cache:
        return [], f"geen producten ({note or 'onbekend'})"
    with open(os.path.join(out_dir, CACHE_NAME), "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, separators=(",", ":"))
    return cache["items"], f"{len(cache['items'])} producten ({note})"
