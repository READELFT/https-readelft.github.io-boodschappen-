"""Gedeelde hulpmiddelen: beleefd ophalen, robots.txt, Nuxt-data uitpakken, aanbiedingen herkennen."""
import json
import os
import re
import sys
import time
import urllib.robotparser
from urllib.parse import urlparse

import requests

USER_AGENT = os.environ.get(
    "SCRAPER_USER_AGENT",
    "Mozilla/5.0 (compatible; BoodschappenVergelijker/1.0; prive prijsvergelijker)",
)
DELAY = float(os.environ.get("SCRAPER_DELAY", "1.5"))  # seconden tussen verzoeken per winkel

# Sommige winkels willen dat we rustiger aan doen: daar wachten we langer tussen pagina's
SLOW = {"www.jumbo.com": float(os.environ.get("JUMBO_DELAY", "4")), "www.kruidvat.nl": 2.5}

_session = requests.Session()
_session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "nl-NL,nl;q=0.9"})
_robots = {}
_last = {}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def allowed(url):
    """Respecteer robots.txt van de winkel."""
    host = urlparse(url).scheme + "://" + urlparse(url).netloc
    if host not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            r = _session.get(host + "/robots.txt", timeout=20)
            rp.parse(r.text.splitlines() if r.ok else [])
        except requests.RequestException:
            rp.parse([])
        _robots[host] = rp
    return _robots[host].can_fetch(USER_AGENT, url)


class Blocked(Exception):
    """De winkel wil niet dat we deze pagina ophalen. We stoppen dan netjes."""


def get(url):
    if not allowed(url):
        raise Blocked(f"robots.txt staat {url} niet toe")
    host = urlparse(url).netloc
    wait = SLOW.get(host, DELAY) - (time.time() - _last.get(host, 0))
    if wait > 0:
        time.sleep(wait)
    _last[host] = time.time()
    r = _session.get(url, timeout=40)
    if r.status_code in (401, 403, 429):
        raise Blocked(f"{url} gaf status {r.status_code}")
    r.raise_for_status()
    return r.text


# ---------- Nuxt (__NUXT_DATA__) ----------
_WRAPPERS = {"Ref", "Reactive", "ShallowRef", "ShallowReactive", "EmptyRef", "EmptyShallowRef", "NuxtError", "Island"}


def nuxt_data(html):
    m = re.search(r'<script[^>]*id="__NUXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return None
    arr = json.loads(m.group(1))
    memo = {}
    sys.setrecursionlimit(max(10000, sys.getrecursionlimit()))

    def h(i):
        if not isinstance(i, int) or isinstance(i, bool):
            return i
        if i < 0:
            return None
        if i in memo:
            return memo[i]
        v = arr[i]
        if isinstance(v, list):
            if v and isinstance(v[0], str) and v[0] in _WRAPPERS:
                r = h(v[1]) if len(v) > 1 else None
                memo[i] = r
                return r
            if v and isinstance(v[0], str) and v[0] in ("Set", "Map", "Date", "BigInt", "RegExp", "null"):
                memo[i] = None
                return None
            out = []
            memo[i] = out
            out.extend(h(x) for x in v)
            return out
        if isinstance(v, dict):
            o = {}
            memo[i] = o
            for k, x in v.items():
                o[k] = h(x)
            return o
        memo[i] = v
        return v

    return h(0)


def walk(o, test, depth=0, seen=None):
    """Zoek alle dicts in een boom die aan test() voldoen."""
    seen = seen if seen is not None else set()
    if depth > 30 or id(o) in seen:
        return
    if isinstance(o, dict):
        seen.add(id(o))
        if test(o):
            yield o
            return
        for v in o.values():
            yield from walk(v, test, depth + 1, seen)
    elif isinstance(o, list):
        seen.add(id(o))
        for v in o:
            yield from walk(v, test, depth + 1, seen)


# ---------- Aanbiedingen herkennen ----------
def money(s):
    try:
        return round(float(str(s).replace(",", ".")), 2)
    except (TypeError, ValueError):
        return 0.0


def parse_deal(text, now=0.0, was=0.0):
    """Zet een actietekst om in een korte code die de app kan narekenen.

    1+1 | 2+1 | 2e (2e halve prijs) | p25 (25% korting) | n2:3.49 (2 voor 3,49) | f1.99 (nu 1,99 per stuk)
    """
    t = (text or "").lower().replace(",", ".").replace("€", " ")
    t = re.sub(r"\s+", " ", t)
    m = re.search(r"(\d+)\s*\+\s*(\d+)\s*gratis", t)
    if m:
        return f"{m.group(1)}+{m.group(2)}"
    if re.search(r"2e\s*(?:voor\s*de\s*)?halve\s*prijs", t):
        return "2e"
    if re.search(r"2e\s*gratis", t):
        return "1+1"
    m = re.search(r"(\d+)\s*voor\s*(\d+(?:\.\d{1,2})?)", t)
    if m:
        n, p = int(m.group(1)), money(m.group(2))
        if n == 1 and p:
            return f"f{p:.2f}"
        if n > 1 and p:
            return f"n{n}:{p:.2f}"
    m = re.search(r"(\d{1,2})\s*%\s*korting", t) or re.search(r"-\s*(\d{1,2})\s*%", t)
    if m:
        return f"p{int(m.group(1))}"
    m = re.search(r"-\s*(\d{1,3})\s*cent", t)
    if m and was:
        return f"f{max(0.01, was - int(m.group(1)) / 100):.2f}"
    m = re.search(r"(?:^|\s)voor\s*(\d+\.\d{2})", t)
    if m:
        return f"f{money(m.group(1)):.2f}"
    if now and was and now < was:
        return f"f{now:.2f}"
    return ""


def unit_price(price, size):
    """Prijs per kg of liter, als de verpakking dat toelaat."""
    t = re.sub(r"^(per|ca\.?|circa)\s+", "", (size or "").lower().replace(",", ".").strip())
    try:
        m = re.match(r"^(\d+)\s*x\s*([\d.]+)\s*(kg|kilo|kilogram|g|gr|gram|l|liter|ml|milliliter|cl|centiliter)\b", t)
        if m:
            q, u = int(m.group(1)) * float(m.group(2)), m.group(3)
        else:
            m = re.match(r"^([\d.]+)\s*(kg|kilo|kilogram|g|gr|gram|l|liter|ml|milliliter|cl|centiliter)\b", t)
            if not m:
                return 0, ""
            q, u = float(m.group(1)), m.group(2)
    except ValueError:
        return 0, ""
    if q <= 0:
        return 0, ""
    if u in ("g", "gr", "gram"):
        q, u = q / 1000, "kg"
    elif u in ("kg", "kilo", "kilogram"):
        u = "kg"
    elif u in ("ml", "milliliter"):
        q, u = q / 1000, "l"
    elif u in ("cl", "centiliter"):
        q, u = q / 100, "l"
    else:
        u = "l"
    return round(price / q, 2), u


def promo(store, title, code, text, until="", key="", now=0.0, was=0.0, size="", url="", img=""):
    """Eén aanbieding in een vaste vorm."""
    return {
        "store": store, "key": str(key or ""), "title": (title or "").strip(), "size": (size or "").strip(),
        "code": code or "", "text": (text or "").strip(), "until": (until or "").strip(),
        "now": round(now or 0, 2), "was": round(was or 0, 2), "url": url or "",
        "img": img if isinstance(img, str) and img.startswith("https://") else "",
    }


def previous(name):
    """Haalt een bestand van de vorige versie van de site op. SITE_URL mag meerdere adressen bevatten
    (gescheiden door spaties); de eerste die werkt wordt gebruikt."""
    for site in os.environ.get("SITE_URL", "").replace(",", " ").split():
        try:
            r = requests.get(site.rstrip("/") + "/" + name, timeout=60)
            if r.ok:
                return r.json()
        except (requests.RequestException, ValueError):
            continue
    return None
