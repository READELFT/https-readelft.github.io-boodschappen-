"""Prijsgeschiedenis: wat kostte een product eerder, en hoe vaak is het in de aanbieding?

Per winkel een klein bestand, historie/<winkel>.json. Een dag is het aantal dagen sinds 1 januari 2026 (356 = 23 december 2026).

    {"p": {"54869": [[356, 0.89], [371, 0.95]]},              de gewone prijs, alleen de dagen waarop hij veranderde
     "a": {"54869": [[360, 366, "1+1", 0.89]]}}               aanbiedingen: eerste dag, laatste dag, de aanbieding, en de gewone prijs (0 = weten we niet zeker)

Bij "p" tellen alleen prijzen mee die we zelf bij de winkel hebben gelezen, geen prijzen uit de open data.
Deze gegevens kan niemand later nog ophalen. Daarom gooien we niets weg en bewaart GitHub na elke run een kopie (zie prijzen.yml).

laag.json is een heel klein uittreksel voor de app:
    {"dirk": {"l": {"54869": 6},        nu de laagste prijs in 6 weken
              "v": {"54869": 0.65}}}    was vaker in de aanbieding, toen voor 0,65 per stuk
"""
import re
from datetime import date

START = date(2026, 1, 1)
GEZAKT = 14          # zoveel dagen laten we zien dat een prijs gezakt is
MAX = 1000           # zoveel veranderingen onthouden we per product
GAT = 4              # een aanbieding die even niet gelezen is, is nog dezelfde
VOLG = 14            # pas na zoveel dagen zeggen we iets over de laagste prijs
TERUG = 182          # zo ver kijken we terug


def per_stuk(p, code):
    """Wat betaal je per stuk als je de aanbieding helemaal gebruikt? Zelfde regels als cost() in de app."""
    c = str(code or "")
    m = re.match(r"^(\d+)\+(\d+)$", c)
    try:
        if m:
            return p * int(m[1]) / (int(m[1]) + int(m[2]))
        if c == "2e":
            return p * .75
        if c[:1] == "p":
            return p * (1 - float(c[1:]) / 100)
        if c[:1] == "f":
            f = float(c[1:])
            return min(p, f) if p else f
        if c[:1] == "v":
            return float(c[1:]) / 2
        if c[:1] == "n":
            n, prijs = c[1:].split(":")
            return float(prijs) / float(n)
    except (ValueError, ZeroDivisionError):
        pass
    return p


def _netjes(oud):
    """Lidl plakt achter elk adres een stuk dat steeds anders is: dan leek hetzelfde product elke dag nieuw. En twee keer dezelfde prijs achter elkaar is geen verandering."""
    uit = {}
    for k, x in oud.items():
        uit.setdefault(k.split("#")[0], []).extend(x)
    for k, x in uit.items():
        y = []
        for d, p in sorted(x, key=lambda z: z[0]):
            if y and y[-1][0] == d:
                y[-1][1] = p
            elif not y or abs(y[-1][1] - p) > 0.004:
                y.append([d, p])
        while len(y) > 1 and abs(y[-1][1] - y[-2][1]) <= 0.004:
            y.pop()
        uit[k] = y
    return uit


def _oordeel(x, a, prijs, code, t):
    """(weken, None): nu de laagste prijs in zoveel weken. (0, prijs): was vaker in de aanbieding, toen voor deze prijs per stuk. Anders None."""
    volgt = t - x[0][0]
    if volgt < VOLG:
        return None
    nu, van = per_stuk(prijs, code), max(x[0][0], t - TERUG)
    gewoon = [p for i, (d, p) in enumerate(x) if (x[i + 1][0] if i + 1 < len(x) else t + 1) > van]
    eerder = [per_stuk(z[3], z[2]) for z in a if z[1] >= van and z[1] < t and (z[3] or z[2][:1] in "fvn")]
    alles = gewoon + eerder
    if nu <= min(alles) + 0.004 and max(alles) - nu >= max(0.05, 0.05 * max(alles)):
        return (t - van) // 7, None
    if not code and len(eerder) >= 2 and min(eerder) <= 0.9 * nu:
        return 0, round(sorted(eerder)[len(eerder) // 2], 2)
    return None


def bijwerken(stores, rows, sleutel, lees, schrijf, winkels, vandaag=None):
    """Werkt de bestanden bij en zet in het 6e veld (was) de oude prijs van producten die pas goedkoper zijn geworden.
    winkels: daarvan hebben we de gewone prijzen net zelf gelezen. Aanbiedingen onthouden we van elke winkel.
    Geeft (aantal producten, aantal veranderd, aantal gezakt, aantal aanbiedingen)."""
    t = ((vandaag or date.today()) - START).days
    n = anders = gezakt = acties = 0
    per = {}
    for r in rows:
        per.setdefault(r[0], []).append(r)
    laag = {}
    for si, st in enumerate(stores):
        oud = lees(f"historie/{st['id']}.json") or {}
        h, a = _netjes(oud.get("p") or {}), oud.get("a") or {}
        gehad, uit = set(), {"l": {}, "v": {}}
        for r in per.get(si, []):
            k = sleutel(st["id"], r).split("#")[0]
            if not r[2] or k in gehad:   # hetzelfde product staat er soms twee keer in
                continue
            gehad.add(k)
            zeker, code = not (len(r) > 13 and r[13]), str(r[8] or "")
            if code:
                acties += 1
                b, prijs = a.setdefault(k, []), r[2] if zeker else 0
                if b and b[-1][2] == code and t - b[-1][1] <= GAT:
                    b[-1][1], b[-1][3] = t, prijs or b[-1][3]
                elif b and b[-1][0] == t:   # tweede run op dezelfde dag
                    b[-1] = [t, t, code, prijs]
                else:
                    b.append([t, t, code, prijs])
            if st["id"] not in winkels or not zeker:
                continue
            n += 1
            x = h.setdefault(k, [])
            if not x:
                x.append([t, r[2]])
            elif abs(x[-1][1] - r[2]) > 0.004:
                anders += 1
                if x[-1][0] == t:   # tweede run op dezelfde dag
                    x[-1][1] = r[2]
                    if len(x) > 1 and abs(x[-2][1] - r[2]) <= 0.004:   # toch weer de prijs van gisteren
                        x.pop()
                else:
                    x.append([t, r[2]])
                    del x[:-MAX]
            if len(x) > 1 and t - x[-1][0] <= GEZAKT and not r[8] and not r[9]:
                was = x[-2][1]
                if was - r[2] >= 0.1 and 0.05 <= 1 - r[2] / was <= 0.6:
                    r[5] = was
                    gezakt += 1
            if r[8] or not r[9]:   # een aanbieding die we niet kunnen uitrekenen: dan zeggen we niets
                o = _oordeel(x, a.get(k, []), r[2], code, t)
                if o and r[4]:
                    uit["v" if o[1] else "l"][r[4]] = o[1] or o[0]
        if h or a:
            schrijf(f"historie/{st['id']}.json", {"p": h, "a": a})
        if uit["l"] or uit["v"]:
            laag[st["id"]] = uit
    schrijf("laag.json", laag)
    return n, anders, gezakt, acties
