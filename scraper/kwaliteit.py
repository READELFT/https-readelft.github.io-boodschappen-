"""Laatste controle voordat de prijzen online gaan.

0. acties      : elke aanbieding wordt nagerekend. Is hij duurder dan gewoon of belachelijk goedkoop, dan tellen we hem niet mee.

1. prijswacht  : springt een prijs ineens naar meer dan 3x zo hoog of laag, dan houden we de oude prijs nog een dag vast.
                 Staat dezelfde nieuwe prijs er de volgende dag nog, dan klopt hij en gaat hij alsnog online.
2. opruimen    : producten die een winkel al twee weken niet meer laat zien, gaan eruit.
3. dubbel      : exact hetzelfde product twee keer in dezelfde winkel wordt er één.
4. afdelingen  : elk product krijgt de afdeling van de winkel; waar die ontbreekt een schatting (als hoofdletter).

De tussenstand staat in prijswacht.json en oud.json op de site, zodat de volgende ronde ermee verder kan.
"""
import json
import os
import re
import zlib
from datetime import date

from .afdeling import Rader
from .common import log, previous, stukprijs, unit_price

SPRONG = 3.0         # zoveel keer duurder of goedkoper vinden we vreemd
OUD_DAGEN = 14       # zo lang mag een product verdwenen zijn voordat het eruit gaat


def acties(stores, rows):
    """Rekent alle aanbiedingen na. Geeft de aanbiedingen die niet konden kloppen."""
    weg = []
    for r in rows:
        if not r[8]:
            continue
        try:
            korting = 1 - stukprijs(r[2], r[8]) / r[2]
        except (ValueError, ZeroDivisionError, IndexError):
            korting = 1
        if korting > 0.8:
            weg.append(f"{stores[r[0]]['n']}: {r[1]} ({r[2]:.2f}, {r[9] or r[8]})")
            r[8] = r[9] = r[10] = ""
        elif korting <= 0.002:   # geen voordeel: het is wel de prijs van deze week
            r[8] = ""
            if str(r[9]).startswith("Nu "):
                r[9] = "Aanbieding"
    return weg


# Sinds deze dag verandert de open data van Checkjebon de prijzen van deze winkel niet meer (nagekeken op 23 december 2026)
STIL = {"ah": "2025-11-13"}


def bron_stand(stores, rows, stand, vandaag=None):
    """Houdt bij wanneer de open data voor het laatst prijzen veranderde: {winkel: {d: datum, v: {link: prijs}}}.
    Gaat een winkel daar weer lopen, dan merken we dat vanzelf."""
    vandaag, nieuw = vandaag or date.today().isoformat(), {}
    for si, st in enumerate(stores):
        s = st["id"]
        if s not in STIL:   # de andere winkels lezen we zelf
            continue
        proef = {r[4]: r[2] for r in rows if r[0] == si and r[4] and zlib.crc32(r[4].encode()) % 20 == 0}
        if not proef:
            continue
        oud = (stand or {}).get(s) or {}
        toen = oud.get("v") or {}
        anders = sum(1 for k, x in proef.items() if k in toen and abs(toen[k] - x) > 0.004)
        nieuw[s] = {"d": vandaag if anders >= 3 else oud.get("d") or STIL[s], "v": proef}
    return nieuw


LIDL_VERS = 200                     # zoveel dagen na de laatste verandering vertrouwen we een prijs uit de open data van Lidl
LIDL_BEGIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lidl_sinds.json")
DAG0 = date(2026, 1, 1)


def lidl_begin():
    """Wanneer de prijzen van Lidl voor het laatst veranderden, volgens de geschiedenis van de open data: {artikelnummer: dag}."""
    with open(LIDL_BEGIN, encoding="utf-8") as f:
        return {str(k): int(d) for d, nrs in json.load(f)["dagen"].items() for k in nrs}


def lidl_sinds(stores, rows, stand, vandaag=None, begin=None):
    """De open data van Lidl gooit nooit een product weg: tussen de prijzen van nu staan er ook van jaren geleden, en die zijn bijna altijd te laag.
    Daarom onthouden we per product wanneer de prijs voor het laatst veranderde: {artikelnummer: [prijs, dag]}.
    Geeft (nieuwe stand, de regels waarvan de prijs pas nog veranderd is). Die kloppen meestal, de rest niet."""
    si = next((i for i, s in enumerate(stores) if s["id"] == "lidl"), None)
    if si is None:
        return stand or {}, []
    t = ((vandaag or date.today()) - DAG0).days
    eerste = not stand
    begin = (lidl_begin() if begin is None else begin) if eerste else {}
    nieuw, vers = {}, []
    for r in rows:
        if r[0] != si or not str(r[4]).isdigit():
            continue
        k = str(r[4])
        oud = (stand or {}).get(k)
        dag = begin.get(k, -LIDL_VERS) if eerste else t if not oud or abs(oud[0] - r[2]) > 0.004 else oud[1]
        nieuw[k] = [r[2], dag]
        if t - dag <= LIDL_VERS:
            vers.append(r)
    return nieuw, vers


def vorige_prijzen(key_of):
    """Alle prijzen die nu online staan: {(winkel, sleutel): (prijs, verpakking)}."""
    out = {}
    idx = previous("prijzen/index.json")
    if idx:
        for s in idx.get("stores", []):
            for f in s.get("f", []):
                for r in previous(f) or []:
                    if s["id"] == "ah" and len(r) > 13 and r[13]:   # oud of geschat: daar hoeft de prijs van vandaag niet op te lijken
                        continue
                    out[(s["id"], sleutel(key_of, s["id"], r))] = (r[2], r[3] if len(r) > 3 else "")
        return out
    oud = previous("prices.json") or {}
    for r in oud.get("rows", []):
        s = oud["stores"][r[0]]["id"]
        out[(s, sleutel(key_of, s, r))] = (r[2], r[3] if len(r) > 3 else "")
    return out


def sleutel(key_of, store, r):
    link = r[4] if len(r) > 4 else ""
    return key_of(store, link) or link or f"{r[1]}|{r[3] if len(r) > 3 else ''}"


def prijswacht(stores, rows, vorige, stand, key_of, vandaag=None):
    """Past rows aan. Geeft (nieuwe stand, lijst met tegengehouden prijzen)."""
    vandaag = vandaag or date.today().isoformat()
    nieuw, vast = {}, []
    for r in rows:
        s = stores[r[0]]["id"]
        k = sleutel(key_of, s, r)
        o = vorige.get((s, k))
        if not o or not o[0] or not r[2]:
            continue
        oud, maat = o
        if 1 / SPRONG <= r[2] / oud <= SPRONG or abs(r[2] - oud) < 0.75:
            continue
        if (maat or "").lower() != (r[3] or "").lower():   # andere verpakking: dan hoort er een andere prijs bij
            continue
        id_ = f"{s}|{k}"
        w = stand.get(id_)
        zelfde = w and abs(w[0] - r[2]) <= 0.15 * r[2]
        if zelfde and w[1] < vandaag:   # gisteren ook al gezien: het klopt echt
            continue
        nieuw[id_] = [r[2], w[1] if zelfde else vandaag]
        vast.append(f"{stores[r[0]]['n']}: {r[1]} ({oud:.2f} -> {r[2]:.2f})")
        r[2] = oud
        r[6], r[7] = unit_price(oud, r[3])
        if str(r[8]).startswith(("f", "n")):   # de actieprijs hoort bij de vreemde prijs
            r[8] = r[9] = r[10] = ""
    return nieuw, vast


def opruimen(stores, rows, stale, stand, key_of, naam, maat, vandaag=None):
    """Haalt verdwenen producten weg. stale = rijen die we niet meer op de site van de winkel zien.
    Geeft (rijen die blijven, nieuwe stand {winkel: {datum: [sleutels]}}, aantal weg)."""
    vandaag = vandaag or date.today().isoformat()
    t0 = date.fromisoformat(vandaag)
    sinds = {(w, k): d for w, per in (stand or {}).items() for d, ks in per.items() for k in ks}
    oud = {id(r) for r in stale if not r[8] and not r[9]}   # staat hij in de aanbiedingen, dan bestaat hij nog
    vers = {(r[0], naam(r[1]), maat(r[3] or r[1])) for r in rows if id(r) not in oud}
    blijft, nieuw, weg = [], {}, 0
    for r in rows:
        if id(r) not in oud:
            blijft.append(r)
            continue
        w = stores[r[0]]["id"]
        k = sleutel(key_of, w, r)
        d = sinds.get((w, k), vandaag)
        m = maat(r[3] or r[1])
        if (m and (r[0], naam(r[1]), m) in vers) or (t0 - date.fromisoformat(d)).days >= OUD_DAGEN:
            weg += 1
            nieuw.setdefault(w, {}).setdefault(d, []).append(k)   # onthouden: de open data blijft hem nog wel noemen
            continue
        nieuw.setdefault(w, {}).setdefault(d, []).append(k)
        blijft.append(r)
    return blijft, nieuw, weg


def dubbel(rows):
    """Zelfde winkel, naam, verpakking en prijs: één keer is genoeg. De regel met een actie of foto blijft."""
    beste, volg = {}, []
    for r in rows:
        k = (r[0], r[1].lower().strip(), (r[3] or "").lower(), r[2])
        if k not in beste:
            beste[k] = r
            volg.append(k)
        elif (bool(r[8]), bool(r[11])) > (bool(beste[k][8]), bool(beste[k][11])):
            beste[k] = r
    return [beste[k] for k in volg], len(rows) - len(volg)


def afdelingen(rows, code):
    """code = {id(rij): afdeling}. Zet de afdeling in het 15e veld. Een schatting krijgt een hoofdletter."""
    rader = Rader((r[1], code.get(id(r), "")) for r in rows)
    zeker = geschat = 0
    weet = {}
    for r in rows:
        c = code.get(id(r), "")
        if c:
            zeker += 1
        else:
            if r[1] not in weet:
                weet[r[1]] = rader.raad(r[1], 3.0).upper()
            c = weet[r[1]]
            geschat += bool(c)
        while len(r) < 14:
            r.append("")
        r.append("e" if c == "E" and code.get(id(r)) else c)   # kleine e = eten, soort onbekend
    log(f"afdelingen: {zeker} van de winkel, {geschat} geschat, {len(rows) - zeker - geschat} onbekend")
    return zeker, geschat


AH_EIGEN = re.compile(r"^(?:ah|albert heijn|de zaanse hoeve|perla|streeckgenoten|care|etos|brouwers|delicata)\b", re.I)


def ah_schatten(stores, rows):
    """Van de meeste producten van Albert Heijn kennen we alleen een oude prijs: de winkel weert automatische bezoekers en de open
    data staat stil. Verkopen Jumbo of Plus precies hetzelfde merkproduct (zelfde groep), dan is hun gewone prijs van vandaag een veel
    betere schatting. Zo'n prijs krijgt het merkje 3: ongeveer.

    Nagemeten op 24 december 2026 met 149 producten waarvan we de echte schapprijs van Albert Heijn kennen: de laagste van Jumbo en Plus
    was bij 90% precies goed en zat bij 96% minder dan 5% ernaast. Van de oude prijzen klopte nog maar 20%."""
    nr = {s["id"]: i for i, s in enumerate(stores)}
    bron, ah, n = {nr.get("jumbo"), nr.get("plus")} - {None}, nr.get("ah"), 0
    if ah is None or not bron:
        return 0
    prijs = {}
    for r in rows:
        if r[0] in bron and len(r) > 15 and r[15] and not r[13]:
            prijs[r[15]] = min(r[2], prijs.get(r[15], r[2]))
    for r in rows:
        if r[0] != ah or len(r) < 16 or r[13] != 2 or r[15] not in prijs or AH_EIGEN.match(r[1]):
            continue
        nieuw = prijs[r[15]]
        if not 0.6 <= nieuw / r[2] <= 1.7:   # dan is het waarschijnlijk een ander pak (boter en suiker zijn in 2026 echt een derde goedkoper geworden)
            continue
        if r[6]:
            r[6] = round(r[6] * nieuw / r[2], 2)
        r[2], r[13] = nieuw, 3
        n += 1
    return n
