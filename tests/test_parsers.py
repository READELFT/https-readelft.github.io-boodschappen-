"""Tests met echte teksten zoals ze op de sites stonden (december 2026). Draai met: python -m pytest tests"""
import json

from scraper.common import nuxt_data, parse_deal, unit_price
from scraper.stores import _json_after, _rsc_text, parse_card


def test_deals():
    assert parse_deal("25% korting") == "p25"
    assert parse_deal("2 voor 5,00") == "n2:5.00"
    assert parse_deal("voor 1,99") == "f1.99"
    assert parse_deal("1+1 gratis") == "1+1"
    assert parse_deal("2+2 GRATIS") == "2+2"
    assert parse_deal("2e halve PRIJS") == "2e"
    assert parse_deal("2 voor 3.49") == "n2:3.49"
    assert parse_deal("-52%") == "p52"
    assert parse_deal("-76 CENT", 7.19, 7.95) == "f7.19"
    assert parse_deal("3 voor 2.50") == "n3:2.50"
    assert parse_deal("OP=OP", 4.79, 0) == ""
    assert parse_deal("", 1.29, 1.59) == "f1.29"


def test_cards():
    t, label, size, now, was = parse_card("Appels | Zak 1 - 2 kilo. Van € 2.09 tot € 2.47. | bijv. 1 zak à 1.5 kilo elstar | 25% KORTING | 2. | 09 | 2.59")
    assert (t, label, now, was) == ("Appels", "25% KORTING", 2.09, 2.59)
    t, label, size, now, was = parse_card("GOLDEN SEAFOOD | Gerookte Noorse zalm | -52% | 1.79 | 3.79 | 100 g | kg = 17.90 | Gerookte Noorse zalm")
    assert (t, label, size, now, was) == ("Gerookte Noorse zalm", "-52%", "100 g", 1.79, 3.79)
    t, label, size, now, was = parse_card("Hertog Jan Alcoholvrije krat | 7.2 liter | 9. | 50 | 19.99")
    assert (t, now, was) == ("Hertog Jan Alcoholvrije krat", 9.5, 19.99)
    t, label, size, now, was = parse_card("OP=OP 2 voor 3.99 | Alle Feestelijk PLUS Kerstkoekjes | 3. | 99 | 4.38 - 4.98")
    assert t == "Alle Feestelijk PLUS Kerstkoekjes" and now == 3.99 and was == 4.38
    assert parse_card("PER KRAT | 9. | 50") is None


def test_unit_price():
    assert unit_price(1.29, "500 g") == (2.58, "kg")
    assert unit_price(0.89, "Per 500 ml") == (1.78, "l")
    assert unit_price(3.0, "6 x 330 ml") == (1.52, "l")
    assert unit_price(1.0, "per stuk") == (0, "")


def test_nuxt():
    arr = [["ShallowReactive", 1], {"data": 2}, {"x": 3}, [4], {"sku": 5, "price": 6, "title": 7}, "453486ZK", {"price": 8, "promoPrice": 9}, "Turks brood", 129, 96]
    html = f'<script type="application/json" id="__NUXT_DATA__" data-ssr="true">{json.dumps(arr)}</script>'
    root = nuxt_data(html)
    p = root["data"]["x"][0]
    assert p["sku"] == "453486ZK" and p["price"]["promoPrice"] == 96


def test_ah_rsc():
    inner = '99:["$","x",null,{"bonusCategories":[{"title":"Brood","promotions":[{"id":"1","title":"Alle AH brood","promotionLabels":[{"topText":"2 voor","centerText":null,"bottomText":"3.49"}],"webPath":"/bonus/groep/1"}]}]}]'
    html = "<script>self.__next_f.push([1," + json.dumps(inner) + "])</script>"
    cats = _json_after(_rsc_text(html), '"bonusCategories":[')
    assert cats[0]["promotions"][0]["promotionLabels"][0]["bottomText"] == "3.49"
