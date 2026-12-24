"""Wat kost het huismerk van Albert Heijn vandaag?

Albert Heijn weert automatische bezoekers. Dat omzeilen we niet, dus van de meeste producten van het eigen merk hebben we alleen een oude prijs
uit de open data. Maar Albert Heijn, Jumbo en Plus houden elkaar bij het huismerk scherp in de gaten: hetzelfde pak melk of dezelfde komkommer kost er
bijna altijd evenveel. En de prijzen van Jumbo en Plus lezen we elke dag zelf.

    AH      "AH Broccoli"        500 g   1,05  (november 2025)
    Jumbo   "Jumbo Broccoli"     500 g   1,29  \\  vandaag; de hoogste van de twee is
    Plus    "PLUS Broccoli"      500 g   1,35  /   bijna altijd de prijs van Albert Heijn

Zo'n prijs krijgt het merkje 3: ongeveer. Bij twijfel doen we niets; dan blijft de oude prijs staan en telt die niet mee.

Nagemeten op 24 december 2026 met huismerkproducten waarvan we de echte schapprijs van Albert Heijn kennen (uit de bonusfolder): zie toets() en
tests/test_huismerk.py. Van de oude prijzen klopte nog maar 4 op de 10.
"""
import collections
import math
import re

from . import zelfde as Z

# 1 = het gewone huismerk, 2 = de goedkope lijn. Groep 1 is een woord dat bij de naam hoort ('Biologisch'), groep 2 de naam zelf.
KOP = {
    "ah": [(1, re.compile(r"^()(?:AH|Albert Heijn)\s+(.+)", re.S)), (2, re.compile(r"^()De Zaanse Hoeve\s+(.+)", re.S))],
    "jumbo": [(1, re.compile(r"^()(?:Jumbo(?:'s)?(?:\s+-)?|-)\s+(.+)", re.S))],
    "plus": [(1, re.compile(r"^(?:(Biologisch)|Feestelijk)?\s*PLUS\s+(.+)", re.S)), (2, re.compile(r"^()(?:Zuivelmeester|Neutraal|Melkan)\s+(.+)", re.S))],
}
# Hetzelfde, anders geschreven. Eerst het brood: het goedkoopste hele brood heet overal anders.
GELIJK = [(re.compile(a, re.I), b) for a, b in [
    (r"^extra lang lekker (wit|bruin|volkoren) heel$|^rond (wit|bruin|volkoren) basis heel$|^(wit|bruin)brood$|^fijn (volkoren)brood$", lambda m: f"basisbrood {next(x for x in m.groups() if x)} heel"),
    (r"\bextra lang lekker\b", ""), (r"^(?:boeren )?tijger ?brood (wit|bruin|volkoren)$", r"tijger \1 heel"), (r"\btijgerbrood\b", "tijger"),
    (r"\bgeel\b", "gele"), (r"\bchampignons? schijfjes\b", "gesneden champignons"), (r"\bmini (?=(?:kastanje ?)?champignons?\b)", "kleine "), (r"\bvan goede aarde\b", ""),
    (r"\b(?:gesnipperde uien|uiensnippers|uien snippers)\b", "uien snippers"), (r"\b(?:patat ?frites|patat|friet)\b", "frites"), (r"\bspeciaal voor\b", ""), (r"\bhalf volkoren\b", "halfvolkoren"),
    (r"\b(?:regular|classico|classic|original)\b", ""), (r"\bkeukenzout\b", "zout"), (r"\b(?:1 )?kops? ?soep\b", "kopsoep"), (r"\bgrove vlokken\b", "grof"), (r"\bfijne vlokken\b", "fijn"),
    (r"\b(?:2x )?geconcentreerd\b", ""), (r"\bin azijn\b", ""), (r"\bchocolade ?hagel(?:slag)?\b", "hagelslag"), (r"\bgerookte? (?=ontbijtspek)", ""), (r"\btomaten ketchup\b", "tomatenketchup"),
    (r"\bfris en knapperig\b|\bkorrels zoet\b", "korrels")]]
# Staat het ene woord erbij, dan zegt het andere niets meer: een wrap is een tortilla, en bij een ras hoeft niet te staan dat het een appel is.
WEG_BIJ = [(re.compile(a, re.I), re.compile(b, re.I)) for a, b in [
    (r"\btijger\b", r"\bboeren\b"), (r"\bcasino wit\b", r"\bbrood\b"), (r"\btortilla\b(?!.*\bchips)", r"\bwraps?\b"), (r"\bwasmiddel\b", r"\bvloeiba(?:ar|re)\b"),
    (r"\b(?:kwark|yoghurt|melk|vla)\b", r"\b0 ?%(?: vet)?(?= |$)"),
    (r"\b(?:conference|jonagold|elstar|gala|fuji|braeburn|granny smith|goudreinet\w*|gieser wildeman|doyenne\w*)\b", r"\b(?:(?:stoof|hand)?peren|(?:hand)?appels?|zak|bak|schaal|los)\b")]]


def gelijk(naam):
    naam = naam.replace(" - ", " ")
    for r, door in GELIJK:
        naam = " ".join(r.sub(door, naam).split())
    for r, weg in WEG_BIJ:
        if r.search(naam):
            naam = " ".join(weg.sub(" ", naam).split())
    return naam


PER_STUK = re.compile(r"(?:per stuk|per 1 st(?:uk)?|1 st(?:uk)?|stuk|)")
# Deze woorden zeggen bij een huismerk niets: de ene winkel zet ze erbij en de andere niet.
ZWAK = Z.NEUTRAAL_S | {Z.woord(x) for x in """terra hollandse nederlandse goudse kaas zacht zachte romig romige eetrijp los tros krop net bak zak gewassen heerlijke smeuige krokant krokante traditioneel sterk houdbaarheid
vers verse vlugkokend vlugkokende snelkokend rijkgevuld rijkgevulde kvp gvp vdv grootverpakking kleinverpakking kleintje fairtrade scharrel""".split()}
# 'Volkoren' maakt bij brood en pasta wel verschil, maar hier niet: dat is altijd volkoren.
ALTIJD_VOLKOREN = {Z.woord(x) for x in "muesli havermout digestive havervlokken".split()}
# Deze maken altijd verschil, ook al staan ze maar bij één van de twee.
ANDERS = Z.MAAKT_UIT_S - {Z.woord("mix"), Z.woord("vers")} | {Z.woord(x) for x in """biologisch vegan vegetarisch plantaardig glutenvrij lactosevrij excellent greenfields streeckgenoten liefde passie culi volkoren gerookt gekruid gebakken
gegrild gekookt gevuld gemarineerd halal gepeld gebroken gesneden fijngesneden geschrapt schijfjes roosjes partjes reepjes snippers puree salade soep saus sap drank sportdrank energydrank vitamin siroop pudding ijs taart brood bol bollen chips
koek met zonder half halve heel rauwkost snack gratin burger schnitzel gehakt worst spies wrap pizza maaltijd pakket shot smoothie haver soja eiwit""".split()}
Rij = collections.namedtuple("Rij", "rij lijn soort kind totaal eenheid")


def _tellen(rows):
    voor, elders = collections.Counter(), collections.Counter()
    for r in rows:
        t = Z.kaal(r[1]).split()
        if t:
            voor[t[0]] += 1
            elders.update(set(t[1:]))
    return voor, elders


def eigen(winkel, naam, merken=(), voor=None, elders=None):
    """-> (lijn, naam zonder het huismerk) of None als het van een ander merk is."""
    for lijn, r in KOP[winkel]:
        m = r.match(naam)
        if m:
            return lijn, f"{m[1]} {m[2]}" if m[1] else m[2]
    if winkel == "jumbo" and voor:   # Jumbo zet bij de goedkope lijn vaak geen naam: 'Halfvolle Melk 1 L'
        t = Z.kaal(naam).split()
        if t and t[0] not in merken and t[0] not in Z.DUBBEL and elders[t[0]] >= 3 and elders[t[0]] >= .5 * voor[t[0]]:
            return 2, naam
    return None


def lezen(stores, rows):
    """{winkel: [Rij]} met alles wat van het eigen merk is."""
    merken = Z.merkenlijst([(r[0], Z.kaal(r[1])) for r in rows])
    voor, elders = _tellen(rows)
    uit = collections.defaultdict(list)
    for r in rows:
        w = stores[r[0]]["id"]
        if w not in KOP or not r[2]:
            continue
        e = eigen(w, r[1], merken, voor, elders)
        if not e:
            continue
        naam, maat = gelijk(e[1]), r[3] or ""
        if Z.inhoud(naam, maat) is None:
            if not PER_STUK.fullmatch(maat.strip().lower()):
                continue
            maat = "1 stuks"
        gehad = set()
        for z in (maat, *(m[0] for m in Z.STUKS.finditer(Z.kaal(naam))), *(m[0] for m in Z.MAAT.finditer(Z.kaal(naam)))):   # 'Thee 20 Stuks' en 40 g; 'Ketchup 500ML' en 540 g
            o = Z.ontleed(w, "eigenmerk " + naam, z, {"eigenmerk"})
            if o and o[1].woorden and o[2][:2] not in gehad:
                gehad.add(o[2][:2])
                uit[w].append(Rij(r, e[0], o[1], *o[2][:3]))
    return uit


def verschil(a, b):
    """Hoeveel woorden kunnen we niet verklaren? 0 = hetzelfde product, 1 = bijna zeker, None = iets anders."""
    if a.verpakking and b.verpakking and a.verpakking != b.verpakking and "blik" in (a.verpakking, b.verpakking):
        return None
    if a.proc != b.proc and Z._proc_anders(a.proc, b.proc):
        return None
    x, y = sorted((a.aantal, b.aantal))
    if x != y and Z.ONBEKEND not in (x, y) and not (x == Z.MEER and y > 1):
        return None
    sa, sb = ({Z.SOORT_S[t] for t in s.woorden if t in Z.SOORT_S} for s in (a, b))
    if sa and sb and not sa & sb or any(g & a.woorden and g & b.woorden and not g & a.woorden & b.woorden for g in Z.TEGEN_S):
        return None
    over = Z._over(a.woorden, b.woorden, frozenset()) | Z._over(b.woorden, a.woorden, frozenset())
    if a.woorden & b.woorden & ALTIJD_VOLKOREN:
        over.discard(Z.woord("volkoren"))
    if over & ANDERS - ZWAK or len(over & ANDERS) > 1:
        return None
    hard = over - ZWAK
    if not a.woorden & b.woorden and hard:
        return None
    return 0 if not over else .1 * len(over) if not hard else 1 if len(hard) == 1 else None


def kandidaten(a, lijst, oud):
    """De producten van de andere winkel die op a lijken, de beste eerst: [(strafpunten, verschil in woorden, rij)].
    Precies dezelfde woorden tellen het zwaarst, dan het gewone of goedkope huismerk, dan pas de prijs."""
    uit = []
    for b in lijst:
        if b.kind != a.kind or abs(b.totaal - a.totaal) > (0 if a.kind == "st" else (.025 if a.eenheid == b.eenheid else .12) * a.totaal):   # 500 ml ketchup weegt 560 gram
            continue
        d = verschil(a.soort, b.soort)
        v = b.rij[2] / oud
        if d is None or a.lijn != b.lijn and (v > 1.02 if a.lijn == 2 else not .85 <= v <= 1.25):   # het gewone huismerk is meestal een ander product dan de goedkope lijn
            continue
        uit.append(((.35 + d if d else 0) + .25 * (a.lijn != b.lijn) + .5 * abs(math.log(v)), d, b.rij))
    return sorted(uit, key=lambda x: x[0])[:8]


def schatten(oud, een, twee):
    """oud = de oude prijs, een en twee = wat Jumbo en Plus er nu voor vragen, als (verschil in woorden, prijs) of None.
    Geeft de prijs van nu, of None als we het niet goed genoeg weten."""
    b = [x for x in (een, twee) if x]
    if len(b) == 2:
        laag, hoog = sorted(x[1] for x in b)
        grens, van, tot = (1.3, .33, 2.2) if max(x[0] for x in b) < 1 else (1.01, .5, 1.6) if min(x[0] for x in b) < 1 and hoog - laag < .02 else (1.08, .75, 1.35)
        if hoog / laag <= max(grens, 1 + .015 / laag):   # ze zijn het eens: hoe zekerder dat het hetzelfde product is, hoe meer de prijs veranderd mag zijn
            return hoog if van <= hoog / oud <= tot else None
        b = [x for x in b if .8 <= x[1] / oud <= 1.3]    # anders de prijs die bij de oude past
        if len(b) != 1:
            return None
    if not b or b[0][0] >= 1:
        return None
    v = b[0][1] / oud
    if 1 <= v <= 1.25:
        return b[0][1]
    return oud if .89 <= v < 1 else None   # iets goedkoper bij één winkel: dan klopte de oude prijs meestal nog


def zoeker(stores, rows):
    """-> functie(Rij van AH, oude prijs) die (prijs van Jumbo, prijs van Plus) geeft"""
    per = lezen(stores, rows)
    emmers = {w: collections.defaultdict(list) for w in ("jumbo", "plus")}
    for w, e in emmers.items():
        for x in per[w]:
            if x.rij[13] in (1, 2):
                continue
            for t in x.soort.woorden:
                e[(x.kind, t[:4])].append(x)

    vorm = collections.defaultdict(list)   # dezelfde rij met een andere inhoud: '15 stuks' en '450 gram'
    for w in emmers:
        for x in per[w]:
            vorm[id(x.rij)].append(x)

    def bij(a, w, oud):
        return kandidaten(a, {id(x): x for t in a.soort.woorden for x in emmers[w].get((a.kind, t[:4]), [])}.values(), oud)

    def anders(a, van, w, oud):
        """Jumbo schrijft '15 stuks, 450 g', Albert Heijn alleen '450 g' en Plus alleen '15 stuks'."""
        return next((k for x in van if x[1] < 1 for y in vorm[id(x[2])] if y.kind != a.kind and (k := bij(y._replace(soort=a.soort, lijn=a.lijn), w, oud))), [])

    def zoek(a, oud):
        j, p = bij(a, "jumbo", oud), bij(a, "plus", oud)
        if j and p or not j and not p:
            pass
        elif j:
            p = anders(a, j, "plus", oud)
        else:
            j = anders(a, p, "jumbo", oud)
        if j and p:   # het paar dat het beste past: dezelfde prijs bij Jumbo en Plus zegt veel
            return min(((x, y) for x in j for y in p), key=lambda k: k[0][0] + k[1][0] + abs(math.log(k[0][2][2] / k[1][2][2])))
        return j[0] if j else None, p[0] if p else None
    return per["ah"], zoek


def _ronde(lijst, zoek, oud, mag):
    """-> {id(rij): (rij, oude prijs, schatting, Jumbo, Plus)}. Lijken twee producten van Albert Heijn op hetzelfde product van een ander
    ('tijger wit half' van 0,69 en van 1,09), dan krijgt alleen het product met de best passende prijs een schatting."""
    uit, van = {}, collections.defaultdict(list)
    for a in lijst:
        r = a.rij
        o = oud(r) if mag(r) else None
        if not o or id(r) in uit and uit[id(r)][2]:
            continue
        j, p = zoek(a, o)
        if j or p:
            uit[id(r)] = (r, o, schatten(o, j and (j[1], j[2][2]), p and (p[1], p[2][2])), j, p)
    for x in uit.values():
        for y in x[3:]:
            if x[2] and y:
                van[id(y[2])].append(x)
    for l in van.values():
        if len(l) > 1:
            beste = min(l, key=lambda x: (max(y[1] for y in x[3:] if y) >= 1, abs(math.log(x[2] / x[1]))))
            for x in l:
                if x is not beste and abs(x[1] / beste[1] - 1) > .02:
                    uit[id(x[0])] = x[:2] + (None,) + x[3:]
    return uit


def ah_huismerk(stores, rows):
    """Zet bij het huismerk van Albert Heijn de prijs van nu, waar we die goed kunnen schatten. Geeft het aantal."""
    lijst, zoek = zoeker(stores, rows)
    n = 0
    for r, oud, nu, *_ in _ronde(lijst, zoek, lambda r: r[2], lambda r: r[13] == 2).values():
        if nu:
            if r[6]:
                r[6] = round(r[6] * nu / oud, 2)
            r[2], r[13] = nu, 3
            n += 1
    return n


def toets(stores, rows, oud):
    """Hoe goed is de schatting? oud = {(naam, maat): oude prijs}. Voor producten met een verse prijs doen we alsof we die niet kennen.
    -> [(rij, oude prijs, schatting, Jumbo, Plus)]"""
    lijst, zoek = zoeker(stores, rows)
    return list(_ronde(lijst, zoek, lambda r: oud.get((r[1].strip().lower(), str(r[3]).strip().lower())), lambda r: r[13] not in (1, 2, 3)).values())
