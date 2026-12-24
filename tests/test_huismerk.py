"""Schatten we het huismerk van Albert Heijn goed? Met echte prijzen van 24 december 2026.

huismerk_echt.json: [naam, maat, oude prijs, echte prijs bij Albert Heijn, [naam, maat, prijs] bij Jumbo, idem bij Plus]
De echte prijs komt uit de bonusfolder; daar staat de gewone schapprijs bij.
"""
import json
import os

import pytest

from scraper import huismerk as H

HIER = os.path.dirname(os.path.abspath(__file__))
WINKELS = [{"id": "ah"}, {"id": "jumbo"}, {"id": "plus"}]


def rij(w, naam, maat, prijs, vlag=""):
    return [w, naam, prijs, maat, f"{w}/{naam}", 0, 0, "", "", "", "", "", "", vlag, "k", ""]


def schat(ah, *anderen):
    """ah en anderen = (naam, maat, prijs); anderen beginnen met 'j' of 'p'. Geeft (prijs, merkje) na het schatten."""
    a = rij(0, *ah, 2)
    H.ah_huismerk(WINKELS, [a] + [rij("jp".index(w) + 1, *r) for w, *r in anderen])
    return a[2], a[13]


def test_dichtbij_de_echte_prijs():
    with open(os.path.join(HIER, "huismerk_echt.json"), encoding="utf-8") as f:
        echt = json.load(f)
    rows, waar = [], {}
    for naam, maat, oud, prijs, j, p in echt:
        rows.append(rij(0, naam, maat, oud, 2))
        waar[id(rows[-1])] = (oud, prijs)
        for w, x in ((1, j), (2, p)):
            if x:
                rows.append(rij(w, *x))
    n = H.ah_huismerk(WINKELS, rows)
    mis = [(abs(r[2] / waar[id(r)][1] - 1), abs(waar[id(r)][0] / waar[id(r)][1] - 1), r[2] / waar[id(r)][1]) for r in rows if r[0] == 0 and r[13] == 3]
    assert n == len(mis) >= .95 * len(echt)
    deel = lambda i, grens: sum(x[i] <= grens for x in mis) / len(mis)
    assert deel(0, .006) >= .75 and deel(0, .105) >= .9 and deel(0, .205) == 1   # drie van de vier precies goed, en nooit ver ernaast
    assert deel(1, .006) <= .4                                                   # de oude prijs was bij minder dan de helft goed
    assert abs(sum(x[2] for x in mis) / len(mis) - 1) < .02                      # gemiddeld niet te goedkoop en niet te duur


@pytest.mark.parametrize("ah, anderen, prijs", [
    # de hoogste van de twee
    (("AH Broccoli", "500 g", 1.05), [("j", "Jumbo Broccoli 500 g", "500 g", 1.29), ("p", "PLUS Broccoli", "Per 500 gram", 1.35)], 1.35),
    (("AH Komkommer", "per stuk", 0.85), [("j", "Jumbo Komkommer", "", 0.85), ("p", "PLUS Komkommer", "Per 1 st", 0.89)], 0.89),
    # sterk in prijs gedaald: alleen als beide winkels het zeggen
    (("AH Zilvervliesrijst", "400 g", 1.09), [("j", "Jumbo Zilvervlies Rijst 400 g", "400 g", 0.59), ("p", "PLUS Zilvervliesrijst", "Per 400 g", 0.55)], 0.59),
    (("AH Zilvervliesrijst", "400 g", 1.09), [("j", "Jumbo Zilvervlies Rijst 400 g", "400 g", 0.59)], None),
    # het goedkoopste brood heet overal anders
    (("AH Extra lang lekker wit heel", "per stuk", 0.95), [("p", "PLUS Rond wit basis heel", "Per 1 st", 0.99)], 0.99),
    # de goedkope lijn is een ander product dan het gewone huismerk
    (("De Zaanse Hoeve Halfvolle melk", "2 l", 1.89), [("j", "Halfvolle Melk 2 L", "2 L", 1.45), ("p", "Zuivelmeester Halfvolle melk", "Per 2000 ml", 1.59), ("p", "PLUS Halfvolle melk", "Per 2000 ml", 2.35)], 1.59),
    # andere soort, andere maat of bijzondere variant: niets doen
    (("AH Halfvolle melk", "1 l", 1.29), [("j", "Jumbo Houdbare Halfvolle Melk 1 L", "1 L", 0.85), ("p", "PLUS Houdbare halfvolle melk", "Per 1000 ml", 0.89)], None),
    (("AH Kipfilet", "300 g", 4.69), [("j", "Jumbo Gerookte Kipfilet 300 g", "300 g", 4.99), ("p", "PLUS Gerookte kipfilet", "Per 300 g", 4.99)], None),
    (("AH Broccoli", "500 g", 1.05), [("j", "Jumbo Biologische Broccoli", "500 g", 1.19), ("p", "Biologisch PLUS Broccoli", "Per 500 g", 1.19)], None),
    (("AH Rundergehakt", "500 g", 5.49), [("j", "Jumbo Rundergehakt 1 kg", "1 kg", 5.99), ("p", "PLUS Rundergehakt", "Per 300 g", 5.49)], None),
    (("AH Greenfields Rundergehakt", "500 g", 8.49), [("j", "Jumbo Rundergehakt 500 g", "500 g", 6.99), ("p", "PLUS Rundergehakt", "Per 500 g", 6.99)], None),
    (("AH Goudse belegen 48+ plakken", "190 g", 3.49), [("p", "PLUS Goudse belegen 30+ plakken", "Per 190 g", 3.55)], None),
])
def test_wat_wel_en_wat_niet(ah, anderen, prijs):
    assert schat(ah, *anderen) == ((prijs, 3) if prijs else (ah[2], 2))


def test_twee_producten_nooit_dezelfde_prijs():
    """Albert Heijn heeft twee halve tijgerbroden, Plus maar één: alleen het brood met de best passende prijs krijgt een schatting."""
    a, b = rij(0, "AH Tijger wit half", "per stuk", 1.09, 2), rij(0, "AH Extra lang lekker tijger wit half", "per stuk", 0.69, 2)
    H.ah_huismerk(WINKELS, [a, b, rij(1, "Jumbo - Boeren Tijgerbrood Wit - Half", "", 0.65), rij(2, "PLUS Boeren wit tijger Half", "Per 1 st", 0.68)])
    assert (a[2], a[13], b[2], b[13]) == (1.09, 2, 0.68, 3)


def test_verse_prijs_blijft_en_oude_telt_niet_mee():
    vers, oud = rij(0, "AH Broccoli", "500 g", 1.19), rij(0, "AH Broccoli", "500 g", 1.05, 2)
    oud[6] = 2.10
    assert H.ah_huismerk(WINKELS, [vers, rij(1, "Jumbo Broccoli 500 g", "500 g", 9.99, 1), rij(2, "PLUS Broccoli", "Per 500 g", 1.25)]) == 0 and vers[2] == 1.19
    assert H.ah_huismerk(WINKELS, [oud, rij(1, "Jumbo Broccoli 500 g", "500 g", 9.99, 1), rij(2, "PLUS Broccoli", "Per 500 g", 1.25)]) == 1 and (oud[2], oud[6], oud[13]) == (1.25, 2.5, 3)
