"""Het volledige assortiment van winkels die automatische bezoekers toestaan.

Werkwijze per winkel:
1. de lijst met afdelingen ophalen, zoals de winkel die zelf op zijn site zet;
2. elke afdeling helemaal lezen, ook pagina 2, 3, ... De lezers staan in lezers.py;
3. tellen: hoeveel producten zegt de winkel zelf te hebben, en hoeveel hebben wij er gelezen?
4. steekproef: een aantal willekeurige producten nakijken op hun eigen productpagina, met de officiële prijs van de winkel.

Rustig en netjes: robots.txt wordt gerespecteerd, er zit een pauze tussen pagina's, plaatjes en reclame laden we niet, en bij
een weigering (status 401/403/429) stopt de winkel meteen. Weigert een winkel vaker, dan proberen we het minder vaak en rustiger.
Elke run heeft een tijdslimiet per winkel; wat niet af komt, gaat de volgende keer verder (de oudste afdelingen eerst).

Gebruik:  python -m scraper.catalogus jumbo        (één winkel; schrijft site/catalogus/jumbo.json)
"""
import base64
import html as _html
import json
import os
import random
import re
import sys
import time
import traceback
from urllib.parse import urljoin, urlparse

import requests

from . import afdeling
from . import lezers as L
from .common import Blocked, Onbereikbaar, allowed, get, log, maat_uit_naam, previous, wachttijd
from .stores import CARD_JS, SCROLL_JS, parse_card

OUT = os.path.join(os.path.dirname(__file__), "..", "site", "catalogus")
MINUTES = float(os.environ.get("CATALOGUS_MINUTEN", "150"))   # tijd per winkel per run
KEEP_DAYS = 21            # producten die zo lang niet gezien zijn, vervallen altijd
GEZIEN_DAGEN = 5          # en al na vijf dagen als de winkel verder wel gelezen is
VERS_DAGEN = 3            # een afdeling telt als gelezen als we er de laatste drie dagen waren
PROEF = int(os.environ.get("CATALOGUS_PROEF", "15"))          # zoveel producten kijken we per nacht na

DAG = 86400


class Storing(Exception):
    """De pagina doet het nu niet (storing bij de winkel, of een pagina zonder producten)."""


class Weg(Exception):
    """Deze pagina bestaat niet meer."""


# ---------------- welke afdelingen heeft een winkel? ----------------
def links(html, basis, patroon):
    """Alle adressen in de broncode die aan het patroon voldoen."""
    uit = []
    for h in re.findall(r'href="([^"#]+)"', html):
        u = urljoin(basis, _html.unescape(h)).split("?")[0]
        if re.match(patroon, u):
            uit.append(u)
    return list(dict.fromkeys(uit))


def twee_lagen(basis, een, twee):
    """Hoofdafdelingen op de beginpagina, onderafdelingen op de pagina van de hoofdafdeling."""
    def zoek(h):
        uit = []
        for a in links(h.menu(basis), basis, een):
            try:
                sub = [u for u in links(h.menu(a), a, twee) if u.startswith(a.rstrip("/") + "/")]
            except (Storing, Weg) as e:
                log(f"  {a}: {e}")
                sub = []
            uit += sub or [a]
        return uit
    return zoek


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


def sitemap(h, url):
    return [u.replace("&amp;", "&") for u in re.findall(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\s\]]+)", h.menu(url))]


def hoogvliet_afdelingen(h):
    """De hoofdafdelingen: daar staan alle producten in, met vervolgpagina's (/q/page/2)."""
    top = {}
    for u in sitemap(h, "https://hoogvliet.nl/sitemap-catalog.xml"):
        p = [x for x in urlparse(u).path.split("/") if x]
        if len(p) >= 2 and p[0] not in ("product", "producten", "q"):
            top[f"https://hoogvliet.nl/{p[0]}"] = 1
    return sorted(top, key=lambda u: bool(THEMA.search(urlparse(u).path + "/")))   # gewone afdelingen eerst


def plus_afdelingen(h):
    return leaves_of([u for u in sitemap(h, "https://www.plus.nl/ECP_Sitemap_Engine/rest/Sitemap/category") if "/producten/" in u])


def lidl_afdelingen(h):
    basis = "https://www.lidl.nl/c/assortiment-producten/s10008015"
    b = h.menu(basis)
    return ["https://www.lidl.nl/c/aanbiedingen/a10008785"] + links(b, basis, r"^https://www\.lidl\.nl/c/assortiment[^/]*/a\d+$") + \
        [u for u in links(b, basis, r"^https://www\.lidl\.nl/h/[^/]+/h\d+$") if not re.search(r"/h(1006[67]|1010[34])\d+$|bloemen", u)]


# Per winkel: hoe we de afdelingen vinden, wie de broncode leest en hoe we bij pagina 2, 3, ... komen.
#   gewoon   : de winkel geeft de broncode ook zonder browser (sneller, en veel minder werk voor hun site)
#   volgende : adres van pagina n · alles : adres waarmee pagina 1 tot en met n in één keer komen
#   kaarten  : de gegevens staan niet in de broncode; daar lezen we de kaartjes met een echte browser
#   deel     : bij een zware winkel lezen we elke nacht maar een deel (2 = de helft)
STORES = {
    "jumbo": {"lijst": "https://www.jumbo.com/producten/?offSet={n}", "stap": 24, "max": 30000, "lezer": L.jumbo, "gewoon": True},
    "dirk": {"afdelingen": twee_lagen("https://www.dirk.nl/boodschappen", r"^https://www\.dirk\.nl/boodschappen/[^/?#]+$",
                                      r"^https://www\.dirk\.nl/boodschappen/[^/?#]+/[^/?#]+$"), "lezer": L.detailresult, "gewoon": True},
    "dekamarkt": {"afdelingen": twee_lagen("https://www.dekamarkt.nl/producten", r"^https://www\.dekamarkt\.nl/producten/[^/?#]+$",
                                           r"^https://www\.dekamarkt\.nl/producten/[^/?#]+/[^/?#]+$"), "lezer": L.detailresult},
    "poiesz": {"afdelingen": lambda h: L.poiesz_afdelingen(h.menu("https://webwinkel.poiesz-supermarkten.nl/boodschappen")),
               "lezer": L.poiesz, "volgende": "{url}?page={n}"},
    "spar": {"afdelingen": twee_lagen("https://www.spar.nl/boodschappen/", r"^https://www\.spar\.nl/boodschappen/[^/?#]+/$",
                                      r"^https://www\.spar\.nl/boodschappen/[^/?#]+/[^/?#]+/$"), "lezer": L.spar, "alles": "{url}?p={n}"},
    "vomar": {"afdelingen": lambda h: L.vomar_afdelingen(h.menu("https://www.vomar.nl/producten")), "lezer": L.vomar},
    "hoogvliet": {"afdelingen": hoogvliet_afdelingen, "lezer": L.hoogvliet, "volgende": "{url}/q/page/{n}"},
    "lidl": {"afdelingen": lidl_afdelingen, "lezer": L.lidl, "onder": L.lidl_onderverdeling},
    "plus": {"afdelingen": plus_afdelingen, "deel": 2, "kaarten": {"tile": "a[href*='/product/']", "name": "h3", "link": r"/product/"}},
    "action": {"afdelingen": lambda h: [f"https://www.action.com/nl-nl/c/{x}/" for x in L.ACTION], "lezer": L.action, "volgende": "{url}?page={n}",
               "proef": False},   # losse productpagina's weigert Action (403). Die hebben we niet nodig, dus die laten we met rust
    "ekoplaza": {"afdelingen": twee_lagen("https://www.ekoplaza.nl/nl/categorieen", r"^https://www\.ekoplaza\.nl/nl/categorieen/[^/?#]+$",
                                          r"^https://www\.ekoplaza\.nl/nl/categorieen/[^/?#]+/[^/?#]+$"), "kaarten": {"anchor": "main article"}},
}

# Het nummer van een product in zijn adres: daaraan herkennen we hetzelfde product, ook als de naam verandert
NUMMER = {"jumbo": r"-(\d+[A-Z]+)/?$", "dirk": r"/(\d+)/?$", "dekamarkt": r"/(\d+)/?$", "poiesz": r"/(\d+)/?$", "vomar": r"/(\d+)/?$",
          "spar": r"-(\d{5,})/?$", "plus": r"-(\d+)/?$", "hoogvliet": r"-(\d+)/?$"}

# Pagina's met alleen losse acties of dubbele producten: die slaan we over
OVERSLAAN = re.compile(r"/(aanbiedingen|gratis-bezorging|zakelijk-assortiment|laagblijvers|waardebonnen|cadeaubonnen)(/|$)")
# Themapagina's herhalen vooral gewone producten: twee keer per week is genoeg
THEMA = re.compile(r"/(kerst|pasen|bbq|sint|sint-maarten|halloween|valentijnsdag|feestweken|feestdagen|themashops|alles-voor-de-barbecue|"
                   r"bewuste-voeding|oud-en-nieuw)(/|$)")

MORE_RE = r"^\s*(meer weergeven|meer tonen|toon meer( producten)?|meer producten( tonen| laden)?|laad meer|meer laden|load more|bekijk meer producten)\s*$"
MORE_JS = r"""
(re) => {
  const r = new RegExp(re, 'i');
  const b = [...document.querySelectorAll('button, a[role=button]')].find(e => r.test(e.innerText || '') && e.offsetParent !== null && !e.disabled
    && !e.closest('aside,[id*=ookie],[class*=ookie],[id*=Cybot],[class*=consent],[id*=consent],dialog,[role=dialog]'));
  if (!b) return false;
  b.scrollIntoView({block: 'center'}); b.click(); return true;
}
"""
TILE_JS = r"""
(c) => [...document.querySelectorAll(c.tile)].map(k => {
  const n = k.querySelector(c.name), re = new RegExp(c.link);
  const a = [k, ...k.querySelectorAll('a[href]')].find(x => x.href && re.test(x.href.split('?')[0]));
  const im = [...k.querySelectorAll('img')].map(i => i.dataset.src || i.currentSrc || i.src || '').find(u => u.startsWith('https://') && !/logo|blur-|\/L_[A-Z]+_|LAAGBLIJ/i.test(u));
  return { text: k.innerText.replace(/\s*\n\s*/g, ' | '), nm: n ? n.innerText.replace(/\s+/g, ' ').trim() : (k.title || ''), href: a ? a.href : '', img: im || '' };
}).filter(x => x.href)
"""
TEL_JS = r"() => +((document.body.innerText.match(/Toon (\d+) producten/) || document.body.innerText.match(/(\d+)\s+(?:producten|artikelen)\b/) || [])[1] || 0)"


# ---------------- pagina's ophalen ----------------
class Haler:
    """Haalt pagina's op: eerst robots.txt, dan een pauze, en bij een weigering stoppen we meteen."""

    def __init__(self, cfg, maak=None, tempo=1.0):
        self.cfg, self.maak, self.tempo = cfg, maak, tempo
        self.page, self.n = None, 0
        self.gewoon, self.mis, self.laatste = bool(cfg.get("gewoon")), 0, ""

    def tab(self):
        """Het tabblad. Na 150 pagina's nemen we een nieuw: dan loopt het geheugen niet vol."""
        if self.page is None or self.n >= 150:
            if self.page is not None:
                try:
                    self.page.close()
                except Exception:
                    pass
            self.page, self.n = self.maak(), 0
        self.n += 1
        return self.page

    def open(self, url):
        if not allowed(url):
            raise Blocked(f"robots.txt staat {url} niet toe")
        time.sleep(wachttijd(urlparse(url).netloc) * self.tempo)
        try:
            r = self.tab().goto(url, wait_until="domcontentloaded", timeout=90000)
        except Exception as e:
            fout = (str(e) or type(e).__name__).splitlines()[0]
            if re.search("closed|crash", fout, re.I):   # tabblad kapot: de volgende keer een nieuw
                self.page = None
            raise Storing(fout[:80])
        if r is None:
            raise Storing("geen antwoord")
        if r.status in (401, 403, 429):
            raise Blocked(f"{url} gaf status {r.status}")
        if r.status in (404, 410):
            raise Weg(f"status {r.status}")
        if r.status >= 400:
            raise Storing(f"status {r.status}")
        return r

    def bron(self, url):
        """De broncode van een pagina."""
        if self.gewoon:
            if self.tempo > 1:
                time.sleep((self.tempo - 1) * wachttijd(urlparse(url).netloc))
            try:
                self.laatste = get(url)
            except requests.HTTPError as e:
                s = e.response.status_code if e.response is not None else 0
                raise Weg(f"status {s}") if s in (404, 410) else Storing(f"status {s}")
            except requests.RequestException as e:
                raise Storing(type(e).__name__)
            return self.laatste
        r = self.open(url)
        try:
            self.laatste = r.text()
        except Exception:   # een enkele keer is het antwoord al weg; de browser heeft de pagina dan nog wel
            try:
                self.laatste = self.page.content()
            except Exception as e:
                raise Storing(type(e).__name__)
        return self.laatste

    def menu(self, url):
        """Een pagina met afdelingen. Die hebben we echt nodig, dus daar proberen we het drie keer."""
        for poging in range(3):
            try:
                return self.bron(url)
            except Storing:
                if poging == 2:
                    raise
                time.sleep(20 * (poging + 1) * self.tempo)

    def lees(self, url, basis=None):
        """Leest een pagina met producten. Lukt het niet, dan nog één keer."""
        fout = None
        for poging in range(2):
            if poging:
                time.sleep(wachttijd(urlparse(url).netloc) * 3 * self.tempo)
            try:
                p = self.cfg["lezer"](self.bron(url), basis or url)
            except Storing as e:
                fout = e
                continue
            if p is not None:
                self.mis = 0
                return p
            fout = Storing("geen productgegevens in de pagina")
        self.mis += 1
        if self.gewoon and self.mis >= 3 and self.maak:   # deze winkel wil een echte browser
            log("  gewoon ophalen geeft geen gegevens, verder met de browser")
            self.gewoon, self.mis = False, 0
        raise fout


def lees_afdeling(h, cfg, url, end):
    """Een hele afdeling, met alle vervolgpagina's. Geeft (producten, totaal volgens de winkel, aantal gezien, helemaal gelezen?)."""
    if cfg.get("kaarten"):
        p = lees_kaarten(h, url, cfg["kaarten"])
        return p.items, p.totaal, p.gezien, p.gezien >= 0.97 * p.totaal
    p = h.lees(url)
    items, extra = {i["k"]: i for i in p.items}, p.gezien - len(p.items)   # extra = wel gezien, maar zonder prijs of niet te koop
    heel = True

    def erbij(adres, basis=None):
        """Eén vervolgpagina. Is die kapot, dan gaat de rest door; de telling laat zien dat er iets mist."""
        nonlocal extra, heel
        if time.time() > end:
            raise TimeoutError
        try:
            q = h.lees(adres, basis)
        except (Storing, Weg) as e:
            log(f"  {adres}: {e}")
            heel = False
            return
        for i in q.items:
            items.setdefault(i["k"], i)
        extra += q.gezien - len(q.items)

    if p.paginas > 1 and cfg.get("alles"):
        extra = 0   # deze pagina bevat ook alles van pagina 1
        erbij(cfg["alles"].format(url=url, n=p.paginas), url)
    elif p.paginas > 1 and cfg.get("volgende"):
        for n in range(2, min(p.paginas, 300) + 1):
            erbij(cfg["volgende"].format(url=url, n=n), url)
    elif cfg.get("onder") and p.totaal > p.gezien:   # Lidl laat er hooguit 48 zien
        extra = 0
        for u in cfg["onder"](h.laatste):
            erbij(u)
    gezien = len(items) + extra
    return list(items.values()), p.totaal, gezien, heel and gezien >= 0.97 * p.totaal


# ---------------- winkels waar we de kaartjes lezen ----------------
def lees_kaarten(h, url, cfg):
    """Scrolt en klikt op 'Toon meer' tot alle producten er staan, en leest dan de kaartjes."""
    h.open(url)
    try:
        return _kaarten(h.page, url, cfg, h.tempo)
    except Exception as e:   # tabblad weg of pagina halverwege herladen
        h.page = None
        raise Storing(f"{type(e).__name__}: {str(e).splitlines()[0][:80] if str(e) else ''}")


def _kaarten(page, url, cfg, tempo):
    page.wait_for_timeout(2500)
    last, same = None, 0
    tel = cfg.get("tile") or cfg.get("anchor") or "article"
    for _ in range(200):
        n = page.evaluate("s => document.querySelectorAll(s).length", tel)
        totaal = page.evaluate(TEL_JS)
        if totaal and n >= totaal and same >= 1:
            break
        stand = page.evaluate(SCROLL_JS)
        geklikt = page.evaluate(MORE_JS, MORE_RE)
        page.wait_for_timeout(int((1200 if geklikt else 800) * tempo))
        same = 0 if (stand, n) != last else same + 1   # niets nieuws erbij (ook niet na klikken): klaar
        if same >= (6 if totaal and n < totaal else 3):
            break
        last = (stand, n)
    totaal = page.evaluate(TEL_JS)
    cards = page.evaluate(TILE_JS, cfg) if cfg.get("tile") else page.evaluate(CARD_JS, cfg.get("anchor"))
    items = {}
    for c in cards:
        it = to_item(c, url)
        if it:
            items.setdefault(it["u"] or it["n"], it)
    uniek = len({c.get("href") or c["text"] for c in cards})
    if totaal > 5000:   # dat is het aantal van de hele winkel, niet van deze afdeling
        totaal = 0
    return L.Pagina([dict(i, k=u) for u, i in items.items()], totaal, 1, uniek)


# Teksten die geen productnaam zijn: knoppen, menu's en actieteksten
SLECHT = re.compile(r"^((home|terug|menu|diepvries|nieuw|aanbiedingen?|filters?|sorteer|bekijk)$|filter en |sorteer op|bekijk |prijs:|gratis bezorging|"
                    r"\d+[.,]\d+ korting|\d+\s*%\s*korting|(\d+\s*)?(kilo|gram|liter|stuks?|per \w+)?\s*van \d|"
                    r"per (stuk|kilo|pak|zak|fles|krat|bak|doos|kuipje|\d+ \w+)\b)|\b(van|elders) \d+[.,]\d{2}\b|^\W*[\d.,]*\W*$|"
                    r"^\d+ (pak|zak|fles|emmer|blister|bak|doos|pot|blik|rol|krat|net|tray|bos|set|stuk)\w* \d+[.,]\d{2}$", re.I)
# Actieteksten die sommige winkels vóór of achter de naam zetten: "Per Blik 1.79 Unox Kalfsragout", "Bananen voor 1.29 EUR"
ACTIE_VOOR = re.compile(r"^((\d+ voor|per [a-z]+|per \d+ [a-z]+) \d+[.,]\d{2}|\d ?\+ ?\d gratis|op ?= ?op|\d+% korting)\s+(?=\S*[a-z])", re.I)
ACTIE_NA = re.compile(r"\s+voor (€ ?)?\d+[.,]\d{2}( ?(eur|euro|€))?$", re.I)
VOOR_SAMEN = re.compile(r"^(\d) voor (?=[a-z])", re.I)


def goede_naam(n):
    return bool(n) and len(n) > 1 and not SLECHT.search(n)


def schone_naam(n):
    """De naam zonder actietekst, en hoeveel stuks je voor die prijs krijgt: '3 Voor Gourmet mini's' -> ('Gourmet mini's', 3)."""
    n, stuks = re.sub(r"\s+", " ", n or "").strip(), 0
    for _ in range(2):
        n = ACTIE_VOOR.sub("", n, count=1).strip()
    n = ACTIE_NA.sub("", n).strip()
    m = VOOR_SAMEN.match(n)
    if m and int(m.group(1)) > 1:
        n, stuks = n[m.end():].strip(), int(m.group(1))
    return n[:1].upper() + n[1:] if stuks else n, stuks


def netjes(it):
    """Een product met een schone naam. Is de prijs voor een paar stuks samen, dan staat dat bij de inhoud."""
    n, stuks = schone_naam(it.get("n"))
    if n == it.get("n"):
        return it
    return dict(it, n=n, **({"z": f"{stuks} stuks"} if stuks and not it.get("z") else {}))


def to_item(card, page_url):
    """Maakt een product van de tekst op een kaartje. Staat de naam vast (nm), dan halen we uit de rest alleen prijs, inhoud en actie."""
    text, nm = card["text"], (card.get("nm") or "").strip()
    if nm:
        rest = [x.strip() for x in text.split("|") if x.strip() and x.strip().lower() != nm.lower()]
        r = parse_card(" | ".join(rest + ["Naam"]))
    else:
        r = parse_card(text)
    if not r:
        return None
    title, label, size, now, was = r
    title = re.sub(r"\s+", " ", nm or title).strip()
    if not goede_naam(title) or now <= 0:
        return None
    m = re.match(r"^(\d+)\s*(gram|g|kilo|kg)\s+(\d+[.,]\d{2})$", size or "", re.I)
    if m:   # "500 gram 2.99": een actieprijs per 500 gram bij een product dat per kilo gaat; dat is geen actieprijs voor het hele product
        label, size, now, was = f"{m.group(1)} {m.group(2).lower()} voor {m.group(3).replace('.', ',')}", "", max(now, was), 0
    t = re.search(r"\bt/m\s+(\d{1,2}\s+[a-z]{3})", text, re.I)
    if re.search("bezorg", label or "", re.I):
        label = ""
    return {"n": title, "p": was or now, "now": now if was else 0, "l": label, "z": size or maat_uit_naam(title), "tm": "t/m " + t.group(1).lower() if t else "",
            "u": card.get("href") or "", "i": card.get("img") or "", "c": afdeling.van_pad(page_url)}


# ---------------- bewaren ----------------
def sleutel(store, it):
    m = re.search(NUMMER[store], (it.get("u") or "").split("?")[0].split("#")[0]) if store in NUMMER else None
    return m.group(1) if m else it.get("k") or it.get("u") or f"{it.get('n')}|{it.get('z')}"


def load_state(store):
    old = previous(f"catalogus/{store}.json", streng=True) or {}
    items = old.get("items") or {}
    if store == "lidl":   # oude regels zonder artikelnummer kunnen we niet koppelen
        items = {k: v for k, v in items.items() if v.get("k")}
    st = {a: old.get(a) or {} for a in ("pages", "leeg", "telling", "storing", "blok", "proef")}
    st["items"], st["cursor"], st["bekend"] = {sleutel(store, v): v for v in items.values()}, old.get("cursor") or 0, old.get("bekend") or []
    return st


def bewaar(st, url, items, nu, heel=True, store=""):
    """Zet de producten van één afdeling in de verzameling. Geeft False als de afdeling verdacht leeg is.
    heel = de hele afdeling is gelezen. Wat er dan niet meer in staat, is weg. Anders gooien we hier niets weg:
    wat echt verdwenen is, vervalt vanzelf na een paar dagen (zie opschonen)."""
    oud = [k for k, x in st["items"].items() if x.get("pg") == url] if heel else []
    if len(oud) >= 10 and len(items) < 0.4 * len(oud):   # half geladen pagina: niet alles weggooien
        slecht = st.setdefault("leeg", {})
        slecht[url] = slecht.get(url, 0) + 1
        if slecht[url] < 3:   # drie nachten achter elkaar zo weinig: dan klopt het echt
            return False
    st.setdefault("leeg", {}).pop(url, None)
    vorige = {k: st["items"].pop(k) for k in oud}
    for it in items:
        k = sleutel(store, it)
        v = st["items"].get(k) or vorige.get(k) or {}
        it = {a: b for a, b in it.items() if b or a in ("n", "p", "u")}
        it["pg"], it["t"] = url, nu
        if v.get("c") and (not it.get("c") or it["c"] == "E"):   # staat ook bij "Kerst": de gewone afdeling zegt meer
            it["c"] = v["c"]
            if v.get("pg") != url and heel and nu - v.get("t", 0) < DAG:
                it["pg"] = v["pg"]
        for a in ("i", "z", "e", "et"):
            if not it.get(a) and v.get(a):
                it[a] = v[a]
        st["items"][k] = it
    return True


def opschonen(items, nu, storing=()):
    """Haalt producten weg die niet meer gezien worden. Ligt de winkel of een afdeling eruit, dan wachten we langer."""
    if not items:
        return {}
    laatst = max(x.get("t", 0) for x in items.values())
    lang, kort = nu - KEEP_DAYS * DAG, laatst - GEZIEN_DAGEN * DAG
    uit = {}
    for k, x in items.items():
        pg = x.get("pg") or ""
        if x.get("t", 0) < (lang if pg in storing else max(lang, kort)) or not goede_naam(x.get("n")):
            continue
        if x.get("tot") and x["tot"] < nu:   # product dat er maar een week was
            continue
        if OVERSLAAN.search(urlparse(pg).path) and not pg.startswith("https://www.lidl.nl"):
            continue
        uit[k] = x
    return uit


def volgorde(urls, st, nu, deel=1):
    """Welke afdelingen lezen we vannacht? Nooit of lang geleden bezocht eerst; thema's en lege afdelingen minder vaak.
    deel = 2: elke nacht de helft, tenzij er meer te lang niet gelezen zijn."""
    oud = lambda u: nu - st["pages"].get(u, 0)
    uit = [u for u in urls if not (THEMA.search(urlparse(u).path) and oud(u) < 3 * DAG) and not (leeg(st, u) and oud(u) < 6 * DAG)]
    uit.sort(key=oud, reverse=True)
    if deel > 1:
        moet = sum(1 for u in uit if oud(u) > (deel - 0.2) * DAG)
        uit = uit[:max(moet, -(-len(uit) // deel))]
    return uit


def leeg(st, u):
    """Een afdeling waar al een paar keer niets in zat."""
    return (st["telling"].get(u) or [0, 0, 0])[2] >= 2


def oordeel(st, nu):
    """Hoe compleet is deze winkel? Afdelingen: hoeveel gelezen van hoeveel. Producten: gelezen van wat de winkel zelf zegt te hebben."""
    sinds = nu - VERS_DAGEN * DAG
    nodig = [u for u in st["bekend"] if not THEMA.search(urlparse(u).path) and not leeg(st, u)]
    af = [u for u in nodig if st["pages"].get(u, 0) >= sinds]
    g = t = 0
    for u in af:
        totaal, gezien, _ = st["telling"].get(u) or [0, 0, 0]
        if totaal:
            g, t = g + min(gezien, totaal), t + totaal
    return {"afdelingen": [len(af), len(nodig)], "producten": [g, t],
            "volledig": bool(nodig) and len(af) >= 0.95 * len(nodig) and (not t or g >= 0.93 * t)}


# ---------------- steekproef en barcodes ----------------
def nakijken(h, store, it):
    """De officiële prijs op de productpagina zelf: (prijs, barcode)."""
    if h.cfg.get("kaarten"):
        h.open(it["u"])
        try:
            h.page.wait_for_timeout(3500)
            html = h.page.content()
        except Exception as e:
            h.page = None
            raise Storing(type(e).__name__)
        return L.officiele_prijs(html)
    html = h.bron(it["u"])
    return L.poiesz_product(html, sleutel(store, it)) if store == "poiesz" else L.officiele_prijs(html)


def steekproef(h, store, st, sinds, n=PROEF):
    """Kijkt willekeurige producten na. Zo merken we het zelf als er iets niet klopt."""
    kan = [k for k, x in st["items"].items() if x.get("t", 0) >= sinds and str(x.get("u")).startswith("https://")]
    uit = {"d": time.strftime("%Y-%m-%d"), "goed": 0, "fout": 0, "niet": 0, "vb": []}
    for k in random.sample(kan, min(n, len(kan))):
        it = st["items"][k]
        try:
            prijs, ean = nakijken(h, store, it)
        except (Storing, Weg):
            prijs, ean = 0, ""
        if ean and not it.get("e"):
            it["e"] = ean
        if not prijs:
            uit["niet"] += 1
        elif any(abs(prijs - (it.get(a) or 0)) < 0.011 for a in ("p", "now")):
            uit["goed"] += 1
        else:
            uit["fout"] += 1
            uit["vb"].append([it["n"], it.get("now") or it["p"], prijs])
    return uit


BARCODES = {"spar": 300, "jumbo": 200, "lidl": 200}   # zoveel productpagina's per nacht, alleen voor producten zonder barcode


def barcodes(h, store, st, end):
    """Zoekt rustig de barcodes op die nog ontbreken. Een barcode verandert nooit, dus dit hoeft per product maar één keer."""
    nu, n = time.time(), 0
    lijst = [x for x in st["items"].values() if not x.get("e") and nu - x.get("et", 0) > 90 * DAG and str(x.get("u")).startswith("https://")]
    for it in lijst[:BARCODES.get(store, 0)]:
        if time.time() > end:
            break
        try:
            _, ean = nakijken(h, store, it)
        except (Storing, Weg):
            ean = ""
        if ean:
            it["e"] = ean
            n += 1
        else:
            it["et"] = int(nu)
    return n


# ---------------- één winkel ----------------
def _lijst(h, cfg, st, end, begin):
    """Jumbo: één lange lijst met alles. We gaan verder waar we de vorige keer waren."""
    stap, start = cfg["stap"], int(st.get("cursor") or 0)
    n, gedaan, fout, niets, totaal, rond, note = start, 0, 0, 0, 0, False, ""
    st["bekend"] = ["lijst"]
    while True:
        if time.time() > end:
            note = "tijd op, volgende keer verder"
            break
        url, p = cfg["lijst"].format(n=n), None
        try:
            p = h.lees(url)
            fout = 0
        except (Storing, Weg) as e:
            log(f"  {url} overgeslagen ({e})")
            fout += 1
            if fout >= 8:
                note = "gestopt: te veel pagina's deden het niet"
                break
        if p is not None:
            bewaar(st, url, p.items, int(time.time()), False, "jumbo")   # de producten verschuiven steeds in deze lijst
            totaal, gedaan = p.totaal or totaal, gedaan + 1
            niets = 0 if p.items else niets + 1
            if gedaan % 50 == 0:
                log(f"  {gedaan} pagina's, {len(st['items'])} producten")
        n += stap
        if niets >= 2 or n >= cfg["max"] or (totaal and n >= totaal + 2 * stap):   # einde van de lijst: door naar het begin
            if rond or not start:
                st["cursor"], note = 0, "rond"
                break
            n, niets, rond = 0, 0, True
        if rond and n >= start:
            st["cursor"], note = start, "rond"
            break
        st["cursor"] = n
    if note == "rond":
        note = ""
        st["telling"] = {"lijst": [totaal, sum(1 for x in st["items"].values() if x.get("t", 0) >= begin), 0]}
        st["pages"] = {"lijst": int(time.time())}
    return gedaan, note


def _afdelingen(h, store, cfg, st, end):
    """Alle afdelingen die aan de beurt zijn. Wat niet lukt, proberen we aan het eind nog een keer."""
    alle = [u for u in dict.fromkeys(cfg["afdelingen"](h)) if "lidl.nl" in u or not OVERSLAAN.search(urlparse(u).path)]
    if not alle:
        raise Storing("geen afdelingen gevonden")
    if len(alle) >= 0.7 * len(st["bekend"]):   # half geladen menu: dan houden we de lijst van de vorige keer
        st["bekend"] = alle
    alle = list(dict.fromkeys(alle + st["bekend"]))
    for a in ("telling", "storing", "pages"):   # afdelingen die niet meer bestaan
        st[a] = {u: x for u, x in st[a].items() if u in alle}
    rij, over = volgorde(alle, st, time.time(), cfg.get("deel", 1)), []
    log(f"{store}: {len(rij)} van de {len(alle)} afdelingen zijn aan de beurt")
    gedaan, half, achtereen, note = 0, 0, 0, ""
    for ronde in (1, 2):
        for url in rij:
            if time.time() > end:
                note = "tijd op, volgende keer verder"
                break
            try:
                items, totaal, gezien, heel = lees_afdeling(h, cfg, url, end)
            except TimeoutError:
                note = "tijd op, volgende keer verder"
                break
            except Weg:
                for a in ("telling", "storing", "pages"):
                    st[a].pop(url, None)
                st["bekend"] = [u for u in st["bekend"] if u != url]
                achtereen = 0
                continue
            except Storing as e:
                log(f"  {url} overgeslagen ({e})")
                achtereen += 1
                if ronde == 1:
                    over.append(url)
                else:
                    st["storing"][url] = [(st["storing"].get(url) or [0])[0] + 1, str(e)]
                if achtereen >= 10:
                    raise Storing(f"tien pagina's achter elkaar deden het niet: {e}")
                continue
            achtereen, nu = 0, int(time.time())
            st["storing"].pop(url, None)
            if not bewaar(st, url, items, nu, heel, store):
                log(f"  {url}: veel minder producten dan de vorige keer, oude lijst blijft staan")
                half += 1
                continue
            st["telling"][url], st["pages"][url] = [totaal, gezien, 0 if items else (st["telling"].get(url) or [0, 0, 0])[2] + 1], nu
            gedaan += 1
            if gedaan % 25 == 0:
                log(f"  {store}: {gedaan} afdelingen, {len(st['items'])} producten")
        rij = over
        if note or not over:
            break
    if half:
        note = f"{half} afdelingen waren maar half geladen" + (f"; {note}" if note else "")
    return gedaan, note


def _poiesz_folder(h, st):
    """De acties uit de folder van Poiesz bij de producten zetten, met de einddatum."""
    acties = L.poiesz_acties(h.bron("https://webwinkel.poiesz-supermarkten.nl/aanbiedingen"))
    n = 0
    for k, (code, tekst, tm) in acties.items():
        it = st["items"].get(k)
        if not it:
            continue
        n += 1
        it["tm"] = tm
        if code[0] == "f":
            prijs = float(code[1:])
            if 0 < prijs < it["p"]:
                it["now"], it["l"] = prijs, tekst
        elif not it.get("now"):
            it["l"] = tekst
    log(f"poiesz: folder met {len(acties)} artikelen, {n} gekoppeld")


STIP = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")   # plaatje van 1 bij 1


def _zuinig(ctx, cfg):
    """Laadt alleen wat nodig is. Dat scheelt de winkel veel verkeer: geen foto's, video's en lettertypes."""
    alleen_bron = not cfg.get("kaarten")

    def kies(route):
        t = route.request.resource_type
        if t in ("media", "font") or (alleen_bron and t != "document"):
            return route.abort()
        if t == "image":   # geen fout geven, anders zet de winkel er een ander plaatje neer
            return route.fulfill(status=200, content_type="image/gif", body=STIP)
        return route.continue_()
    ctx.route("**/*", kies)


def run_store(store, minutes=MINUTES, om_de=0):
    """Leest één winkel. om_de = 18: alleen als het minstens 18 uur geleden is. Geeft True als er een nieuw bestand is."""
    from playwright.sync_api import sync_playwright
    cfg = STORES[store]
    try:
        st = load_state(store)
    except Onbereikbaar as e:   # dan zouden we met een lege lijst beginnen en de rest kwijtraken
        log(f"{store}: de lijst van gisteren is niet op te halen ({e}); we slaan een nacht over")
        return False
    begin = int(time.time())
    if om_de and begin - max((x.get("t", 0) for x in st["items"].values()), default=0) < om_de * 3600:
        log(f"{store}: vandaag al gelezen")
        return False
    end = begin + minutes * 60
    blok = st["blok"] or {"n": 0, "t": 0}
    gedaan, note = 0, ""
    if blok["n"] >= 3 and begin - blok["t"] < 2.5 * DAG:
        note = f"rust: de winkel weigerde {blok['n']} keer achter elkaar, over een paar dagen proberen we het weer"
    else:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(locale="nl-NL", viewport={"width": 1280, "height": 1000})
            _zuinig(ctx, cfg)
            h = Haler(cfg, ctx.new_page, min(3.0, 1.0 + blok["n"]))
            try:
                gedaan, note = _lijst(h, cfg, st, end - 900, begin) if "lijst" in cfg else _afdelingen(h, store, cfg, st, end - 600)
                if store == "poiesz" and gedaan:
                    try:
                        _poiesz_folder(h, st)
                    except (Storing, Weg, ValueError, KeyError, TypeError) as e:
                        log(f"poiesz: folder niet gelezen ({e})")
                if gedaan:
                    blok = {"n": max(0, blok["n"] - 1), "t": blok["t"]}
                    st["proef"] = steekproef(h, store, st, begin) if cfg.get("proef", True) else {}
                    if BARCODES.get(store) and end - time.time() > 600:
                        log(f"{store}: {barcodes(h, store, st, end - 120)} nieuwe barcodes")
            except Blocked as e:
                blok = {"n": blok["n"] + 1, "t": int(time.time())}
                note = f"gestopt: {e}"
            except Storing as e:
                note = f"gestopt: {e}"
            except Exception as e:   # iets onverwachts: wat we al hebben, bewaren we wel
                log(traceback.format_exc())
                note = f"gestopt door een fout: {type(e).__name__}: {str(e)[:120]}"
            finally:
                try:
                    b.close()
                except Exception:
                    pass
    st["blok"] = blok if blok["n"] else {}
    afsluiten(store, st, gedaan, note)
    return True


def afsluiten(store, st, gedaan, note):
    """Opruimen, samenvatten en wegschrijven."""
    nu = time.time()
    st["items"] = opschonen(st["items"], nu, set(st["storing"]))
    k = st["kwaliteit"] = oordeel(st, nu)
    wat = "pagina's" if "lijst" in STORES[store] else "afdelingen"
    delen = [f"{len(st['items'])} producten", f"{gedaan} {wat} bijgewerkt"]
    if "lijst" not in STORES[store]:
        delen.append("{} van {} afdelingen vers".format(*k["afdelingen"]))
    g, t = k["producten"]
    if t:
        delen.append(f"{100 * g / t:.1f}% van de producten ({g} van {t})".replace(".", ","))
    p = st["proef"]
    if p and p.get("d") == time.strftime("%Y-%m-%d") and p.get("goed", 0) + p.get("fout", 0):
        delen.append(f"steekproef: {p['goed']} van {p['goed'] + p['fout']} prijzen goed")
    if st["storing"]:
        delen.append("storing bij de winkel: " + ", ".join("/".join(u.rstrip("/").split("/")[-2:]) for u in list(st["storing"])[:5]))
    if note:
        delen.append(note)
    st["date"], st["note"], st["gedaan"] = time.strftime("%Y-%m-%d"), "; ".join(delen), gedaan
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, f"{store}.json"), "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, separators=(",", ":"))
    log(f"{store}: {st['note']}")


if __name__ == "__main__":
    for s in sys.argv[1:] or list(STORES):
        run_store(s)
    sys.exit(0)
