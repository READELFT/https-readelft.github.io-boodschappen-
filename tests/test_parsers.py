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


def test_apify_ah_items():
    from datetime import date, timedelta
    from scraper.apify_ah import _to_promos
    t = date.today()
    items = [
        {"productId": "430599", "name": "Segafredo bonen", "price": 7.49, "wasPrice": 9.99, "promotionLabel": "25% korting",
         "promotionStart": (t - timedelta(days=1)).isoformat(), "promotionEnd": (t + timedelta(days=5)).isoformat(), "url": "u"},
        {"productId": "1", "name": "AH brood", "price": 2.39, "promotionLabel": "2 voor 3.49", "quantityFrom": 2, "quantityPrice": 3.49,
         "promotionStart": t.isoformat(), "promotionEnd": t.isoformat()},
        {"productId": "2", "name": "Volgende week", "price": 1, "promotionLabel": "1+1 gratis",
         "promotionStart": (t + timedelta(days=3)).isoformat(), "promotionEnd": (t + timedelta(days=9)).isoformat()},
    ]
    p = _to_promos(items)
    assert [x["key"] for x in p] == ["wi430599", "wi1"]
    assert p[0]["code"] == "f7.49" and p[1]["code"] == "n2:3.49"


def test_brands():
    from scraper.locations import brand_of
    assert brand_of({"brand": "Albert Heijn XL"}) == "ah"
    assert brand_of({"brand": "AH to go"}) == ""
    assert brand_of({"brand": "PLUS"}) == "plus"
    assert brand_of({"brand": "Dirk van den Broek"}) == "dirk"
    assert brand_of({"name": "DekaMarkt"}) == "dekamarkt"
    assert brand_of({"brand": "Ekoplaza"}) == "ekoplaza" and brand_of({"brand": "Marqt"}) == ""


def test_kruidvat_product():
    import json as _j
    from scraper.kruidvat import parse_product
    state = {"cx-state": {"product": {"details": {"entities": {"123": {"value": {
        "code": "123", "name": "Kruidvat Toiletpapier 3-laags 16 rollen", "ean": "8710000000001",
        "price": {"value": 5.99, "oldValue": 7.99}, "topPromotion": {"description": "25% korting"},
        "images": [{"format": "product", "url": "/medias/x.jpg"}]}}}}}}}
    html = '<script id="spartacus-app-state" type="application/json">' + _j.dumps(state) + "</script>"
    p = parse_product(html, "https://www.kruidvat.nl/kruidvat-toiletpapier/p/123")
    assert p["price"] == 7.99 and p["now"] == 5.99 and p["code"] == "f5.99" and p["ean"] == "8710000000001"
    assert p["img"] == "https://www.kruidvat.nl/medias/x.jpg" and p["text"] == "25% korting"
    from scraper.locations import brand_of
    assert brand_of({"brand": "Kruidvat"}) == "kruidvat"


def test_ekoplaza_card():
    from scraper.stores import parse_card
    assert parse_card("+ | 2 | AANBIEDING | Mortadella | Fumagalli - 70 Gram | 2 | 87 | 3,19 | Mortadella") == ("Mortadella", "", "70 Gram", 2.87, 3.19)


def test_aldi_tiles():
    from scraper.catalog import parse_aldi_tiles
    page = ('<div class="product-tile" role="link"><img src="https://prd.an-pcm.com/x.png?a=1&amp;b=2"/>'
            '<p class="product-tile__content__upper__brand-name" data-testid="brand-name">MILSANI</p>'
            '<h2 class="heading product-tile__content__upper__product-name" data-testid="product-name">Romige kwark</h2>'
            '<span class="tag__label tag__label--price" data-testid="tag-current-price-amount">1.89</span>'
            '<span class="tag__marker tag__marker--salesunit" data-testid="tag-sales-unit">500 g</span>'
            '<a title="Romige kwark" href="https://www.aldi.nl/product/romige-kwark-1235974.html" class="link">x</a></div>'
            '<div class="product-tile" role="link"><div class="tag__promo"><span class="tag__label label" data-testid="tag-promo-label">-52%</span></div>'
            '<h2 class="x product-name" data-testid="product-name">Gerookte Noorse zalm</h2>'
            '<span class="tag__label tag__label--price" data-testid="tag-current-price-amount">1.79</span>'
            '<div class="tag__cross-price" data-testid="tag-cross-price"><span class="tag__label strike-price"><span>3.79</span></span></div>'
            '<span class="tag__marker tag__marker--salesunit">100 g</span>'
            '<a title="Gerookte Noorse zalm" href="https://www.aldi.nl/product/zalm-1234567.html">x</a></div>')
    a, b = parse_aldi_tiles(page)
    assert a["name"] == "Milsani Romige kwark" and a["price"] == 1.89 and a["size"] == "500 g" and a["key"] == "1235974"
    assert a["img"] == "https://prd.an-pcm.com/x.png?a=1&b=2"
    assert b["price"] == 3.79 and b["now"] == 1.79 and b["was"] == 3.79 and b["promo"] == "-52%"


def test_catalogus_leaves_and_items():
    from scraper.catalogus import leaves_of, to_item
    assert leaves_of(["https://x.nl/a", "https://x.nl/a/b", "https://x.nl/a/b/c", "https://x.nl/a/d", "https://x.nl/e"], 2) == \
        ["https://x.nl/a/b/c", "https://x.nl/a/d"]
    it = to_item({"text": "Eieren M/L - 6 stuks | 6 Stuks | 2 | 59", "href": "https://p/1", "img": ""}, "https://p")
    assert (it["n"], it["p"], it["z"], it["now"]) == ("Eieren M/L - 6 stuks", 2.59, "6 stuks", 0)
    it = to_item({"text": "Jumbo Handsinaasappelen 2 kg | 2 KG | voor 2,49 | Oude prijs: € 2,99 | 2,99 | Nieuwe prijs: € 2,49 | 2 | 49", "href": "h"}, "p")
    assert (it["p"], it["now"], it["l"]) == (2.99, 2.49, "voor 2,49")
    it = to_item({"text": "BELBAKE | Cheesecake | 2.63 | 365 g", "href": "h"}, "p")
    assert it["n"] == "Belbake Cheesecake"
    assert to_item({"text": "2 | 29 | Bio+ Biologische eieren s/m/l | 6 stuks", "href": "h"}, "p")["p"] == 2.29


def test_catalogus_zelfde_naam_andere_maat(monkeypatch, tmp_path):
    import scraper.run as R
    items = [{"n": "Caprisun orange", "z": "10 Stuks", "p": 5.49, "u": "https://spar/a/"},
             {"n": "Caprisun orange", "z": "200 Milliliter", "p": 0.75, "u": "https://spar/b/"},
             {"n": "Cola", "z": "1,5 Liter", "p": 2.5, "u": "https://spar/c/"},
             {"n": "Losse krop sla", "z": "", "p": 1.1, "u": "https://spar/d/"}]
    monkeypatch.setattr(R, "OUT", str(tmp_path))
    monkeypatch.setattr(R, "CAT_STORES", {"spar": {}})
    monkeypatch.setattr(R, "previous", lambda n: {"items": {i["u"]: i for i in items}})
    mk = lambda n, p, z: [0, n, p, z, "x", 0, 0, "", "", "", "", "", ""]
    rows = [mk("Caprisun orange", 0.69, "200 ml"), mk("Cola", 2.0, "1500 ml"), mk("Losse krop sla", 1.0, "")]
    R.add_catalogus([{"id": "spar", "n": "Spar", "u": ""}], rows, {})
    assert sorted((r[1], r[3], r[2]) for r in rows) == [("Caprisun orange", "10 Stuks", 5.49), ("Caprisun orange", "200 ml", 0.75),
                                                       ("Cola", "1500 ml", 2.5), ("Losse krop sla", "", 1.1)]


def test_catalogus_oude_prijzen(monkeypatch, tmp_path):
    import scraper.run as R
    items = {str(k): {"n": f"Product {k}", "z": "1 kg", "p": 2.0, "u": f"https://spar/{k}/"} for k in range(1200)}
    monkeypatch.setattr(R, "OUT", str(tmp_path))
    monkeypatch.setattr(R, "CAT_STORES", {"spar": {}})
    monkeypatch.setattr(R, "previous", lambda n: {"items": items})
    rows = [[0, n, 1.0, "1 kg", "x", 0, 0, "", "", "", "", "", ""] for n in ("Product 5", "Bestaat niet meer")]
    assert [r[1] for r in R.add_catalogus([{"id": "spar", "n": "Spar", "u": ""}], rows, {})] == ["Bestaat niet meer"]


def test_catalogus_artikelnummer_gaat_voor_naam(monkeypatch, tmp_path):
    import scraper.run as R
    assert R.key_of("spar", "https://www.spar.nl/caprisun-orange-3051471/") == R.key_of("spar", "caprisun-orange-3051471/") == "3051471"
    assert R.key_of("vomar", "baby-kind/x/x/149024") == R.key_of("vomar", "https://www.vomar.nl/producten/baby-kind/a/b/149024") == "149024"
    it = {"n": "12m06 Olvarit Pompoen Kip Pasta", "z": "250 g", "p": 2.0, "u": "https://www.vomar.nl/producten/baby-kind/a/b/149024"}
    monkeypatch.setattr(R, "OUT", str(tmp_path))
    monkeypatch.setattr(R, "CAT_STORES", {"vomar": {}})
    monkeypatch.setattr(R, "previous", lambda n: {"items": {"a": it}})
    rows = [[0, "12m06 olvarit pompoen kip past", 1.0, "", "baby-kind/x/x/149024", 0, 0, "", "", "", "", "", ""]]
    R.add_catalogus([{"id": "vomar", "n": "Vomar", "u": ""}], rows, {})
    assert [(r[1], r[2]) for r in rows] == [("12m06 Olvarit Pompoen Kip Pasta", 2.0)]


def test_compact():
    import scraper.run as R
    st = [{"id": "spar", "u": "https://www.spar.nl/"}, {"id": "aldi", "u": ""}]
    a = [0, "Cola", 1.8900000000000001, "1 l", "https://www.spar.nl/cola-1/", 0, 1.89, "l", "", "", "", "", ""]
    b = [1, "Sap", 1.0, "", "https://www.aldi.nl/x", 0, 0, "", "", "", "", "https://p/a.png?width=1440&height=1440&fit=bounds&canvas=1440%2C1440", ""]
    c = [0, "Oud", 1.0, "", "oud-2/", 0, 0, "", "", "", "", "", "", 1]
    x, y, z = R.compact(st, [a, b, c])
    assert x == [0, "Cola", 1.89, "1 l", "cola-1/", 0, 1.89, "l"]
    assert y[11] == "https://p/a.png?width=240&height=240&fit=bounds&canvas=240%2C240"
    assert z[13] == 1 and a[4].startswith("https")   # het origineel blijft heel


def test_prijzen_per_winkel(tmp_path):
    import json
    import scraper.run as R
    st = [{"id": "ah", "n": "AH", "u": ""}, {"id": "toko-x", "n": "Toko X", "u": ""}, {"id": "leeg", "n": "Leeg", "u": ""}]
    rows = [[0, f"Product {k}", 1.5, "1 l", str(k), 0, 1.5, "l", "", "", "", "", ""] for k in range(100)] + [[1, "Ketjap", 2.0, "", "a", 0, 0, "", "", "", "", "", ""]]
    idx = R.write_split(st, rows, "2026-12-23", str(tmp_path), part_max=1500)
    assert len(idx[0]["f"]) > 1 and idx[1]["f"] == ["prijzen/toko-x-1.json"] and idx[2]["f"] == []
    back = [r for f in idx[0]["f"] for r in json.load(open(tmp_path / f, encoding="utf-8"))]
    assert [r[1] for r in back] == [f"Product {k}" for k in range(100)]
    assert all((tmp_path / f).stat().st_size <= 1500 + 2 for f in idx[0]["f"])
    assert json.load(open(tmp_path / "prijzen/index.json"))["date"] == "2026-12-23"
