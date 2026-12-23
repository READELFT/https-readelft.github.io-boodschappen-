"""Gedeelde hulpmiddelen: beleefd ophalen, robots.txt, Nuxt-data uitpakken, aanbiedingen herkennen."""
import json
import os
import re
import sys
import time
from urllib.parse import unquote, urlparse

import requests

USER_AGENT = os.environ.get(
    "SCRAPER_USER_AGENT",
    "Mozilla/5.0 (compatible; BoodschappenVergelijker/1.0; prive prijsvergelijker)",
)
DELAY = float(os.environ.get("SCRAPER_DELAY", "1.5"))  # seconden tussen verzoeken per winkel

# Sommige winkels willen dat we rustiger aan doen: daar wachten we langer tussen pagina's
SLOW = {"www.jumbo.com": float(os.environ.get("JUMBO_DELAY", "5")), "www.kruidvat.nl": 2.5}

_session = requests.Session()
_session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "nl-NL,nl;q=0.9"})
_robots = {}
_rust = {}    # wachttijd die een winkel zelf vraagt (Crawl-delay in robots.txt)
_last = {}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def lees_robots(tekst, wij="boodschappenvergelijker"):
    """robots.txt -> (regels die voor ons gelden, gevraagde wachttijd). Kent ook de jokers * en $, net als de grote zoekmachines."""
    groepen, wie, nieuw = {}, [], True
    for regel in tekst.splitlines():
        k, _, w = regel.split("#", 1)[0].partition(":")
        k, w = k.strip().lower(), w.strip()
        if k == "user-agent":
            if nieuw:
                wie, nieuw = [], False
            wie.append(w.lower())
            groepen.setdefault(w.lower(), [])
        elif k in ("allow", "disallow", "crawl-delay"):
            nieuw = True
            for a in wie:
                if w:   # een lege Disallow betekent: alles mag
                    groepen[a].append((k, w))
    regels = groepen.get(wij, groepen.get("*", []))
    rust = 0.0
    for k, w in regels:
        if k == "crawl-delay":
            try:
                rust = max(rust, min(30.0, float(w)))
            except ValueError:
                pass
    return [(k == "allow", w) for k, w in regels if k != "crawl-delay"], rust


def mag(regels, url):
    """Mag dit adres volgens de regels? De langste regel die past, wint."""
    u = urlparse(url)
    pad = unquote(u.path or "/") + ("?" + unquote(u.query) if u.query else "")
    best = (-1, True)
    for goed, patroon in regels:
        p = unquote(patroon)
        r = "".join(".*" if c == "*" else re.escape(c) for c in p.removesuffix("$")) + ("$" if p.endswith("$") else "")
        if re.match(r, pad, re.S):
            best = max(best, (len(p), goed))   # even lang: toestaan gaat voor
    return best[1]


def allowed(url):
    """Respecteer robots.txt van de winkel."""
    u = urlparse(url)
    host = u.scheme + "://" + u.netloc
    if host not in _robots:
        tekst = ""
        for poging in range(3):
            try:
                r = _session.get(host + "/robots.txt", timeout=20)
                tekst = r.text if r.ok else ""
                if r.status_code < 500:
                    break
            except requests.TooManyRedirects:
                break
            except requests.RequestException:
                pass
            time.sleep(2 * (poging + 1))
        _robots[host], _rust[u.netloc] = lees_robots(tekst)
    return mag(_robots[host], url)


def wachttijd(host):
    """Zoveel seconden wachten we tussen twee pagina's van dezelfde winkel."""
    return max(SLOW.get(host, DELAY), _rust.get(host, 0))


class Blocked(Exception):
    """De winkel wil niet dat we deze pagina ophalen. We stoppen dan netjes."""


def get(url):
    if not allowed(url):
        raise Blocked(f"robots.txt staat {url} niet toe")
    host = urlparse(url).netloc
    wait = wachttijd(host) - (time.time() - _last.get(host, 0))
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


def rsc_text(html):
    """De gegevens die een Next.js-site (Albert Heijn, Action) in stukjes in de pagina zet, weer aan elkaar."""
    parts = []
    for m in re.finditer(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', html):
        try:
            parts.append(json.loads(m.group(1)))
        except json.JSONDecodeError:
            pass
    return "".join(parts)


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


def _komma(x):
    return f"{x:.2f}".replace(".", ",")


def stukprijs(prijs, code):
    """Wat betaal je per stuk als je precies genoeg koopt voor de actie?"""
    m = re.match(r"^(\d+)\+(\d+)$", code or "")
    if m:
        return prijs * int(m.group(1)) / (int(m.group(1)) + int(m.group(2)))
    if code == "2e":
        return prijs * 0.75
    if code and code[0] == "n":
        n, tot = code[1:].split(":")
        return float(tot) / int(n)
    if code and code[0] == "p":
        return prijs * (1 - int(code[1:]) / 100)
    if code and code[0] == "f":
        return float(code[1:])
    return prijs


def prijs_en_actie(prijs, nu, label):
    """Zet wat de winkel laat zien om in (gewone prijs, actiecode).
    Moet je er meer kopen (1+1 gratis, 2 voor 5,00, 2e halve prijs), dan telt de tekst. Anders telt de actieprijs."""
    label = label or ""
    if re.search(r"\bonline\b", label, re.I):   # geldt niet in de winkel
        return prijs, ""
    c = parse_deal(label)
    if c and (c[0] == "n" or c == "2e" or "+" in c):
        if c[0] == "n" and nu and abs(float(c.split(":")[1]) - nu) < 0.015:   # '4 voor 1,99' bij een pak van 4 dat nu 1,99 kost
            return prijs, f"f{nu:.2f}" if nu < prijs - 0.004 else ""
        if 0 < nu < prijs and abs(nu - stukprijs(prijs, c)) > 0.03:   # de prijs voor één stuk is ook lager dan eerst
            prijs = nu
        return prijs, c if stukprijs(prijs, c) < prijs - 0.004 else ""
    if 0 < nu < prijs - 0.004:
        return prijs, f"f{nu:.2f}"
    if c and stukprijs(prijs, c) < prijs - 0.004:
        return prijs, c
    return prijs, ""


def actie_tekst(code, label="", prijs=0):
    """Eén vaste schrijfwijze voor alle winkels: '2 voor 5,00', '1+1 gratis', '25% korting', 'Nu € 1,99'."""
    label = re.sub(r"\s+", " ", label or "").strip()
    if code and re.search(r"lidl plus|klantenkaart|met de app", label, re.I):
        return label
    if not code:
        return label
    m = re.match(r"^(\d+)\+(\d+)$", code)
    if m:
        return f"{m.group(1)}+{m.group(2)} gratis"
    if code == "2e":
        return "2e halve prijs"
    if code[0] == "n":
        n, tot = code[1:].split(":")
        return f"{n} voor {_komma(float(tot))}"
    if code[0] == "p":
        return f"{int(code[1:])}% korting"
    m = re.search(r"(\d{1,2})\s*%", label)
    if m and prijs and abs(1 - float(code[1:]) / prijs - int(m.group(1)) / 100) < 0.03:
        return f"{int(m.group(1))}% korting"
    return f"Nu € {_komma(float(code[1:]))}"


EENHEID = r"(kg|kilo|kilogram|kgrams?|g|gr|grm|grams?|l|ltr|liters?|ml|mill?iliters?|cl|centiliters?)\b"


def unit_price(price, size):
    """Prijs per kg of liter, als de verpakking dat toelaat."""
    t = re.sub(r"^(per|ca\.?|circa)\s+", "", (size or "").lower().replace(",", ".").strip())
    t = re.sub(r"^\d+\s*(?:stuks?|st|plakken|plakjes|porties|kopjes|zakjes)\.\s+(?=[\d.]+\s*[a-z])", "", t)   # Aldi: '6 stuks, 240 g' is samen 240 gram
    try:
        m = re.match(r"^(\d+)\s*x\s*(?:(\d+)\s*x\s*)?([\d.]+)\s*" + EENHEID, t)
        if m:
            q, u = int(m.group(1)) * int(m.group(2) or 1) * float(m.group(3)), m.group(4)
        else:
            m = re.match(r"^([\d.]+)\s*" + EENHEID, t)
            if not m:
                return 0, ""
            q, u = float(m.group(1)), m.group(2)
    except ValueError:
        return 0, ""
    if q <= 0:
        return 0, ""
    if u.startswith("k"):
        u = "kg"
    elif u.startswith("g"):
        q, u = q / 1000, "kg"
    elif u.startswith("m"):
        q, u = q / 1000, "l"
    elif u.startswith("c"):
        q, u = q / 100, "l"
    else:
        u = "l"
    return round(price / q, 2), u


_MAAT = re.compile(r"(?<![\w.,])(?:ca\.?\s*)?((?:\d+\s*x\s*)?\d+(?:[.,]\d+)?)\s*(kilogram|kilo|kg|gram|gr|g|milliliter|ml|centiliter|cl|deciliter|dl|liter|ltr|l)\b", re.I)


def maat_uit_naam(naam):
    """'Zaanse Mayonaise 750 ml' -> '750 ml'. Leeg als er geen inhoud in de naam staat."""
    t = _MAAT.findall(naam or "")
    if not t:
        return ""
    n, e = t[-1]
    e = e.lower()
    e = {"gr": "g", "gram": "g", "kilogram": "kg", "kilo": "kg", "ltr": "liter", "l": "liter", "milliliter": "ml", "centiliter": "cl"}.get(e, e)
    return f"{n} {e}" if e != "dl" else ""


def geldige_ean(c):
    """Een echte barcode met kloppend controlecijfer (13 cijfers, of een korte van 8), anders ''."""
    c = re.sub(r"\D", "", str(c or ""))
    if len(c) == 14 and c[0] == "0":
        c = c[1:]
    if len(c) == 13 and c.startswith("00000"):   # een korte code met nullen ervoor
        c = c[5:]
    if len(c) == 12:
        c = "0" + c
    if len(c) not in (8, 13) or not int(c or 0):
        return ""
    if len(c) == 13 and (c[0] == "2" or c.startswith("000") or "14" <= c[:2] <= "19"):
        return ""   # 2... = eigen weegcodes van de winkel, die zijn niet uniek; 14 t/m 19 bestaat niet en is meestal een tijdstempel
    som = sum(int(x) * (3 if i % 2 else 1) for i, x in enumerate(reversed(c)))
    return c if som % 10 == 0 else ""


def barcode(tekst):
    """Zoekt een echte barcode in een tekst zoals de naam van een foto."""
    for m in re.finditer(r"(?<!\d)0?(\d{13})(?!\d)", tekst or ""):
        c = geldige_ean(m.group(1))
        if c:
            return c
    return ""


def promo(store, title, code, text, until="", key="", now=0.0, was=0.0, size="", url="", img="", vast=False, afd="", ean=""):
    """Eén aanbieding in een vaste vorm. vast = 'was' is precies de gewone schapprijs van dit product."""
    return {"vast": vast, "afd": afd or "", "ean": ean or "",
        "store": store, "key": str(key or ""), "title": (title or "").strip(), "size": (size or "").strip(),
        "code": code or "", "text": (text or "").strip(), "until": (until or "").strip(),
        "now": round(now or 0, 2), "was": round(was or 0, 2), "url": url or "",
        "img": img if isinstance(img, str) and img.startswith("https://") else "",
    }


class Onbereikbaar(Exception):
    """Onze eigen site gaf geen antwoord. Dat is iets anders dan: het bestand bestaat niet."""


def previous(name, streng=False):
    """Haalt een bestand van de vorige versie van de site op. SITE_URL mag meerdere adressen bevatten
    (gescheiden door spaties); de eerste die werkt wordt gebruikt. streng = meld het als de site niet bereikbaar was."""
    onzeker = ""
    for site in os.environ.get("SITE_URL", "").replace(",", " ").split():
        for poging in range(3):
            try:
                r = requests.get(site.rstrip("/") + "/" + name, timeout=60)
                if r.status_code < 500 and r.status_code != 429:
                    if r.ok:
                        return r.json()
                    break
                onzeker = f"{name}: status {r.status_code}"
            except ValueError:   # geen JSON: het bestand bestaat niet, de site stuurt dan de app zelf terug
                break
            except requests.RequestException as e:
                onzeker = f"{name}: {type(e).__name__}"
            time.sleep(3 * (poging + 1))
    if streng and onzeker:
        raise Onbereikbaar(onzeker)
    return None
