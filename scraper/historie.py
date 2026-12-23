"""Prijsgeschiedenis: wat kostte een product eerder?

Per winkel een klein bestand, historie/<winkel>.json, met alleen de dagen waarop de gewone prijs veranderde:

    {"p": {"54869": [[356, 0.89], [371, 0.95]]}}        356 = de 356e dag sinds 1 januari 2026

Zo weten we welke prijzen echt gezakt zijn, en later ook of een aanbieding wel zo goed is als hij lijkt.
Alleen prijzen die we zelf bij de winkel hebben gelezen tellen mee, geen prijzen uit de open data.
"""
from datetime import date

START = date(2026, 1, 1)
GEZAKT = 14          # zoveel dagen laten we zien dat een prijs gezakt is
MAX = 30             # zoveel veranderingen onthouden we per product


def bijwerken(stores, rows, sleutel, lees, schrijf, winkels, vandaag=None):
    """Werkt de bestanden bij en zet in het 6e veld (was) de oude prijs van producten die pas goedkoper zijn geworden.
    Geeft (aantal producten, aantal veranderd, aantal gezakt)."""
    t = ((vandaag or date.today()) - START).days
    n = anders = gezakt = 0
    for si, st in enumerate(stores):
        if st["id"] not in winkels:
            continue
        h = (lees(f"historie/{st['id']}.json") or {}).get("p") or {}
        gezien = 0
        for r in rows:
            if r[0] != si or (len(r) > 13 and r[13]) or not r[2]:
                continue
            gezien += 1
            x = h.setdefault(sleutel(st["id"], r), [])
            if not x:
                x.append([t, r[2]])
            elif abs(x[-1][1] - r[2]) > 0.004:
                anders += 1
                if x[-1][0] == t:   # tweede run op dezelfde dag
                    x[-1][1] = r[2]
                else:
                    x.append([t, r[2]])
                    del x[:-MAX]
            if len(x) > 1 and t - x[-1][0] <= GEZAKT and not r[8] and not r[9]:
                oud = x[-2][1]
                if oud - r[2] >= 0.1 and 0.05 <= 1 - r[2] / oud <= 0.6:
                    r[5] = oud
                    gezakt += 1
        if len(h) > 3 * gezien > 0:   # producten die al lang weg zijn
            h = {k: x for k, x in h.items() if t - x[-1][0] < 200}
        n += gezien
        schrijf(f"historie/{st['id']}.json", {"p": h})
    return n, anders, gezakt
