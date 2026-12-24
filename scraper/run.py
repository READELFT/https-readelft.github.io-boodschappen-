"""Alles in één keer: ons eigen assortiment, de aanbiedingen van vandaag en de open data samenvoegen tot de prijzen in de app.

Wat gaat voor?
1. Ons eigen assortiment (catalogus.py, elke nacht rechtstreeks van de site van de winkel).
2. Bij Albert Heijn: de schapprijzen uit de Bonuslijst, die we onthouden (ah_prijzen.json).
3. Pas als het niet anders kan: de open data van Checkjebon. Die prijzen kunnen oud zijn en krijgen een merkje.
Lezen we een winkel zelf helemaal, dan gebruiken we de open data van die winkel niet meer.

Gebruik:  python -m scraper.run            (alle winkels)
          python -m scraper.run ah jumbo   (alleen deze winkels voor aanbiedingen)
"""
import json
import os
import re
import shutil
import sys
import time
from datetime import date

import requests

from . import stores as S
from .apify_ah import ah_bonus, ah_geheugen
from . import locations
from .kruidvat import kruidvat
from .catalog import aldi_catalog
from . import historie, huismerk, kwaliteit, slot, verschil, zelfde
from .afdeling import Rader, van_pad
from .common import Blocked, Onbereikbaar, actie_tekst, barcode, log, maat_uit_naam, prijs_en_actie, unit_price, previous
from .catalogus import STORES as CAT_STORES, goede_naam, netjes as nette_naam, run_store
from .lezers import dag_van

BASE_URL = "https://raw.githubusercontent.com/supermarkt/checkjebon/main/data/supermarkets.json"
NAMES = {"kruidvat": "Kruidvat", "trekpleister": "Trekpleister", "action": "Action", "ekoplaza": "Ekoplaza", "gall": "Gall & Gall", "amazing": "Amazing Oriental", "ah": "Albert Heijn", "jumbo": "Jumbo", "lidl": "Lidl", "plus": "Plus", "dirk": "Dirk", "hoogvliet": "Hoogvliet",
         "dekamarkt": "DekaMarkt", "spar": "Spar", "vomar": "Vomar", "poiesz": "Poiesz", "aldi": "Aldi"}
OUT = os.path.join(os.path.dirname(__file__), "..", "site")
# Het begin van de productlinks. De app plakt het er weer voor; zo blijven de bestanden klein.
BASIS = {"jumbo": "https://www.jumbo.com/producten/", "plus": "https://www.plus.nl/product/", "dirk": "https://www.dirk.nl/boodschappen/",
         "dekamarkt": "https://www.dekamarkt.nl/producten/", "hoogvliet": "https://hoogvliet.nl/product/", "vomar": "https://www.vomar.nl/producten/",
         "poiesz": "https://webwinkel.poiesz-supermarkten.nl/boodschappen/producten/", "spar": "https://www.spar.nl/", "aldi": "https://www.aldi.nl/product/",
         "action": "https://www.action.com/nl-nl/p/", "amazing": "https://amazingoriental.com/product/", "gall": "https://www.gall.nl/"}


def bewaard(naam):
    """Een eigen bestand van de vorige keer. We zetten het meteen weer klaar, want wat niet in de map site staat, verdwijnt online.
    Is onze site niet bereikbaar, dan stopt de run hier. De site houdt dan gewoon de vorige versie."""
    d = previous(naam, streng=True)
    if d is not None:
        bewaar(naam, d)
    return d


def bewaar(naam, d):
    pad = os.path.join(OUT, naam)
    os.makedirs(os.path.dirname(pad), exist_ok=True)
    with open(pad, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))


def key_of(store, link):
    """Maak van een productlink een sleutel die we ook uit de aanbiedingen kunnen halen."""
    if store == "ah":
        m = re.match(r"(wi\d+)", link)
        return m.group(1) if m else ""
    if store == "jumbo":
        return link.rstrip("/").rsplit("-", 1)[-1]
    if store == "plus":
        m = re.search(r"-(\d+)$", link)
        return m.group(1) if m else ""
    if store == "aldi":
        m = re.search(r"-(\d{5,})\.html", link)
        return m.group(1) if m else ""
    if store == "hoogvliet":   # artikelnummer achteraan; de open data heeft dat niet
        m = re.search(r"-(\d{6,})/?$", link)
        return m.group(1) if m else link.strip("/").split("/")[-1]
    if store == "dirk":
        return link.strip("/").split("/")[-1]
    if store == "lidl":   # de open data gebruikt het artikelnummer als link
        return link if link.isdigit() else ""
    if store in ("spar", "vomar", "poiesz"):   # artikelnummer achteraan de link
        m = re.search(r"(\d{4,})/?$", link)
        return m.group(1) if m else ""
    return ""


def base_rows():
    log("Basisprijzen ophalen (open data van Checkjebon.nl)…")
    data = requests.get(BASE_URL, timeout=120).json()
    stores, rows = [], []
    for s in data:
        if not s.get("d"):
            continue
        si = len(stores)
        stores.append({"id": s["n"], "n": NAMES.get(s["n"], s.get("c", s["n"])), "u": s["u"]})
        for p in s["d"]:
            pr = p.get("p")
            if not isinstance(pr, (int, float)) or pr <= 0:
                continue
            if s["n"] == "lidl" and re.search(r"-\d{6,}\s*$", p["n"]):  # non-food uit de Lidl-webshop
                continue
            up, unit = unit_price(pr, p.get("s") or "")
            # [winkel, naam, prijs, verpakking, link, was, prijs/eenheid, eenheid, actiecode, actietekst, geldig t/m, foto, barcode]
            rows.append([si, p["n"], pr, p.get("s") or "", p["l"], 0, up, unit, "", "", "", "", ""])
    return stores, rows


def _nm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def _maat(s):
    """Inhoud als vergelijkbare waarde: '1,5 liter', 'Per 1500 ml' en '150 cl' worden gelijk. Onbekend = None."""
    t = (s or "").lower().replace(",", ".")
    m = re.search(r"(?:(\d+)\s*x\s*)?(\d+(?:\.\d+)?)\s*(kilogram|kg|kilo|gram|gr|g|milliliter|ml|centiliter|cl|deciliter|dl|liter|ltr|lt|l|stuks?|st)\b", t)
    if not m:
        return None
    n, u = int(m.group(1) or 1) * float(m.group(2)), m.group(3)
    if u in ("kg", "kilo", "kilogram"):
        return "g", round(n * 1000)
    if u in ("gram", "gr", "g"):
        return "g", round(n)
    if u in ("liter", "ltr", "lt", "l", "ml", "milliliter", "cl", "centiliter", "dl", "deciliter"):
        return "ml", round(n * {"ml": 1, "milliliter": 1, "cl": 10, "centiliter": 10, "dl": 100, "deciliter": 100}.get(u, 1000))
    return "st", round(n)


def prijs_van(it):
    """Gewone prijs, actiecode, tekst en einddatum van een product uit ons eigen assortiment."""
    prijs = it.get("p") or 0
    if time.time() - (it.get("t") or 0) > 40 * 3600:   # lang niet gezien: de actie kan al voorbij zijn
        return prijs, "", "", ""
    normaal, code = prijs_en_actie(prijs, it.get("now") or 0, it.get("l"))
    if code:
        return normaal, code, actie_tekst(code, it.get("l"), normaal), it.get("tm") or ""
    return normaal, "", "Alleen deze week" if it.get("tot") else "", (it.get("tm") or "") if it.get("tot") else ""


def laad_catalogi(net=()):
    """Ons eigen assortiment van vannacht, per winkel (zie catalogus.py). net = winkels die deze run zelf net gelezen heeft."""
    uit, nu = {}, time.time()
    for store in CAT_STORES:
        if store in net:
            with open(os.path.join(OUT, "catalogus", f"{store}.json"), encoding="utf-8") as f:
                data = json.load(f)
        else:
            data = bewaard(f"catalogus/{store}.json")
        items = [it for it in map(nette_naam, ((data or {}).get("items") or {}).values())
                 if goede_naam(it.get("n")) and it.get("p") and not (it.get("tot") and it["tot"] < nu)]
        if not items:
            continue
        laatst = max(it.get("t") or 0 for it in items)
        uit[store] = {"items": items, "note": data.get("note", ""), "date": data.get("date", ""), "laatst": laatst,
                      "storing": list(data.get("storing") or {}), "volledig": bool((data.get("kwaliteit") or {}).get("volledig")) and nu - laatst < 5 * 86400}
    return uit


def kapotte_afdeling(rows, si, c, cat):
    """Doet één afdeling van de winkel het niet (zoals het fruit bij Vomar), dan houden we daar de open data aan."""
    codes = {van_pad(u) for u in c.get("storing", ())} - {"", "E"}
    if not codes:
        return []
    rader = Rader((it["n"], it.get("c") or "") for x in cat.values() for it in x["items"])
    eigen = {_nm(it["n"]) for it in c["items"]}
    return [r for r in rows if r[0] == si and _nm(r[1]) not in eigen and rader.raad(r[1]) in codes]


def vers(cat, store):
    """Is deze winkel vannacht helemaal gelezen? Dan staan alle acties er al bij."""
    c = cat.get(store)
    return bool(c and c["volledig"] and time.time() - c["laatst"] < 30 * 3600)


def add_catalogus(stores, rows, status, afd=None, cat=None, twijfel=None):
    """Zet ons eigen assortiment in de lijst. Geeft de regels uit de open data die we niet meer op de site van de winkel zien.
    twijfel: hier komen de regels bij waarvan de prijs oud kan zijn, terwijl het product nog wel bestaat."""
    afd = {} if afd is None else afd
    twijfel = [] if twijfel is None else twijfel
    sidx = {s["id"]: i for i, s in enumerate(stores)}
    stale, cat = [], laad_catalogi() if cat is None else cat
    for store, c in cat.items():
        items = c["items"]
        if store not in sidx:
            sidx[store] = len(stores)
            stores.append({"id": store, "n": NAMES.get(store, store), "u": ""})
        si, lidl = sidx[store], store == "lidl"
        if c["volledig"] and not lidl:   # wij lezen deze winkel zelf helemaal: weg met de open data
            houd = kapotte_afdeling(rows, si, c, cat)
            for r in houd:
                r[4] = r[4] if r[4].startswith("http") else (stores[si].get("u") or "") + r[4]
            ids = {id(r) for r in houd}
            rows[:] = [r for r in rows if r[0] != si or id(r) in ids]
            stores[si]["u"] = BASIS.get(store, "")
        by_key, by_name = {}, {}
        for i, r in enumerate(rows):
            if r[0] != si:
                continue
            k = key_of(store, r[4])
            if k:
                by_key[k] = i
            by_name.setdefault(_nm(r[1]), []).append(i)
        names = {}
        for it in items:
            names[_nm(it["n"])] = names.get(_nm(it["n"]), 0) + 1
        used = set()   # elke regel krijgt hooguit van één product de prijs
        nummer = (lambda it: it.get("k") or "") if lidl else (lambda it: key_of(store, it.get("u") or ""))
        item_keys = {nummer(it) for it in items} - {""}
        upd = new = 0
        for it in items:
            prijs, code, text, tm = prijs_van(it)
            k = nummer(it)
            i = by_key.get(k) if k else None
            if i is None and not lidl:   # geen artikelnummer: zelfde naam mag alleen als ook de inhoud klopt
                nm, size = _nm(it["n"]), _maat(it.get("z") or it["n"])
                same = [j for j in by_name.get(nm, []) if j not in used and key_of(store, rows[j][4]) not in item_keys]
                i = next((j for j in same if size and _maat(rows[j][3] or rows[j][1]) == size), None)
                if i is None and len(same) == 1 and names[nm] == 1 and not (size and _maat(rows[same[0]][3] or rows[same[0]][1])):
                    i = same[0]   # inhoud onbekend, maar er is maar één product met deze naam
            z = it.get("z") or maat_uit_naam(it["n"])
            if i is None:
                i = len(rows)
                rows.append([si, it["n"], prijs, z, it.get("u") or "", 0, 0, "", "", "", "", "", ""])
                new += 1
            else:
                upd += 1
            used.add(i)
            r = rows[i]
            if it.get("u") and (lidl or store == "dekamarkt"):   # de links in de open data werken hier niet
                r[4] = it["u"]
            if lidl or (store == "vomar" and len(it["n"]) > len(r[1])):   # in de open data zijn deze namen afgekapt
                r[1] = it["n"]
            r[2], r[3] = prijs, (z or r[3]) if lidl else (r[3] or z)
            r[6], r[7] = unit_price(prijs, r[3])
            r[11], r[12] = it.get("i") or r[11], it.get("e") or r[12]
            if code or text:
                r[8], r[9], r[10] = code, text, tm
            a = it.get("c") if "c" in it else van_pad(it.get("pg") or "")
            if a:
                afd[id(r)] = a
        rest = [i for i, r in enumerate(rows) if r[0] == si and i not in used]
        if lidl:   # lidl.nl laat maar een deel van de winkel zien: de rest blijft staan, met een merkje
            al = {(_nm(rows[i][1]), _maat(rows[i][3] or rows[i][1])) for i in used}
            dubbel = {i for i in rest if (_nm(rows[i][1]), _maat(rows[i][3] or rows[i][1])) in al}
            twijfel += [rows[i] for i in rest if i not in dubbel]
            rows[:] = [r for i, r in enumerate(rows) if i not in dubbel]
        elif not c["volledig"] and len(items) >= 1000 and len(items) >= 0.4 * (len(rest) + upd):   # alleen als ons eigen assortiment redelijk volledig is
            stale += [rows[i] for i in rest]
        else:
            twijfel += [rows[i] for i in rest]
        hoe = "alleen eigen gegevens" if c["volledig"] and not lidl else f"{upd} prijzen bijgewerkt, {new} nieuw"
        status[f"assortiment {store}"] = f"{len(items)} producten van de eigen site ({hoe}) · {c['note']} · {c['date']}"
        log(f"assortiment {store}: {upd} bijgewerkt, {new} nieuw")
    return stale


def ah_prijzen(stores, rows, afd, status, laatst, vandaag=None):
    """Albert Heijn weigert automatische bezoekers, dus we lezen de winkel zelf niet. Wel zien we elke week de schapprijzen in de
    Bonuslijst, en die onthouden we. Geeft de regels waarvan de prijs oud kan zijn. laatst = sinds dan staat de open data stil."""
    vandaag = vandaag or date.today().isoformat()
    dagen = lambda d: (date.fromisoformat(vandaag) - date.fromisoformat(d[:10])).days
    oud = (bewaard("ah_prijzen.json") or {}).get("p") or {}
    try:
        with open(os.path.join(OUT, "ah_bonus.json"), encoding="utf-8") as f:
            lijst = json.load(f)
    except (OSError, ValueError):
        lijst = None
    onthouden = {k: x for k, x in ah_geheugen(lijst, oud).items() if dagen(x[6]) <= 400}
    if onthouden:
        bewaar("ah_prijzen.json", {"date": vandaag, "p": onthouden})
    si = next((i for i, s in enumerate(stores) if s["id"] == "ah"), None)
    if si is None:
        return []
    regels = {key_of("ah", r[4]): r for r in rows if r[0] == si}
    fris, nieuw = set(), 0
    for k, (naam, prijs, z, link, img, c, d) in onthouden.items():
        r = regels.get(k)
        if r is None:
            if dagen(d) > 120:   # lang niet gezien en ook niet in de open data: waarschijnlijk weg
                continue
            r = [si, naam, prijs, z, link, 0, 0, "", "", "", "", img, ""]
            rows.append(r)
            nieuw += 1
        r[1], r[2], r[3], r[11] = naam, prijs, z or r[3], img or r[11]
        r[6], r[7] = unit_price(prijs, r[3])
        if c:
            afd[id(r)] = c
        if dagen(d) <= 60:
            fris.add(id(r))
    alle = [r for r in rows if r[0] == si]
    stil = dagen(laatst) > 21
    status["prijzen ah"] = f"{len(fris)} van de {len(alle)} schapprijzen vers uit de Bonuslijst ({nieuw} producten erbij)" + \
        (f"; de rest komt uit de open data, die staat stil sinds {laatst}" if stil else "")
    return [r for r in alle if id(r) not in fris] if stil else []


def scrape(selected, cat=None):
    cat = cat or {}
    found, status = {}, {}
    plain = {"jumbo": S.jumbo, "ah": S.ah, "dirk": S.dirk}
    al = {s for s in ("jumbo", "hoogvliet", "action") if s in selected and vers(cat, s)}   # die acties staan al in ons eigen assortiment
    for s in al:
        status[s] = "acties staan bij het eigen assortiment"
    if "ah" in selected and os.environ.get("APIFY_TOKEN"):
        # AH weigert verzoeken vanaf GitHub; met een Apify-sleutel halen we de bonus daar op.
        del plain["ah"]
        try:
            promos, status["ah"] = ah_bonus(OUT)
            if promos is not None:
                found["ah"] = promos
        except Exception as e:
            status["ah"] = f"fout: {type(e).__name__}: {e}"
        log(f"ah: {status['ah']}")
    for s, fn in plain.items():
        if s not in selected or s in al:
            continue
        try:
            found[s] = fn()
            note = getattr(fn, "note", "")
            status[s] = f"{len(found[s])} aanbiedingen" + (f" ({note})" if note else "")
        except Blocked as e:
            status[s] = f"overgeslagen: {e}"
        except Exception as e:
            status[s] = f"fout: {type(e).__name__}: {e}"
        log(f"{s}: {status[s]}")
    cards = [s for s in S.CARD_STORES if s in selected and s not in al]
    if cards:
        try:
            res = S.card_stores(cards)
        except Exception as e:
            res = {}
            log(f"browser-winkels: fout {e}")
        for s in cards:
            if s in res:
                found[s] = res[s]
                note = S.card_store.notes.get(s, "")
                status[s] = f"{len(res[s])} aanbiedingen" + (f" ({note})" if note else "")
            else:
                note = S.card_store.notes.get(s, "")
                status[s] = "overgeslagen" + (f" ({note})" if note else "")
    for s in ("lidl", "poiesz"):
        status.setdefault(s, "acties staan bij het eigen assortiment")
    for s in ("spar", "vomar"):
        status.setdefault(s, "geen aanbiedingen online beschikbaar (alleen in folder of per winkel)")
    for s in ("nettorama", "boni", "boons", "da", "etos"):
        status.setdefault(s, "alleen folder (geen prijzen online, of de winkel weert automatische bezoekers)")
    return found, status


def merge(stores, rows, found, afd=None):
    """Zet de aanbiedingen bij de producten. Wat we nog niet kennen, komt erbij. afd: {id(rij): afdeling}"""
    afd = {} if afd is None else afd
    sidx = {s["id"]: i for i, s in enumerate(stores)}
    for s in found:
        if s not in sidx:
            sidx[s] = len(stores)
            stores.append({"id": s, "n": NAMES.get(s, s), "u": BASIS.get(s, "")})
    per_key, per_naam = {}, {}
    for i, r in enumerate(rows):
        k = key_of(stores[r[0]]["id"], r[4])
        if k:
            per_key[(r[0], k)] = i
        per_naam.setdefault((r[0], _nm(r[1])), []).append(i)
    linked = extra = 0
    for s, promos in found.items():
        si = sidx[s]
        for p in promos:
            i = per_key.get((si, p["key"])) if p["key"] else None
            if i is None:   # geen artikelnummer: precies dezelfde naam, en de inhoud spreekt elkaar niet tegen
                maat = _maat(p["size"])
                kan = [j for j in per_naam.get((si, _nm(p["title"])), []) if not maat or _maat(rows[j][3] or rows[j][1]) in (None, maat)]
                i = kan[0] if len(kan) == 1 else None
            if i is not None:
                r = rows[i]
                if p.get("vast") and p["was"]:   # de gewone prijs van vandaag
                    r[2] = p["was"]
                    r[6], r[7] = unit_price(r[2], r[3])
                code, text = p["code"], p["text"]
                if not code and 0 < p["now"] < r[2] - 0.004:
                    code = f"f{p['now']:.2f}"
                    text = actie_tekst(code, "", r[2])
                if code or (text and not r[8]):
                    r[8], r[9], r[10] = code, text, p["until"] or r[10]
                r[11], r[12] = r[11] or p["img"], r[12] or p.get("ean") or ""
                linked += 1
                continue
            normal = p["was"] or p["now"]
            if not normal or not p["title"]:
                continue
            up, unit = unit_price(normal, p["size"])
            rows.append([si, p["title"], normal, p["size"], p["url"], 0, up, unit, p["code"], p["text"], p["until"], p["img"], p.get("ean") or ""])
            if p.get("afd"):
                afd[id(rows[-1])] = p["afd"]
            extra += 1
    log(f"Aanbiedingen gekoppeld aan producten: {linked}, los toegevoegd: {extra}")


def vasthouden(stores, rows, afd, status, vandaag=None):
    """Aldi, Amazing Oriental en Gall lezen we alleen in deze run. Lukt dat een keer niet, dan houden we de producten van de vorige keer,
    hooguit een week. Geeft {winkel: datum van die prijzen}."""
    vandaag, uit = vandaag or date.today(), {}
    idx = previous("prijzen/index.json") or {}
    for s in idx.get("stores") or []:
        w = s["id"]
        if w not in ("aldi", "amazing", "gall") or s.get("c", 0) < 20:
            continue
        si = next((i for i, x in enumerate(stores) if x["id"] == w), None)
        nu = sum(1 for r in rows if r[0] == si)
        d = s.get("d") or idx["date"]
        dagen = (vandaag - date.fromisoformat(d)).days
        if nu >= 0.6 * s["c"] or dagen > 7:
            continue
        oud = fotos_terug([r for f in s.get("f") or [] for r in previous(f) or []], w)
        if len(oud) <= nu:
            continue
        if si is None:
            si = len(stores)
            stores.append({"id": w, "n": NAMES.get(w, w), "u": BASIS.get(w, "")})
        rows[:] = [r for r in rows if r[0] != si]
        for r in oud:
            r = [si] + r[1:] + [""] * (15 - len(r))
            tot = dag_van(str(r[10]).replace("t/m ", ""))
            if (tot and tot < vandaag) or (not tot and dagen > 1):   # deze actie is voorbij, of dat weten we niet meer
                r[8] = r[9] = r[10] = ""
            r[4] = r[4] if not r[4] or r[4].startswith("http") else (s.get("u") or "") + r[4]
            rows.append(r[:13])
            if r[14] and str(r[14]).islower():
                afd[id(rows[-1])] = "E" if r[14] == "e" else r[14]
        uit[w] = d
        status[w] = f"{status.get(w, '')} · nu maar {nu} producten te lezen, de {len(oud)} van {d} blijven staan".strip(" ·") + \
            (f" (al {dagen} dagen niet gelezen)" if dagen >= 3 else "")
        log(f"{w}: {status[w]}")
    return uit


ROMMEL = re.compile(r"statiegeld|emballage|\bdisplay\b|test ?artikel|testsie|voucher|\bcoupon|kras ?(?:& ?win|actie)|spaarkaart|^[\[(]x[\])]|^\+ ?refill|"
                    r"heffing sup|plakkaat|poster\b|^\d+\.\d+\.\d+$", re.I)


def netjes(rows, stores=()):
    """Interne regels van winkels eruit ('Mars display 0.01', 'Test artikel'), en de prijs per kilo of liter ook als de inhoud alleen in de naam staat."""
    lidl = next((i for i, s in enumerate(stores) if s["id"] == "lidl"), None)   # alleen in de open data van Lidl staan zulke regels
    rows[:] = [r for r in rows if r[2] >= 0.05 and not (r[0] == lidl and ROMMEL.search(r[1]))]
    for r in rows:
        if not r[3]:
            z = maat_uit_naam(r[1])
            if z:
                r[3] = z
                r[6], r[7] = unit_price(r[2], z)


def laatste_controle(stores, rows, stale, afd, status, twijfel=(), oud=(), ongeveer=()):
    """Acties narekenen, prijswacht, opruimen, dubbele eruit, afdelingen en merkjes. Gaat hier iets mis, dan gaan de prijzen gewoon door.
    Merkjes (14e veld): 1 = prijs mogelijk oud, komt lager in de lijst · 2 = oude prijs van Albert Heijn · 3 = ongeveer goed: niet zelf gelezen, maar pas nog
    veranderd in de open data (Lidl), of overgenomen van hetzelfde product bij Jumbo of Plus (Albert Heijn). Prijzen met 1 of 2 tellen in de app niet mee voor de goedkoopste winkel, met 3 wel."""
    try:
        netjes(rows, stores)
        weg = kwaliteit.acties(stores, rows)
        status["acties nagerekend"] = f"{sum(1 for r in rows if r[8])} goed, {len(weg)} weggehaald" + (": " + "; ".join(weg[:10]) if weg else "")
    except Exception as e:
        status["acties nagerekend"] = f"fout: {type(e).__name__}: {e}"
    try:
        stand, vast = kwaliteit.prijswacht(stores, rows, kwaliteit.vorige_prijzen(key_of), bewaard("prijswacht.json") or {}, key_of)
        bewaar("prijswacht.json", stand)
        status["vreemde prijzen tegengehouden"] = f"{len(vast)} producten" + (": " + "; ".join(vast[:15]) if vast else "")
    except Exception as e:
        status["vreemde prijzen tegengehouden"] = f"fout: {type(e).__name__}: {e}"
    try:
        blijft, stand, weg = kwaliteit.opruimen(stores, rows, stale, bewaard("oud.json") or {}, key_of, _nm, _maat)
        blijft, n = kwaliteit.dubbel(blijft)
        bewaar("oud.json", stand)
        rows[:] = blijft
        status["opgeruimd"] = f"{weg} verdwenen producten en {n} dubbele weggehaald"
    except Exception as e:
        status["opgeruimd"] = f"fout: {type(e).__name__}: {e}"
    for lijst, merk in ((ongeveer, 3), (stale, 1), (twijfel, 1), (oud, 2)):
        for r in lijst:
            if len(r) == 13 and not r[8] and not r[9]:   # staat hij in de aanbiedingen, dan bestaat hij nog en is de prijs van nu
                r.append(merk)
    try:
        z, g = kwaliteit.afdelingen(rows, afd)
        status["afdelingen"] = f"{z} van de winkel zelf, {g} geschat, {len(rows) - z - g} onbekend"
    except Exception as e:
        status["afdelingen"] = f"fout: {type(e).__name__}: {e}"


def compact(stores, rows):
    """Maakt prices.json kleiner. Cloudflare Pages weigert bestanden boven 25 MiB, en bezoekers met weinig
    databundel downloaden dit bestand op hun telefoon. De app leest ontbrekende velden achteraan als leeg."""
    out = []
    for r in rows:
        r = list(r)
        base = stores[r[0]].get("u") or ""
        if base and r[4].startswith(base) and len(r[4]) > len(base):
            r[4] = r[4][len(base):]   # de app zet het begin van de link er zelf weer voor
        r[2] = round(r[2], 2)
        if r[11]:   # Aldi levert foto's van 1440 pixels breed; wij tonen ze klein
            r[11] = r[11].replace("width=1440", "width=240").replace("height=1440", "height=240").replace("canvas=1440%2C1440", "canvas=240%2C240")
            r[11] = r[11].replace("rendition=800x800_WEBP", "rendition=200x200_WEBP")   # Albert Heijn
        while r[-1] == "":
            r.pop()
        out.append(r)
    return out


def barcodes_erbij(rows):
    """Jumbo en Action zetten de barcode in de naam van de foto. Zo kennen we er duizenden, ook van producten die vannacht niet gelezen zijn."""
    for r in rows:
        if not r[12] and r[11]:
            r[12] = barcode(r[11].split("?")[0].rsplit("/", 1)[-1])
    codes = [str(r[12]).lstrip("0") for r in rows if r[12]]
    return f"{len(set(codes))} verschillende, bij {len(codes)} producten"


def schrijf_codes(stores, rijen, folder):
    """Kleine bestanden voor de scanner van de app: barcode -> [groep, naam, inhoud, foto, {winkel: [prijs, actiecode]}].
    Zo vindt de app een product ook als iemand de winkel waarvan we de barcode kennen niet aan heeft staan.
    Alle codes met dezelfde twee cijfers vóór het laatste cijfer staan bij elkaar: per scan is dan maar één klein bestand nodig."""
    def veld(r, k):
        return r[k] if len(r) > k else ""
    groep, per_code, bak = {}, {}, {}
    for r in rijen:
        if veld(r, 15):
            groep.setdefault(r[15], []).append(r)
        if veld(r, 12):
            per_code.setdefault(str(r[12]).lstrip("0"), []).append(r)
    for code, zelf in per_code.items():
        nr = max((veld(r, 15) for r in zelf), key=lambda g: len(groep.get(g, [])))
        alle = groep.get(nr, []) + [r for r in zelf if veld(r, 15) != nr or not nr]
        kort = min((r for r in alle if " " in r[1]), key=lambda r: (len(r[1]), r[1]), default=zelf[0])   # de kortste naam vindt de meeste andere winkels
        prijs = {}
        for r in sorted(alle, key=lambda r: (veld(r, 13) == 1, r[2])):
            prijs.setdefault(stores[r[0]]["id"], [r[2]] + ([r[8]] if veld(r, 8) else []))
        bak.setdefault(code[-3:-1], {})[code] = [nr, kort[1], kort[3] or next((r[3] for r in alle if r[3]), ""),
                                                 next((r[11] for r in zelf + alle if veld(r, 11)), ""), prijs]
    if bak:
        os.makedirs(os.path.join(folder, "codes"))
    for k, d in bak.items():
        with open(os.path.join(folder, "codes", f"{k}.json"), "w", encoding="utf-8") as f:
            json.dump(dict(sorted(d.items())), f, ensure_ascii=False, separators=(",", ":"))
    return len(per_code)


PART_MAX = 20 * 1048576    # zo groot mag één bestand worden; Cloudflare weigert boven 25 MiB
FOTO_BAK = 512             # zoveel foto-adressen staan er in één klein bestand


def schrijf_fotos(rijen, folder, name):
    """De adressen van de foto's zijn een derde van alles wat een telefoon moet ophalen, terwijl je er maar een paar ziet.
    Daarom staan ze apart, per 512 bij elkaar, en staat in de rij alleen nog het nummer. Het eerste veld van zo'n bestand is het
    begin dat alle adressen gemeen hebben. Geeft het aantal bestanden."""
    fotos = []
    for r in rijen:
        if len(r) > 11 and r[11]:
            fotos.append(r[11])
            r[11] = len(fotos)
    if fotos:
        os.makedirs(os.path.join(folder, "foto"), exist_ok=True)
    for k in range(0, len(fotos), FOTO_BAK):
        deel = fotos[k:k + FOTO_BAK]
        begin = os.path.commonprefix(deel)
        with open(os.path.join(folder, "foto", f"{name}-{k // FOTO_BAK}.json"), "w", encoding="utf-8") as f:
            json.dump([begin] + [x[len(begin):] for x in deel], f, ensure_ascii=False, separators=(",", ":"))
    return -(-len(fotos) // FOTO_BAK)


def fotos_terug(rijen, sid):
    """De nummers uit schrijf_fotos weer omzetten naar adressen (voor producten van de vorige keer)."""
    name, bak = re.sub(r"[^a-z0-9]+", "-", sid.lower()), {}
    for r in rijen:
        if len(r) > 11 and isinstance(r[11], int):
            k, n = divmod(r[11] - 1, FOTO_BAK)
            if k not in bak:
                bak[k] = previous(f"prijzen/foto/{name}-{k}.json") or []
            r[11] = bak[k][0] + bak[k][n + 1] if len(bak[k]) > n + 1 else ""
    return rijen


def write_split(stores, rows, today, out=None, part_max=PART_MAX, datum=None, lees=None):
    """Schrijft de prijzen per winkel weg in site/prijzen/. Een te grote winkel wordt in delen geknipt.
    De app leest eerst index.json en haalt daarna alleen de winkels op die iemand aan heeft staan.
    De datum staat alleen in index.json: zo blijft een winkel zonder wijzigingen exact gelijk en
    hoeft de telefoon die niet opnieuw te downloaden.
    Daarnaast schrijft verschil.py elke winkel als een basisbestand met alleen de wijzigingen sindsdien. lees = functie(naam) die een bestand
    van de vorige versie van de site geeft; zonder lees beginnen we met een nieuwe basis."""
    folder = os.path.join(out or OUT, "prijzen")
    vorig = {x["id"]: x for x in ((lees("prijzen/index.json") if lees else None) or {}).get("stores", [])}
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    per, rijen = {}, compact(stores, rows)
    try:
        codes = schrijf_codes(stores, rijen, folder)
    except Exception as e:   # zonder deze bestanden zoekt de scanner op naam; de prijzen gaan voor
        log(f"codes voor de scanner: fout {type(e).__name__}: {e}")
        codes = 0
    for r in rijen:
        per.setdefault(r[0], []).append(r)
    index = []
    for si, st in enumerate(stores):
        name = re.sub(r"[^a-z0-9]+", "-", st["id"].lower())
        basis = {}
        try:   # moet vóór schrijf_fotos: daarna staat er een nummer in plaats van het adres van de foto
            if per.get(si):
                basis = verschil.schrijf(folder, name, [[0] + r[1:] for r in per[si]], verschil.vorige_basis(vorig.get(st["id"]), lees) if lees else None, today)
        except (OSError, ValueError, KeyError, TypeError, IndexError) as e:   # dan gebruikt de app de gewone bestanden
            log(f"basisbestand {st['id']}: fout {type(e).__name__}: {e}")
        baks = schrijf_fotos(per.get(si, []), folder, name)
        lines = [json.dumps([0] + r[1:], ensure_ascii=False, separators=(",", ":")) for r in per.get(si, [])]
        parts, cur, size = [], [], 0
        for x in lines:
            n = len(x.encode()) + 2
            if cur and size + n > part_max:
                parts.append(cur)
                cur, size = [], 0
            cur.append(x)
            size += n
        if cur:
            parts.append(cur)
        files, total = [], 0
        for k, part in enumerate(parts, 1):
            f = f"prijzen/{name}-{k}.json"
            data = ("[" + ",\n".join(part) + "]").encode()
            with open(os.path.join(out or OUT, f), "wb") as fh:
                fh.write(data)
            files.append(f)
            total += len(data)
        index.append({"id": st["id"], "n": st["n"], "u": st.get("u") or "", "c": len(lines), "b": total, "f": files, "fo": baks, **basis})
        d = (datum or {}).get(st["id"])   # van wanneer zijn de gewone prijzen?
        if d and d != today:
            index[-1]["d"] = d
    with open(os.path.join(folder, "index.json"), "w", encoding="utf-8") as fh:
        json.dump({"date": today, "stores": index, "codes": codes}, fh, ensure_ascii=False, separators=(",", ":"))
    return index


def discount(price, code):
    """Hoeveel korting een actiecode geeft (0..1), om de beste deals te vinden."""
    try:
        if not code or not price:
            return 0.0
        m = re.match(r"^(\d+)\+(\d+)$", code)
        if m:
            a, g = int(m.group(1)), int(m.group(2))
            return g / (a + g)
        if code == "2e":
            return 0.25
        if code[0] == "p":
            return int(code[1:]) / 100
        if code[0] == "f":
            return max(0.0, 1 - float(code[1:]) / price)
        if code[0] == "n":
            k, tot = code[1:].split(":")
            return max(0.0, 1 - float(tot) / (int(k) * price))
    except (ValueError, ZeroDivisionError):
        pass
    return 0.0


def best_deals(stores, rows, per_store=15):
    out = {}
    for si, st in enumerate(stores):
        cand = []
        for r in rows:
            if r[0] != si or not r[8]:
                continue
            d = discount(r[2], r[8])
            if 0.2 <= d < 0.95:
                cand.append({"n": r[1], "z": r[3], "prijs": r[2], "actie": r[9] or r[8], "tm": r[10], "korting": round(d * 100)})
        cand.sort(key=lambda x: -x["korting"])
        seen, top = set(), []
        for c in cand:
            if c["n"].lower() in seen:
                continue
            seen.add(c["n"].lower())
            top.append(c)
            if len(top) >= per_store:
                break
        if top:
            out[st["n"]] = top
    return out


def aldi_erbij(stores, rows, afd):
    """Het assortiment en de folder van Aldi. Geeft de statusregel."""
    items, note = aldi_catalog()
    if items:
        stores.append({"id": "aldi", "n": NAMES["aldi"], "u": BASIS["aldi"]})
    for it in items:
        code, text = it.get("code") or "", it.get("text") or ""
        if not code and it["was"]:
            code = f"f{it['now']:.2f}"   # exacte actieprijs
            text = actie_tekst(code, it["promo"], it["price"])
        up, unit = unit_price(it["price"], it["size"])
        rows.append([len(stores) - 1, it["name"], it["price"], it["size"], it["url"], 0, up, unit, code, text, "", it["img"], ""])
        if it.get("afd"):
            afd[id(rows[-1])] = it["afd"]
    return note


def drogist_erbij(stores, rows, shop):
    items, note = kruidvat(OUT, shop)
    if items:
        stores.append({"id": shop, "n": NAMES[shop], "u": ""})
    for it in items or []:
        up, unit = unit_price(it["price"], it["size"])
        rows.append([len(stores) - 1, it["name"], it["price"], it["size"], it["url"], 0, up, unit, it["code"], it["text"], "", it["img"], it["ean"]])
    return note


def main(argv):
    selected = set(argv) if argv else {"jumbo", "ah", "dirk", "aldi", "kruidvat", "trekpleister", *S.CARD_STORES}
    os.makedirs(OUT, exist_ok=True)
    today = date.today().isoformat()
    net = set()
    if "action" in selected:   # Action is klein en heeft geen eigen nachttaak: die lezen we hier, één keer per dag
        try:
            net = {"action"} if run_store("action", 30, om_de=14) else net
        except Exception as e:
            log(f"action: {type(e).__name__}: {e}")
    cat = laad_catalogi(net)   # ons eigen assortiment van vannacht
    stores, rows = base_rows()
    n_open = len(stores)
    status_cat, afd, stale, twijfel, oud = {}, {}, [], [], []   # afd: afdeling van de winkel per product
    stand = kwaliteit.bron_stand(stores, rows, bewaard("bron.json") or {})
    bewaar("bron.json", stand)
    ongeveer = []
    try:
        sinds, ongeveer = kwaliteit.lidl_sinds(stores, rows, bewaard("lidl_sinds.json"))
        bewaar("lidl_sinds.json", sinds)
    except (OSError, ValueError, KeyError, TypeError) as e:   # dan gelden alle prijzen van Lidl als mogelijk oud
        log(f"lidl_sinds: {type(e).__name__}: {e}")
    if "aldi" in selected and not any(s["id"] == "aldi" for s in stores):
        try:
            status_cat["aldi"] = aldi_erbij(stores, rows, afd)
        except Exception as e:
            status_cat["aldi"] = f"assortiment: fout {type(e).__name__}: {e}"
        log(f"aldi assortiment: {status_cat.get('aldi')}")
    found, status = scrape(selected, cat)
    try:
        stale = add_catalogus(stores, rows, status, afd, cat, twijfel)
    except Exception as e:
        status["assortiment"] = f"fout: {type(e).__name__}: {e}"
    open_data = {s["id"] for s in stores[:n_open]} - set(cat) - {"ah"}   # winkels waar we nu alleen de open data van hebben
    twijfel += [r for r in rows if stores[r[0]]["id"] in open_data]
    ah_datum = stand.get("ah", {}).get("d", today)
    try:
        oud = ah_prijzen(stores, rows, afd, status, ah_datum)
    except (OSError, ValueError, KeyError, TypeError) as e:
        status["prijzen ah"] = f"fout: {type(e).__name__}: {e}"
    for s, note in status_cat.items():
        status[s] = f"{status.get(s, '')} · {note}".strip(" ·")
    merge(stores, rows, found, afd)
    for shop in ("kruidvat", "trekpleister"):
        if shop not in selected:
            continue
        try:
            status[shop] = drogist_erbij(stores, rows, shop)
        except Exception as e:
            status[shop] = f"fout: {type(e).__name__}: {e}"
        log(f"{shop}: {status[shop]}")
    try:
        van_eerder = vasthouden(stores, rows, afd, status)
    except (ValueError, KeyError, TypeError, IndexError) as e:
        van_eerder, status["vasthouden"] = {}, f"fout: {type(e).__name__}: {e}"
    laatste_controle(stores, rows, stale, afd, status, twijfel, oud, ongeveer)
    vlag = [r[13] for r in rows if len(r) > 13 and r[13]]
    status["mogelijk oude prijzen"] = f"{sum(1 for v in vlag if v != 3)} producten; {vlag.count(3)} van Lidl zijn ongeveer goed"
    eigen = {s for s, c in cat.items() if time.time() - c["laatst"] < 40 * 3600} | ({"aldi"} if any(s["id"] == "aldi" for s in stores) else set())
    try:
        n, anders, gezakt, acties = historie.bijwerken(stores, rows, lambda s, r: kwaliteit.sleutel(key_of, s, r), lambda f: slot.los(bewaard(f)),
                                                         lambda f, d: bewaar(f, slot.dicht(d) if f.startswith("historie/") else d), eigen)
        status["prijsgeschiedenis"] = f"{n} producten gevolgd, {anders} prijzen veranderd, {gezakt} de laatste twee weken gezakt, {acties} aanbiedingen onthouden" + (", op slot" if slot.wachtwoord() else ", wachtwoord te kort: niet op slot" if slot.te_kort() else "")
    except Onbereikbaar:   # liever stoppen dan de geschiedenis kwijtraken; de site houdt dan de vorige versie
        raise
    except Exception as e:
        status["prijsgeschiedenis"] = f"fout: {type(e).__name__}: {e}"
    for s in set(CAT_STORES) | {"aldi"} | {x["id"] for x in stores}:   # ook winkels die vandaag niet gelezen zijn, houden hun geschiedenis
        if not os.path.exists(os.path.join(OUT, f"historie/{s}.json")):
            bewaard(f"historie/{s}.json")
    if not os.path.exists(os.path.join(OUT, "laag.json")):
        bewaard("laag.json")
    try:
        status["barcodes"] = barcodes_erbij(rows)
    except Exception as e:
        status["barcodes"] = f"fout: {type(e).__name__}: {e}"
    try:
        status["zelfde product"] = zelfde.zet(stores, rows)
        weg = zelfde.oude_acties(rows)
        ids = {id(r) for r in weg}
        rows[:] = [r for r in rows if id(r) not in ids]
        status["oude actieprijzen"] = f"{len(weg)} weggehaald" + (": " + "; ".join(f"{stores[r[0]]['id']} {r[1]} {r[2]:.2f}" for r in weg[:12]) if weg else "")
    except Exception as e:   # dan zoekt de app op woorden, zoals vroeger
        status["zelfde product"] = f"fout: {type(e).__name__}: {e}"
    log(f"zelfde product: {status['zelfde product']}")
    try:
        n, h = kwaliteit.ah_schatten(stores, rows), huismerk.ah_huismerk(stores, rows)
        status["prijzen ah geschat"] = f"{n} merkproducten en {h} huismerkproducten hebben nu de prijs van hetzelfde product bij Jumbo of Plus (ongeveer)"
    except (ValueError, KeyError, TypeError, IndexError, ZeroDivisionError) as e:
        status["prijzen ah geschat"] = f"fout: {type(e).__name__}: {e}"
    try:
        status["winkels"] = locations.update(OUT)
    except Exception as e:
        status["winkels"] = f"fout: {e}"
    datum = {s: time.strftime("%Y-%m-%d", time.localtime(c["laatst"])) for s, c in cat.items() if c["laatst"]}
    datum.update(van_eerder)
    datum["ah"] = ah_datum
    index = write_split(stores, rows, today, datum=datum, lees=previous)
    status["basisbestanden"] = "wijzigingen sinds de basis: " + ", ".join(f"{x['id']} {x['vb'] // 1024} kB" if x.get("v") else f"{x['id']} geen" for x in index)
    # Het oude, grote bestand blijft als reserve, zolang het onder de grens van Cloudflare past.
    big = os.path.join(OUT, "prices.json")
    with open(big, "w", encoding="utf-8") as f:
        json.dump({"date": today, "stores": stores, "rows": compact(stores, rows)}, f, ensure_ascii=False, separators=(",", ":"))
    if os.path.getsize(big) > 24 * 1048576:
        os.remove(big)
        log("prices.json is te groot voor Cloudflare en wordt niet meer gemaakt; de app gebruikt de bestanden per winkel.")
    top = max(index, key=lambda x: x["b"])
    status["bestanden per winkel"] = f"{sum(len(x['f']) for x in index)} bestanden, grootste winkel {top['n']} ({top['b'] / 1048576:.1f} MiB)"
    counts = {}
    for r in rows:
        k = stores[r[0]]["id"]
        counts[k] = counts.get(k, 0) + 1
    deals = {}
    for r in rows:
        if r[8] or r[9]:
            k = stores[r[0]]["id"]
            deals[k] = deals.get(k, 0) + 1
    with open(os.path.join(OUT, "status.json"), "w", encoding="utf-8") as f:
        json.dump({"date": today, "stores": status, "producten": counts, "aanbiedingen": deals}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "deals.json"), "w", encoding="utf-8") as f:   # voor de wekelijkse marketing
        json.dump({"date": today, "winkels": best_deals(stores, rows)}, f, ensure_ascii=False, indent=1)
    log(f"Klaar: {len(rows)} producten, {sum(1 for r in rows if r[8] or r[9])} met aanbieding.")


if __name__ == "__main__":
    main(sys.argv[1:])
