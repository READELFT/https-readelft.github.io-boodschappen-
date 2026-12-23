"""Lezers: van de broncode van een winkelpagina naar een lijst producten.

Bijna elke winkel zet de exacte productgegevens kant-en-klaar in zijn pagina (naam, prijs, actieprijs, inhoud, afdeling en
soms de barcode). Die lezen we rechtstreeks. Dat is nauwkeuriger dan de tekst op het kaartje.

Elke lezer krijgt de broncode en geeft een Pagina terug, of None als de gegevens er niet in staan:
  items   : lijst producten
  totaal  : hoeveel producten de winkel zelf zegt te hebben in deze afdeling (0 = onbekend)
  paginas : hoeveel pagina's deze afdeling heeft (1 = alles staat op deze pagina)
  gezien  : hoeveel producten er op de pagina stonden, ook die zonder prijs of buiten de verkoop

Een product: n naam · p normale prijs · now actieprijs · l actietekst · tm geldig tot en met · z inhoud · u link · i foto ·
             c afdeling · e barcode · k nummer van de winkel
"""
import html as _html
import json
import re
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote, urlparse

from . import afdeling
from .common import barcode, geldige_ean, maat_uit_naam, nuxt_data, parse_deal, rsc_text, walk

MAANDEN = "jan feb mrt apr mei jun jul aug sep okt nov dec".split()


class Pagina:
    def __init__(self, items, totaal=0, paginas=1, gezien=0):
        self.items, self.totaal, self.paginas = items, int(totaal or 0), int(paginas or 1)
        self.gezien = max(int(gezien or 0), len(items))


def alle_dicts(o, seen=None):
    """Alle onderdelen van een boom, ook die in elkaar zitten."""
    seen = seen if seen is not None else set()
    if id(o) in seen:
        return
    if isinstance(o, dict):
        seen.add(id(o))
        yield o
        for v in o.values():
            yield from alle_dicts(v, seen)
    elif isinstance(o, list):
        seen.add(id(o))
        for v in o:
            yield from alle_dicts(v, seen)


def _net(s):
    return re.sub(r"\s+", " ", _html.unescape(str(s or ""))).strip()


def _slug(s):
    t = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def tot_en_met(moment):
    """Einde van een actie als 't/m 27 dec'. Kent '2026-12-27T22:59:00+00:00', '2026-12-27T00:00:00' en een Unix-tijd."""
    if not moment:
        return ""
    try:
        if isinstance(moment, (int, float)):
            d = datetime.fromtimestamp(moment, timezone.utc)
        else:
            d = datetime.fromisoformat(str(moment).replace("Z", "+00:00"))
        if d.tzinfo:   # de winkels rekenen in Nederlandse tijd; +1 uur is genoeg om op de goede dag uit te komen
            d = d.astimezone(timezone.utc) + timedelta(hours=1)
            if d.hour == 0 and d.minute == 0:   # precies middernacht hoort nog bij de dag ervoor
                d -= timedelta(minutes=1)
    except (ValueError, OverflowError, OSError):
        return ""
    return "" if d.year > datetime.now().year + 1 else f"t/m {d.day} {MAANDEN[d.month - 1]}"


def _inhoud(getal, eenheid):
    """'200' + 'gram' -> '200 g'; '1.5' + 'Kilo' -> '1.5 kg'"""
    e = {"gram": "g", "gr": "g", "g": "g", "kilo": "kg", "kilogram": "kg", "kg": "kg", "milliliter": "ml", "ml": "ml", "liter": "liter", "l": "liter",
         "centiliter": "cl", "cl": "cl", "stuk": "stuks", "stuks": "stuks", "st": "stuks"}.get(str(eenheid or "").strip().lower())
    try:
        n = float(str(getal).replace(",", "."))
    except (TypeError, ValueError):
        return ""
    if not e or n <= 0:
        return ""
    if e == "g" and n >= 1000 and n % 100 == 0:
        n, e = n / 1000, "kg"
    if e == "ml" and n >= 1000 and n % 100 == 0:
        n, e = n / 1000, "liter"
    if e in ("kg", "liter") and n < 1:
        n, e = n * 1000, "g" if e == "kg" else "ml"
    if e == "stuks" and n == 1:
        return "1 stuk"
    return f"{n:g} {e}"


# ---------------- Jumbo ----------------
def _dag(d, voor=None):
    """{'date': 5, 'monthShort': 'jan'} -> datum. Het jaar staat er niet bij: een einde ligt in de toekomst, een begin voor het einde."""
    try:
        dag, maand = int(d["date"]), MAANDEN.index(str(d["monthShort"]).strip(". ").lower()[:3]) + 1
    except (TypeError, KeyError, ValueError):
        return None
    nu = date.today()
    for jaar in ((voor.year, voor.year - 1) if voor else (nu.year - 1, nu.year, nu.year + 1)):
        try:
            x = date(jaar, maand, dag)
        except ValueError:
            continue
        if (x <= voor) if voor else (x >= nu - timedelta(days=8)):
            return x
    return None


def _jumbo_actie(p):
    """De actie die vandaag in de winkel geldt: (tekst, geldig tot en met). Niet alleen online, en al begonnen."""
    nu = date.today()
    for pm in p.get("promotions") or []:
        tags = [x for x in (pm.get("tags") or []) if x and x.get("text")]
        if not tags or re.search(r"alleen online|bezorg|spaar|punten", " ".join(x["text"] for x in tags), re.I):
            continue
        eind = _dag(pm.get("end"))
        begin = _dag(pm.get("start"), eind or nu)
        if (eind and eind < nu) or (begin and begin > nu):
            continue
        d = (pm.get("durationTexts") or {}).get("shortTitle") or ""
        tm = f"t/m {eind.day} {MAANDEN[eind.month - 1]}" if eind else \
            "t/m " + re.sub(r"^(ma|di|wo|do|vr|za|zo)\w*\s+", "", d.split("t/m", 1)[1].strip()) if "t/m" in d else ""
        return " ".join(x["text"] for x in tags if not x.get("inverse")), tm
    return "", ""


def jumbo(html, url=""):
    root = nuxt_data(html)
    if root is None:
        return None
    out = {}
    totaal = next((d["count"] for d in alle_dicts(root) if d.get("__typename") == "SearchResultPageHeader" and isinstance(d.get("count"), int)), 0)
    for p in walk(root, lambda d: d.get("sku") and isinstance(d.get("price"), dict) and d.get("title")):
        pr = p["price"]
        prijs, nu = (pr.get("price") or 0) / 100, (pr.get("promoPrice") or 0) / 100
        if prijs <= 0 or p["sku"] in out or p.get("inAssortment") is False:
            continue
        naam = _net(p["title"])
        maat = (p.get("subtitle") or "").split("•")[0].strip(" .")
        label, tm = _jumbo_actie(p)
        if p.get("promotions") and not label:   # de actieprijs hoort bij een actie die nog niet of alleen online geldt
            nu = 0
        img = p.get("image") if isinstance(p.get("image"), str) else ""
        out[p["sku"]] = {"k": p["sku"], "n": naam, "p": prijs, "now": nu if 0 < nu < prijs else 0, "l": label, "tm": tm,
                         "z": maat or maat_uit_naam(naam), "u": "https://www.jumbo.com" + (p.get("link") or ""),
                         "i": img, "c": afdeling.van_naam(p.get("category")), "e": barcode(img.rsplit("/", 1)[-1])}
    return Pagina(list(out.values()), totaal)


# ---------------- Dirk en DekaMarkt ----------------
def detailresult(html, url):
    """Dirk en DekaMarkt gebruiken dezelfde webwinkel. Zo missen we ook de producten onder een euro niet:
    op het kaartje staat daar alleen '89'."""
    root = nuxt_data(html)
    if root is None:
        return None
    host = "https://" + urlparse(url).netloc
    out = {}
    for p in walk(root, lambda d: d.get("headerText") and isinstance(d.get("price"), dict) and d.get("url")):
        pr = p["price"]
        normaal, actie = float(pr.get("normalPrice") or 0), float(pr.get("offerPrice") or 0) if pr.get("isOffer") else 0
        prijs = normaal or float(pr.get("priceToShow") or 0)
        k = p.get("productId") or p["url"]
        if prijs <= 0 or k in out:
            continue
        teken = (pr.get("textPriceSign") or "").strip()
        label = teken if re.search(r"gratis|voor\s*\d|halve|korting|%", teken, re.I) else ""
        img = p.get("image") if isinstance(p.get("image"), str) and p["image"].startswith("https://") else ""
        out[k] = {"k": str(k), "n": _net(p["headerText"]), "p": round(prijs, 2), "now": round(actie, 2) if 0 < actie < prijs else 0,
                  "l": label, "z": _net(p.get("packaging")), "u": host + p["url"].replace(" ", "%20"),
                  "i": img + ("?width=190" if img and "?" not in img else ""), "c": afdeling.van_pad(host + p["url"].rsplit("/", 2)[0])}
    return Pagina(list(out.values()))


def detail_acties(html, host):
    """De aanbiedingenpagina van Dirk en DekaMarkt: elk product met zijn gewone prijs, zijn actieprijs en de einddatum."""
    root = nuxt_data(html)
    if root is None:
        return None
    nu, uit = datetime.now().isoformat()[:10], {}
    for o in alle_dicts(root):
        ps = o.get("products")
        if "offerId" not in o or not isinstance(ps, list):
            continue
        for p in ps:
            info = p.get("productInformation") or {}
            van, tot = str(p.get("startDate") or o.get("disclaimerStartDate") or "")[:10], str(p.get("endDate") or o.get("disclaimerEndDate") or "")[:10]
            if not p.get("productId") or not info.get("headerText") or (van and van > nu) or (tot and tot < nu):
                continue
            normaal, prijs = float(p.get("normalPrice") or 0), float(p.get("offerPrice") or 0)
            label = _net((p.get("productOffer") or {}).get("textPriceSign") or o.get("textPriceSign"))
            m = re.search(r"\bvan\s+(\d+[.,]\d{2})", str(o.get("packagingDescription") or ""), re.I)
            if m and prijs and normaal <= prijs < float(m.group(1).replace(",", ".")):   # 'Pak 2 stuks. VAN 7.99'
                normaal = float(m.group(1).replace(",", "."))
            uit[str(p["productId"])] = {"k": str(p["productId"]), "n": _net(info["headerText"]), "p": normaal or prijs, "now": prijs if 0 < prijs < normaal else 0,
                                        "l": label if parse_deal(label) else "", "tm": tot_en_met(tot), "z": _net(info.get("packaging")),
                                        "i": f"https://web-fileserver.{host}/{quote(info['image'], safe='')}?width=190" if info.get("image") else ""}
    return list(uit.values())


# ---------------- Hoogvliet ----------------
def hoogvliet(html, url=""):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(1))["props"]["pageProps"].get("fallbackData")
        d = json.loads(d) if isinstance(d, str) else d
    except (ValueError, KeyError, AttributeError):
        return None
    if not isinstance(d, dict) or "items" not in d:
        return None
    items = d["items"]
    out = {}
    for p in (items.values() if isinstance(items, dict) else items or []):
        if not isinstance(p, dict) or not p.get("sku") or p.get("is_promotion_group"):
            continue
        pr = (p.get("price_range") or {}).get("minimum_price") or {}
        prijs = float((pr.get("regular_price") or {}).get("value") or 0)
        nu = float((pr.get("final_price") or {}).get("value") or 0)
        if prijs <= 0 or p["sku"] in out:
            continue
        sub = p.get("sub_title_attributes") or {}
        meta = p.get("promotion_meta_data") or {}
        actie = p.get("is_promotion") and not p.get("is_promotion_online_only") and _tijd(meta.get("valid_from")) <= time.time()
        label = _net(p.get("discount_label")) if actie else ""
        if re.search("bezorg|spaar", label, re.I):
            label, actie = "", False
        paden = [c.get("url_path") for c in p.get("categories") or [] if c.get("url_path")]
        c = ""
        for pad in sorted(paden, key=lambda x: -x.count("/")):
            c = afdeling.van_pad("https://hoogvliet.nl/" + pad)
            if c:
                break
        img = ((p.get("small_image") or {}).get("url") or "")
        out[p["sku"]] = {"k": p["sku"], "n": _net(p.get("display_name") or p.get("name")), "p": round(prijs, 2),
                         "now": round(nu, 2) if actie and 0 < nu < prijs else 0, "l": label,
                         "tm": tot_en_met(meta.get("valid_to")) if actie else "",
                         "z": _inhoud(sub.get("volume"), sub.get("unit")), "u": "https://hoogvliet.nl" + (p.get("product_link") or "/" + (p.get("url_key") or "")),
                         "i": img, "c": c, "e": geldige_ean(p.get("gtin13"))}
    return Pagina(list(out.values()), d.get("total_count"), d.get("totalPages"), len(items or []))


# ---------------- Poiesz ----------------
def poiesz(html, url=""):
    root = nuxt_data(html)
    data = (root or {}).get("data") if isinstance(root, dict) else None
    if not isinstance(data, dict):
        return None
    blok = next((v for k, v in data.items() if k.startswith("subsubcat-products") and isinstance(v, dict)), None)
    if blok is None:
        return None
    c = afdeling.van_pad(url.split("?")[0])
    out = {}
    for p in blok.get("items") or []:
        prijs, was = float(p.get("price") or 0), float(p.get("strikeThroughPrice") or 0)
        if prijs <= 0 or not p.get("id") or p["id"] in out:
            continue
        actie = bool(p.get("promotion"))
        normaal = was if actie and was > prijs else prijs
        label = _net(p.get("promotionLabel")) if actie else ""
        m = re.match(r"^(\d+)\s+(?:flessen|stuks|pakken|zakken|bakjes?|blikken|potten|dozen|rollen|pakjes?|zakjes?|voor)\D*?(\d+[.,]\d{2})$", label, re.I)
        if m and int(m.group(1)) > 1:   # '2 flessen 4.00' -> '2 voor 4,00'
            label = f"{m.group(1)} voor {m.group(2).replace('.', ',')}"
        elif label.lower() == "aanbieding" or re.match(r"^(1\s+)*(per\s+)?\w*\s*\w+\s+\d+[.,]\d{2}$", label):
            label = ""   # '1 stuk 5.50' zegt niets meer dan de prijs zelf
        m = re.match(r"^([\d.,]+)\s*(\w+)", str(p.get("description") or ""))
        out[p["id"]] = {"k": str(p["id"]), "n": _net(p.get("name")), "p": round(normaal, 2), "now": round(prijs, 2) if normaal > prijs else 0,
                        "l": label, "z": _inhoud(m.group(1), m.group(2)) if m else "",
                        "u": f"https://webwinkel.poiesz-supermarkten.nl/boodschappen/producten/{p['id']}",
                        "i": f"{p['image']}?width=224" if str(p.get("image") or "").startswith("https://") else "", "c": c, "e": geldige_ean(p.get("ean"))}
    pg = blok.get("paging") or {}
    return Pagina(list(out.values()), pg.get("total"), pg.get("pages"), len(blok.get("items") or []))


def poiesz_product(html, nummer):
    """De prijs op de productpagina van Poiesz zelf: (prijs, barcode)."""
    root = nuxt_data(html)
    for p in walk(root, lambda d: str(d.get("id")) == str(nummer) and d.get("price") and d.get("name")):
        return round(float(p["price"]), 2), geldige_ean(p.get("ean"))
    return 0, ""


def poiesz_afdelingen(html):
    """Alle onderste afdelingen. Een laag hoger laat Poiesz maar 6 producten per soort zien."""
    root = nuxt_data(html)
    data = (root or {}).get("data") or {}
    best = []
    for v in data.values():
        if not isinstance(v, list) or not v or not isinstance(v[0], dict) or not v[0].get("subCategories"):
            continue
        out = []
        for a in v:
            for b in a.get("subCategories") or []:
                for d in b.get("subSubCategories") or []:
                    if a.get("url") and b.get("url") and d.get("url"):
                        out.append(f"https://webwinkel.poiesz-supermarkten.nl/boodschappen/{a['url']}/{b['url']}/{d['url']}")
        if len(out) > len(best):
            best = out
    return list(dict.fromkeys(best))


def poiesz_acties(html):
    """De folder van Poiesz: {artikelnummer: (code, tekst, geldig tot en met)}"""
    root = nuxt_data(html)
    try:
        folder = root["data"]["offers"]["offers"]
        cats = folder["categories"]
    except (KeyError, TypeError):
        return {}
    nu = datetime.now().isoformat()
    uit = {}
    for c in cats or []:
        for a in c.get("offers") or []:
            van, tot = a.get("validFrom") or folder.get("validFrom") or "", a.get("validUntil") or folder.get("validUntil") or ""
            if van > nu or (tot and tot[:10] < nu[:10]):
                continue
            l1, l2, prijs = _net(a.get("offerTypeLine1")), _net(a.get("offerTypeLine2")), float(a.get("newPriceLow") or 0)
            soort = a.get("promotionType")
            if soort == 2 and l1.isdigit() and int(l1) > 1 and prijs:
                tekst = f"{l1} voor {prijs:.2f}".replace(".", ",")
                code = f"n{l1}:{prijs:.2f}"
            elif soort == 4:   # 1+1 GRATIS, 2e HALVE PRIJS, 25% KORTING
                tekst = f"{l1} {l2}".lower()
                code = parse_deal(tekst)
            elif soort == 1 and prijs and a.get("newPriceHigh") == a.get("newPriceLow"):
                tekst, code = f"Nu € {prijs:.2f}".replace(".", ","), f"f{prijs:.2f}"
            else:
                continue
            if code:
                for i in a.get("productIDs") or []:
                    uit[str(i)] = (code, tekst, tot_en_met(tot))
    return uit


# ---------------- Vomar ----------------
def vomar(html, url):
    root = nuxt_data(html)
    if root is None:
        return None
    pad = [x for x in urlparse(url).path.split("/") if x]   # producten / vers / kaas
    if len(pad) < 3:
        return None
    c = afdeling.van_pad(url)
    out = {}
    for p in walk(root, lambda d: d.get("articleNumber") and "price" in d and d.get("description")):
        prijs = float(p.get("price") or 0)
        k = str(p["articleNumber"])
        if prijs <= 0 or k in out:
            continue
        naam = _net(p["description"])
        img = next((i.get("fileName") for i in p.get("images") or [] if i.get("fileName")), "")
        out[k] = {"k": k, "n": naam, "p": round(prijs, 2), "now": 0, "l": "", "z": _inhoud(p.get("contents"), p.get("unit")),
                  "u": f"https://www.vomar.nl/producten/{pad[1]}/{pad[2]}/{_slug(naam) or 'x'}/{k}",
                  "i": "https://d3vricquk1sjgf.cloudfront.net/" + img if img else "", "c": c}
    return Pagina(list(out.values())) if out else None


def vomar_afdelingen(html):
    root = nuxt_data(html)
    uit = []
    for d in ((root or {}).get("data") or {}).get("departments") or []:
        for g in d.get("mainGroups") or []:
            if g.get("to"):
                uit.append("https://www.vomar.nl" + g["to"])
    return list(dict.fromkeys(uit))


# ---------------- Lidl ----------------
ETEN = ("Food", "F+V", "Assortiment/Dierenbenodigdheden", "Assortiment/Levensmiddelen")   # de rest is uit de webshop: fietsen, matrassen


def _tijd(t):
    try:
        return datetime.fromisoformat(str(t).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0


def lidl(html, url="", nu=None):
    """Lidl zet per tegel alle gegevens in data-grid-data: vaste producten, weekacties en Lidl Plus-prijzen."""
    ruw = re.findall(r'data-grid-data="([^"]*)"', html)
    if not ruw:
        return Pagina([]) if "</html>" in html else None
    nu = nu or time.time()
    out, gezien = {}, 0
    for r in ruw:
        try:
            p = json.loads(_html.unescape(r))
        except ValueError:
            continue
        gezien += 1
        regio = next(iter((p.get("regionsPrices") or {}).values()), None) or {}
        toon, pr = p.get("price") or {}, regio.get("currentPrice") or p.get("price") or {}
        prijs = float(toon.get("price") or pr.get("price") or 0)   # de prijs zoals hij op de site staat
        k = str(next(iter(p.get("ians") or []), "") or p.get("erpNumber") or "")
        soort = p.get("category") or ""
        if prijs <= 0 or not k or not soort.startswith(ETEN):
            continue
        van, tot = p.get("storeStartDate") or 0, p.get("storeEndDate") or 0
        if van and van > nu + 12 * 3600:   # ligt nog niet in de winkel
            continue
        week = bool(van and tot > nu)      # een weekproduct; zonder begindatum hoort het bij het vaste assortiment
        naam = _lidl_naam(p)
        verpakking = _net((pr.get("packaging") or {}).get("text"))
        z = _lidl_maat(verpakking, _net((pr.get("basePrice") or {}).get("text")), prijs) or maat_uit_naam(naam)
        oud = max(float(x.get("oldPrice") or (x.get("discount") or {}).get("deletedPrice") or 0) for x in (toon, pr))
        normaal, actie, label, tm = (oud, prijs, "", tot_en_met(_tijd(pr.get("endDate")))) if oud > prijs else (prijs, 0, "", "")
        pl = (regio.get("currentLidlPlusPrice") or {}).get("price") or {}
        pp = float(pl.get("price") or 0)
        if pp and _tijd(pl.get("startDate")) <= nu <= (_tijd(pl.get("endDate")) or nu):
            vol = max(normaal, float(pl.get("oldPrice") or 0), float((pl.get("discount") or {}).get("deletedPrice") or 0))
            pv = _net((pl.get("packaging") or {}).get("text"))
            zelfde = not pv or not z or _lidl_maat(pv, "", pp) in ("", z, "1 stuk")
            if zelfde and pp < (actie or vol):
                normaal, actie, tm = vol, pp, tot_en_met(_tijd(pl.get("endDate")))
                label = f"Nu € {pp:.2f} met Lidl Plus".replace(".", ",")
        out[k] = {"k": k, "n": naam, "p": round(normaal, 2), "now": round(actie, 2), "l": label,
                  "tm": tm or (tot_en_met(tot) if week else ""), "z": z, "u": "https://www.lidl.nl" + (p.get("canonicalUrl") or ""),
                  "i": p.get("image") if str(p.get("image") or "").startswith("https://") else "", "c": afdeling.van_lidl(p, url), "e": ""}
        if week:
            out[k]["tot"] = int(tot)
    m = re.search(r'products-message="(\d+) product', html)
    return Pagina(list(out.values()), m.group(1) if m else 0, 1, gezien)


def lidl_onderverdeling(html):
    """Een afdeling laat er hooguit 48 zien. De onderverdeling (Fruit, Groenten, ...) geeft de rest."""
    return [f"https://www.lidl.nl/h/{_slug(_html.unescape(n))}/h{i}" for i, n in
            re.findall(r'data-testselector="s-navigation-pill-slide-(\d+)".{0,900}?data-label="([^"]+)"', html, re.S)]


def _lidl_naam(p):
    naam = _net(p.get("fullTitle") or p.get("title"))
    merk = _net((p.get("brand") or {}).get("name"))
    if merk and naam.lower().startswith(merk.lower()):
        rest = naam[len(merk):].strip()
        if rest.lower().startswith(merk.lower()):   # 'KORDAAT Kordaat premium pils'
            rest = rest[len(merk):].strip()
        naam = f"{merk.title() if merk.isupper() and len(merk) > 3 else merk} {rest}".strip()
    return naam[:1].upper() + naam[1:]


def _lidl_maat(verpakking, basis, prijs):
    v = re.sub(r"(\d+)\s*x\s*(\d+(?:[.,]\d+)?)\s*(l|ml|cl|g|kg)\b", r"\1 x \2 \3", verpakking.lower().replace("stk.", "stuk"))
    m = re.search(r"\d+(?:[.,]\d+)?\s*-\s*\d+(?:[.,]\d+)?\s*(g|ml|l|kg)\b", v)
    if not m:
        z = maat_uit_naam(v)
        if z:
            return z
        m = re.match(r"^(\d+)\s*(stuks?)\b", v)
        if m:
            return "1 stuk" if m.group(1) == "1" else f"{m.group(1)} stuks"
    # anders terugrekenen uit '1 KG = 9.18'
    m = re.match(r"^(\d+)\s*(kg|g|l|ml)\s*=\s*(\d+(?:[.,]\d+)?)$", basis.lower())
    if m and prijs:
        per = float(m.group(3).replace(",", ".")) / (int(m.group(1)) * {"kg": 1000, "g": 1, "l": 1000, "ml": 1}[m.group(2)])
        if per > 0:
            n = prijs / per
            n = round(n / 5) * 5 if n >= 50 else round(n)
            return _inhoud(n, "gram" if m.group(2) in ("kg", "g") else "ml")
    return "1 stuk" if "per stuk" in v else ""


# ---------------- Spar ----------------
def spar(html, url=""):
    """Elke tegel van Spar heeft een regel met naam, prijs en afdeling. ?p=9 geeft pagina 1 tot en met 9 in één keer."""
    delen = re.split(r'(?=<div id="product-tile-\d+")', html)[1:]
    if not delen:
        return None if "product-tile" in html else Pagina([])
    out = {}
    for d in delen:
        m = re.search(r'data-ga-product-data="([^"]+)"', d)
        a = re.search(r'<a href="(/[^"]*-(\d{5,})/)"', d)
        if not m or not a or a.group(2) in out:
            continue
        try:
            g = json.loads(_html.unescape(m.group(1)))
        except ValueError:
            continue
        prijs = float(g.get("Price") or 0)
        naam = _net(g.get("ProductName"))
        if prijs <= 0 or not naam:   # 'Lokaal' zonder prijs: verschilt per winkel
            continue
        tekst = [_net(x) for x in re.sub(r"<[^>]+>", "|", re.sub(r"<(script|svg|template)\b.*?</\1>", "", d, flags=re.S)).split("|") if _net(x)]
        z = next((x for x in tekst if re.match(r"^[\d.,]+\s*(gram|kilo\w*|liter|milliliter|centiliter|stuks?)$", x, re.I)), "")
        w = re.match(r"^([\d.,]+)\s*(\w+)$", z)
        img = re.search(r'data-src="(https://media\.spar\.nl/[^"]+)"', d)
        out[a.group(2)] = {"k": a.group(2), "n": naam, "p": round(prijs, 2), "now": 0, "l": "", "z": _inhoud(w.group(1), w.group(2)) if w else maat_uit_naam(naam),
                           "u": "https://www.spar.nl" + a.group(1), "i": img.group(1) if img else "",
                           "c": afdeling.van_pad("https://www.spar.nl/boodschappen/" + (g.get("ProductGroupUrl") or "")) or afdeling.van_pad(url.split("?")[0])}
    m = re.search(r"(\d+)\s*van de\s*(\d+)\s*producten", re.sub(r"<[^>]+>|\s+", " ", html[-400000:]))
    totaal = int(m.group(2)) if m else len(delen)
    return Pagina(list(out.values()), totaal, -(-totaal // 36), len(delen))


# ---------------- Action ----------------
# Alleen de afdelingen met spullen die je ook in een supermarkt koopt. Lampen, verf en speelgoed slaan we over.
ACTION = {
    "eten--drinken/drinken": "d", "eten--drinken/chips": "s", "eten--drinken/noten--snacks": "s", "eten--drinken/chocolade": "s",
    "eten--drinken/drop--snoep": "s", "eten--drinken/koek--bakproducten": "sk", "eten--drinken/voeding": "E",
    "huishouden/schoonmaakmiddelen": "h", "huishouden/sponzen-borstels": "h", "huishouden/afwasmiddelen": "h", "huishouden/vaatwastabletten": "h",
    "huishouden/wasmiddelen": "h", "huishouden/wasverzachters": "h", "huishouden/vlekverwijderaars": "h", "huishouden/toilet---keukenpapier": "h",
    "keuken/bakpapier-aluminium-huishoudfolie": "h", "multimedia/batterijen": "h",
    "persoonlijke-verzorging/shampoos": "p", "persoonlijke-verzorging/conditioners": "p", "persoonlijke-verzorging/haarmaskers-behandelingen": "p",
    "persoonlijke-verzorging/sprays-haargels-wax": "p", "persoonlijke-verzorging/gezichtsverzorging": "p", "persoonlijke-verzorging/lichaamsverzorging": "p",
    "persoonlijke-verzorging/bad--douche-artikelen": "p", "persoonlijke-verzorging/mondverzorging": "p", "persoonlijke-verzorging/ontharen--scheren": "p",
    "persoonlijke-verzorging/wattenschijfjes-staafjes": "p", "persoonlijke-verzorging/gezondheid": "p", "persoonlijke-verzorging/babyverzorging": "y",
    "huisdieren/dierenvoeding": "r", "huisdieren/hondenvoer": "r", "huisdieren/hondensnacks": "r", "huisdieren/kattenvoer": "r",
    "huisdieren/kattensnoepjes-snacks": "r"}


def action(html, url=""):
    """Elk product staat met gewone prijs, actieprijs en de data van de weekactie in de pagina; de barcode zit in de naam van de foto."""
    t, uit, gezien, lezer = rsc_text(html), {}, 0, json.JSONDecoder()
    c = ACTION.get("/".join(urlparse(url).path.strip("/").split("/")[2:4]), "")
    for m in re.finditer(r'"product":(?=\{"id":")', t):
        try:
            p = lezer.raw_decode(t, m.end())[0]
        except ValueError:
            continue
        gezien += 1
        pr = p.get("price") or {}
        nu, oud = (float((pr.get(a) or {}).get("amount") or 0) for a in ("current", "original"))
        link = p.get("href") or ""
        if nu <= 0 or p["id"] in uit or not link.startswith("https://www.action.com/"):   # shop.action.com is de webshop
            continue
        week = next((x for x in p.get("stickers") or [] if x.get("code") == "IS_DEAL"), None)
        d = re.search(r"t/m\s*(\d{1,2})-(\d{1,2})", str((week or {}).get("subValue") or ""))
        foto = str(p.get("image") or "").rsplit("/", 1)[-1]
        uit[p["id"]] = {"k": str(p["id"]), "n": _net(p.get("title")), "p": round(max(oud, nu), 2), "now": round(nu, 2) if oud > nu else 0, "l": "Weekactie" if week else "",
                        "tm": f"t/m {int(d.group(1))} {MAANDEN[int(d.group(2)) - 1]}" if d and 1 <= int(d.group(2)) <= 12 else "",
                        "z": _action_maat(p.get("description"), p.get("title")), "u": link,
                        "i": f"https://asset.action.com/image/upload/t_digital_product_image/w_256/{foto}.webp" if foto else "", "c": c, "e": barcode(foto)}
    m = re.search(r'number-of-items","children":\[(\d+)', t)
    if not gezien and not m:
        return None
    totaal = int(m.group(1)) if m else gezien
    return Pagina(list(uit.values()), totaal, -(-totaal // 24), gezien)


def _action_maat(tekst, naam=""):
    """'6 stuks | 210 gram' -> '210 g', '3 rollen | 90 vel | 2-laags' -> '3 rollen', '4-pack' -> '4 stuks'"""
    delen = [_net(x) for x in str(tekst or "").split("|")]
    z = "" if re.search(r"zak", naam or "", re.I) else maat_uit_naam(" ".join(delen))   # 'zakken 3 liter, 15 stuks': de liters zeggen niets
    if z:
        return z
    z = next((x for x in delen if re.match(r"^\d+\s*(stuks?|rollen|wasbeurten|tabletten|capsules|zakjes|theezakjes|vel|porties|meter)$", x, re.I)), "")
    m = re.match(r"^(\d+)-pack$", delen[0], re.I)
    return z or (f"{m.group(1)} stuks" if m else "")


# ---------------- Gall & Gall ----------------
def gall(html):
    """Elk kaartje heeft de gewone prijs en de korting in data-product. (Op het scherm staan de centen apart, dus van de tekst lezen gaat mis.)
    Prijzen die alleen met een betaald lidmaatschap gelden (Premium) nemen we niet over."""
    uit = {}
    for x in re.split(r'(?=<li\s+class="product-grid__product)', html)[1:]:
        m, a = re.search(r'data-product="([^"]+)"', x), re.search(r'href="(/[^"?#]+\.html)"', x)
        if not m or not a:
            continue
        try:
            p = json.loads(_html.unescape(m.group(1)))
        except ValueError:
            continue
        prijs, korting, k = float(p.get("price") or 0), float(p.get("discount") or 0), str(p.get("id") or "")
        if prijs <= 0 or not k or re.search(r"^(glas|accessoire|cadeaukaart|boek)", str(p.get("category") or ""), re.I):
            continue
        b = re.search(r'class="ptile_badges"[^>]*>(.*?)</div>', x, re.S)
        badge = _net(re.sub(r"<[^>]+>", " ", b.group(1))) if b else ""
        img = re.search(r'src="(https://static\.gall\.nl/[^"]+)"', x)
        n = re.match(r"^((?:\d+\s*x\s*)*)(\d+)\s*cl$", str(p.get("variant") or "").strip(), re.I)   # 70CL, 6X33CL, 4X6X33CL
        maal = 1
        for y in re.findall(r"\d+", n.group(1)) if n else []:
            maal *= int(y)
        uit[k] = {"k": k, "n": _net(p.get("name")), "p": round(prijs, 2), "now": round(prijs - korting, 2) if 0 < korting < prijs else 0,
                  "l": badge if parse_deal(badge) else "", "tm": "", "z": (f"{maal} x " if maal > 1 else "") + f"{n.group(2)} cl" if n else "",
                  "u": "https://www.gall.nl" + a.group(1), "i": _html.unescape(img.group(1)) if img else "", "c": "a"}
    return list(uit.values())


def gall_soorten(html):
    """De actiepagina's per soort drank (wijn, bier, likeuren, ...)."""
    return ["https://www.gall.nl" + x for x in dict.fromkeys(re.findall(r"""["'](/acties/[a-z-]+/)["']""", html))
            if not re.search(r"glaswerk|accessoires|folders|premium|miniaturen", x)]


# ---------------- Amazing Oriental ----------------
def amazing(html):
    """Alle weekaanbiedingen en langere acties van Amazing Oriental, met de geldigheid die boven elk blok staat."""
    out, nu, al = [], date.today(), set()
    for blok in re.split(r"(?=<h2)", html):
        tm = ""
        m = re.search(r"Geldig van\s*([^<]*?)\s*t/m\s*([^<]*)", blok)
        if m:
            van, tot = (dag_van(x) for x in m.groups())
            if (van and van > nu) or (tot and tot < nu):
                continue
            tm = f"t/m {tot.day} {MAANDEN[tot.month - 1]}" if tot else ""
        for k in re.split(r'(?=<div class="item">)', blok)[1:]:
            def g(c):
                m = re.search(rf'class="{c}[^"]*">([^<]*)<', k)
                return _net(m.group(1)) if m else ""
            naam = re.search(r"<h4>(.*?)</h4>", k, re.S)
            oud = _getal(g("original-price"))
            nieuw = _getal(g("new-price")) or oud   # bij '2 voor 5,00' staat er alleen de gewone prijs
            if not naam or not nieuw:
                continue
            naam, merk, per = _net(re.sub(r"<[^>]+>", " ", naam.group(1))), g("brand"), g("label").lower()
            if merk and merk.lower() not in ("dag vers", "vleesafdeling", "visafdeling", "vers") and not naam.lower().startswith(merk.lower()):
                naam = f"{merk} {naam}"
            url = re.search(r'href="(https://amazingoriental\.com/product/[^"]+)"', k)
            z = maat_uit_naam(naam) or {"per kilo": "1 kg", "per kg": "1 kg"}.get(per, "") or maat_uit_naam(per) or \
                maat_uit_naam((url.group(1) if url else "").rstrip("/").rsplit("/", 1)[-1].replace("-", " "))
            img = re.search(r'data-bg="(https://[^"]+)"', k)
            if (naam, nieuw) in al:   # staat soms in twee blokken
                continue
            al.add((naam, nieuw))
            out.append({"k": url.group(1) if url else naam, "n": naam, "p": max(oud, nieuw), "now": nieuw if oud > nieuw else 0, "l": g("promo") if parse_deal(g("promo")) else "",
                        "tm": tm, "z": z, "u": url.group(1) if url else "", "i": img.group(1) if img else ""})
    return out


def _getal(t):
    m = re.search(r"\d+(?:[.,]\d{1,2})?", t or "")
    return float(m.group(0).replace(",", ".")) if m else 0.0


def dag_van(t):
    """'05/01/2027', '29 december' of '29 dec' -> datum"""
    m = re.match(r"\s*(\d{1,2})[/-](\d{1,2})[/-](\d{4})", t or "")
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    m = re.match(r"\s*(\d{1,2})\s+([a-z]{3})", (t or "").lower())
    if not m:
        return None
    naam = {"maa": "mrt"}.get(m.group(2), m.group(2))
    if naam not in MAANDEN:
        return None
    nu = date.today()   # het dichtstbijzijnde jaar
    kan = [date(j, MAANDEN.index(naam) + 1, min(int(m.group(1)), 28 if naam == "feb" else 30 if naam in ("apr", "jun", "sep", "nov") else 31)) for j in (nu.year - 1, nu.year, nu.year + 1)]
    return min(kan, key=lambda d: abs((d - nu).days))


# ---------------- de officiële prijs op de productpagina (voor de steekproef) ----------------
def _producten(x):
    if isinstance(x, list):
        for y in x:
            yield from _producten(y)
    elif isinstance(x, dict):
        if "Product" in ([x.get("@type")] if isinstance(x.get("@type"), str) else x.get("@type") or []):
            yield x
        for y in x.values():
            yield from _producten(y)


def officiele_prijs(html):
    """(prijs, barcode) uit de gegevens die de winkel voor zoekmachines in de productpagina zet (schema.org), of (0, '')."""
    for blok in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S):
        try:
            d = json.loads(blok)
        except ValueError:
            continue
        for p in _producten(d):
            ean = p.get("gtin13") or p.get("Gtin13") or p.get("gtin") or ""
            ean = geldige_ean(ean[0] if isinstance(ean, list) and ean else ean)
            for o in p.get("offers") if isinstance(p.get("offers"), list) else [p.get("offers") or {}]:
                v = o.get("price") or o.get("Price") or o.get("lowPrice")
                if not v and o.get("priceSpecification"):
                    s = o["priceSpecification"]
                    v = (s[0] if isinstance(s, list) else s).get("price")
                try:
                    v = float(str(v).replace(",", "."))
                except (TypeError, ValueError):
                    continue
                if v > 0:
                    return round(v, 2), ean
            if ean:
                return 0, ean
    return 0, ""
