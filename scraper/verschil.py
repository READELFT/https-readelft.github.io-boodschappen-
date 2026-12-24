"""Zorgt dat een telefoon niet elke dag alle prijzen opnieuw hoeft te downloaden.

Van de tienduizenden prijzen verandert er per dag maar een klein deel. Daarom staat elke winkel in twee bestanden:

    prijzen/basis/jumbo-3f2a9c1b.json    alle producten van een paar dagen geleden. Dit bestand verandert nooit meer, dus de telefoon bewaart het.
    prijzen/nieuw/jumbo-77b0d2e4.json    alleen wat er sindsdien anders is:
                                         {"b": naam van de basis, "d": datum, "w": [[nummer, rij]], "x": [nummers die weg zijn], "n": [nieuwe rijen]}

De nummers zijn de plek van de regel in het basisbestand. Wordt het verschil te groot, dan komt er een nieuw basisbestand.
De naam van de basis en de datum staan erbij: zo weet de app bij slecht bereik welke twee bestanden op de telefoon bij elkaar horen, en van wanneer ze zijn.
De adressen van de foto's horen bij het basisbestand (basis/jumbo-3f2a9c1b-f0.json enzovoort): in een rij staat alleen het nummer van de foto,
en bij een nieuwe foto het hele adres.

De gewone bestanden (prijzen/jumbo-1.json) blijven bestaan als reserve, en voor telefoons met een oudere versie van de app.
"""
import collections
import hashlib
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor

GRENS = .12          # is het verschil groter dan dit deel van de basis, dan maken we een nieuwe basis
FOTO_BAK = 512       # zoveel adressen van foto's per bestand


def _tekst(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def _schrijf(folder, naam, tekst):
    pad = os.path.join(folder, naam)
    os.makedirs(os.path.dirname(pad), exist_ok=True)
    data = tekst.encode("utf-8")
    with open(pad, "wb") as f:
        f.write(data)
    return len(data)


def _kort(r):
    r = list(r)
    while r and r[-1] == "":
        r.pop()
    return r


def _veld(r, i):
    return r[i] if len(r) > i else ""


def toepassen(basis, verschil):
    """Basis + verschil = de rijen van nu. Hetzelfde doet de app (rijenVan in index.html)."""
    uit = list(basis)
    for i, r in verschil["w"]:
        uit[i] = r
    weg = set(verschil["x"])
    return [r for i, r in enumerate(uit) if i not in weg] + list(verschil["n"])


def vergelijk(basis, fotos, rijen):
    """basis: rijen met het nummer van de foto, fotos: de adressen, rijen: de rijen van nu met het hele adres van de foto. -> verschil"""
    plek = collections.defaultdict(list)
    for i, r in enumerate(basis):
        plek[(_veld(r, 4), r[1], _veld(r, 3))].append(i)
    over, w, vrij = [], [], set(range(len(basis)))

    def leg(i, r):
        vrij.discard(i)
        oud, nu, nr = basis[i], _kort(r), _veld(basis[i], 11)
        if _veld(nu, 11) and isinstance(nr, int) and fotos[nr - 1] == nu[11]:
            nu[11] = nr
        if nu != oud:
            w.append([i, nu])

    for r in rijen:
        l = plek.get((_veld(r, 4), r[1], _veld(r, 3)))
        if l:
            leg(l.pop(0), r)
        else:
            over.append(r)
    # Zelfde product (zelfde link), maar met een andere naam of inhoud
    link = collections.defaultdict(list)
    for i in vrij:
        if _veld(basis[i], 4):
            link[basis[i][4]].append(i)
    n = []
    for r in over:
        l = link.get(_veld(r, 4), [])
        if len(l) == 1:
            leg(l.pop(), r)
        else:
            n.append(_kort(r))
    return {"w": sorted(w, key=lambda x: x[0]), "x": sorted(vrij), "n": n}


def _met_adres(rijen, fotos):
    return [r[:11] + [fotos[r[11] - 1]] + r[12:] if isinstance(_veld(r, 11), int) else r for r in map(_kort, rijen)]


def nieuwe_basis(rijen):
    """rijen met het hele adres van de foto -> (rijen met nummers, adressen)"""
    uit, fotos = [], []
    for r in rijen:
        r = _kort(r)
        if _veld(r, 11):
            fotos.append(r[11])
            r[11] = len(fotos)
        uit.append(r)
    return uit, fotos


def schrijf(folder, naam, rijen, vorige=None, datum=""):
    """Schrijft basis en verschil van één winkel. rijen: de rijen van nu met het hele adres van de foto.
    vorige = (naam van het basisbestand, rijen, adressen van de foto's) zoals het nu online staat, of None. datum = van welke dag de prijzen zijn.
    -> {"v": [basis, verschil], "vf": aantal fotobestanden, "vb": grootte van het verschil}"""
    rijen = [_kort(r) for r in rijen]
    basis = verschil = None
    if vorige:
        bestand, basis, fotos = vorige
        verschil = vergelijk(basis, fotos, rijen)
        if len(_tekst(verschil)) > GRENS * len(_tekst(basis)):
            basis = None
    if basis is None:
        basis, fotos = nieuwe_basis(rijen)
        verschil = {"w": [], "x": [], "n": []}
        hash_ = hashlib.sha1((_tekst(basis) + _tekst(fotos)).encode()).hexdigest()[:10]
        bestand = f"{naam}-{hash_}"
    # Nog een keer narekenen: komt er echt precies uit wat we erin stopten?
    klopt = collections.Counter(map(_tekst, _met_adres(toepassen(basis, verschil), fotos))) == collections.Counter(map(_tekst, rijen))
    if not klopt:
        raise ValueError(f"{naam}: basis en verschil samen zijn niet gelijk aan de prijzen van nu")
    _schrijf(folder, f"basis/{bestand}.json", "[" + ",\n".join(map(_tekst, basis)) + "]")
    for k in range(0, len(fotos), FOTO_BAK):
        deel = fotos[k:k + FOTO_BAK]
        begin = os.path.commonprefix(deel)
        _schrijf(folder, f"basis/{bestand}-f{k // FOTO_BAK}.json", _tekst([begin] + [x[len(begin):] for x in deel]))
    t = _tekst({"b": bestand, "d": datum, **verschil})
    nieuw = f"{naam}-{hashlib.sha1(t.encode()).hexdigest()[:10]}"
    groot = _schrijf(folder, f"nieuw/{nieuw}.json", t)
    return {"v": [f"prijzen/basis/{bestand}.json", f"prijzen/nieuw/{nieuw}.json"], "vf": -(-len(fotos) // FOTO_BAK), "vb": groot}


def vorige_basis(winkel, lees):
    """Het basisbestand dat nu online staat. winkel = de regel uit index.json, lees = functie(naam) die een bestand geeft (of None)."""
    v = (winkel or {}).get("v")
    if not v:
        return None
    rijen = lees(v[0])
    if not isinstance(rijen, list) or not rijen:
        return None
    fotos = []
    with ThreadPoolExecutor(8) as bak:   # een grote winkel heeft tientallen van deze kleine bestanden
        for d in bak.map(lees, [v[0].replace(".json", f"-f{k}.json") for k in range(winkel.get("vf", 0))]):
            if not d:
                return None
            fotos += [d[0] + x for x in d[1:]]
    hoogste = max((r[11] for r in rijen if isinstance(_veld(r, 11), int)), default=0)
    if hoogste > len(fotos):
        return None
    return re.sub(r"^prijzen/basis/|\.json$", "", v[0]), rijen, fotos
