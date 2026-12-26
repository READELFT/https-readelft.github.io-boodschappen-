"""Tests met echte teksten zoals ze op de sites stonden (december 2026). Draai met: python -m pytest tests"""
import json
import os
import re
from datetime import date, datetime, timedelta, timezone

from scraper import run as R
from scraper import zelfde
from scraper.common import nuxt_data, parse_deal, rsc_text, unit_price
from scraper.stores import _json_after, parse_card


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
    cats = _json_after(rsc_text(html), '"bonusCategories":[')
    assert cats[0]["promotions"][0]["promotionLabels"][0]["bottomText"] == "3.49"


def test_ah_bonus_wordt_goed_uitgerekend():
    """Zo ziet de Bonuslijst er echt uit: quantityPrice is de prijs per stuk, niet voor het hele setje."""
    from datetime import date, timedelta
    from scraper.apify_ah import _to_promos, ah_geheugen, schapprijs
    t = date.today()
    van, tot = {"promotionStart": t.isoformat()}, {"promotionEnd": t.isoformat()}
    def it(nr, naam, prijs, label, was=None, n=None, per=None, maat="", **k):
        return {"productId": str(nr), "name": naam, "price": prijs, "wasPrice": was, "promotionLabel": label, "quantityFrom": n, "quantityPrice": per,
                "packSize": maat, "url": f"https://www.ah.nl/producten/product/wi{nr}/x", **van, **tot, **k}
    items = [it(1, "Segafredo bonen", 7.49, "25% korting", 9.99), it(2, "AH Snoepgroente paprika", 1.99, "3 VOOR 5.00", None, 3, 1.667),
             it(3, "AH Mini hamburger", 3.99, "1 + 1 gratis", None, 2, 1.995), it(4, "Lindt", 3.99, "2e Halve Prijs", None, 2, 2.993),
             it(5, "AH Gegrilde beenham", 3.49, "100 GRAM VOOR 1.99", maat="ca. 110 g"), it(6, "Red Bull", 20.99, "Online 1+1 gratis", None, 2, 10.495),
             it(7, "AH Aardappel sterren", 1.99, "BONUS"), it(8, "AH Spruitjes", 0.99, "VOOR 0.99", 1.49)]
    items.append(dict(it(9, "Volgende week", 1, "1+1 gratis"), promotionStart=(t + timedelta(days=3)).isoformat(), promotionEnd=(t + timedelta(days=9)).isoformat()))
    p = {x["key"]: (x["was"], x["code"], x["text"]) for x in _to_promos(items)}
    assert p == {"wi1": (9.99, "f7.49", "25% korting"), "wi2": (1.99, "n3:5.00", "3 voor 5,00"), "wi3": (3.99, "1+1", "1+1 gratis"), "wi4": (3.99, "2e", "2e halve prijs"),
                 "wi5": (3.49, "f2.19", "100 gram voor 1,99"), "wi6": (20.99, "", ""), "wi7": (1.99, "", "Bonus"), "wi8": (1.49, "f0.99", "Nu € 0,99")}
    assert schapprijs(items[6]) == 0   # alleen 'BONUS': de gewone prijs is onbekend
    g = ah_geheugen({"fetched": "2026-12-21", "items": items}, {"wi99": ["Oud", 1.0, "", "wi99/x", "", "", "2026-11-01"]})
    assert g["wi2"][:4] == ["AH Snoepgroente paprika", 1.99, "", "wi2/x"] and "wi7" not in g and g["wi99"][1] == 1.0


def test_acties_een_schrijfwijze():
    from scraper.common import actie_tekst, prijs_en_actie
    for prijs, nu, tekst, uit in ((0.84, 0.50, "4 voor 1,99", (0.84, "n4:1.99", "4 voor 1,99")),      # los blikje
                                  (3.29, 1.99, "4 voor 1,99", (3.29, "f1.99", "Nu € 1,99")),           # een pak van vier
                                  (3.29, 3.19, "2 voor 6.00", (3.19, "n2:6.00", "2 voor 6,00")),
                                  (1.22, 1.14, "1+1 gratis", (1.14, "1+1", "1+1 gratis")), (3.99, 2.0, "1 + 1 Gratis", (3.99, "1+1", "1+1 gratis")),
                                  (4.0, 3.0, "25 % korting", (4.0, "f3.00", "25% korting")), (0.95, 0.91, "25% KORTING", (0.95, "f0.91", "Nu € 0,91")),
                                  (4.0, 0, "25% korting", (4.0, "p25", "25% korting")), (2.95, 1.99, "per zak 1,99", (2.95, "f1.99", "Nu € 1,99"))):
        p, c = prijs_en_actie(prijs, nu, tekst)
        assert (p, c, actie_tekst(c, tekst, p)) == uit, tekst
    assert prijs_en_actie(22.99, 18.99, "voor 18,99 Alleen online") == (22.99, "")   # geldt niet in de winkel
    assert prijs_en_actie(2.39, 0, "2 voor 5,00")[1] == ""                          # geen voordeel
    assert actie_tekst("f1.49", "Nu € 1,49 met Lidl Plus", 1.99) == "Nu € 1,49 met Lidl Plus"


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
    assert to_item({"text": "2 | 29 | Bio+ Biologische eieren s/m/l | 6 stuks", "href": "h"}, "p")["p"] == 2.29


def test_catalogus_zelfde_naam_andere_maat(monkeypatch, tmp_path):
    import scraper.run as R
    items = [{"n": "Caprisun orange", "z": "10 Stuks", "p": 5.49, "u": "https://spar/a/"},
             {"n": "Caprisun orange", "z": "200 Milliliter", "p": 0.75, "u": "https://spar/b/"},
             {"n": "Cola", "z": "1,5 Liter", "p": 2.5, "u": "https://spar/c/"},
             {"n": "Losse krop sla", "z": "", "p": 1.1, "u": "https://spar/d/"}]
    monkeypatch.setattr(R, "OUT", str(tmp_path))
    monkeypatch.setattr(R, "CAT_STORES", {"spar": {}})
    monkeypatch.setattr(R, "previous", lambda n, **k: {"items": {i["u"]: i for i in items}})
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
    monkeypatch.setattr(R, "previous", lambda n, **k: {"items": items})
    rows = [[0, n, 1.0, "1 kg", "x", 0, 0, "", "", "", "", "", ""] for n in ("Product 5", "Bestaat niet meer")]
    assert [r[1] for r in R.add_catalogus([{"id": "spar", "n": "Spar", "u": ""}], rows, {})] == ["Bestaat niet meer"]


def test_catalogus_artikelnummer_gaat_voor_naam(monkeypatch, tmp_path):
    import scraper.run as R
    assert R.key_of("spar", "https://www.spar.nl/caprisun-orange-3051471/") == R.key_of("spar", "caprisun-orange-3051471/") == "3051471"
    assert R.key_of("vomar", "baby-kind/x/x/149024") == R.key_of("vomar", "https://www.vomar.nl/producten/baby-kind/a/b/149024") == "149024"
    it = {"n": "12m06 Olvarit Pompoen Kip Pasta", "z": "250 g", "p": 2.0, "u": "https://www.vomar.nl/producten/baby-kind/a/b/149024"}
    monkeypatch.setattr(R, "OUT", str(tmp_path))
    monkeypatch.setattr(R, "CAT_STORES", {"vomar": {}})
    monkeypatch.setattr(R, "previous", lambda n, **k: {"items": {"a": it}})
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


def test_top100(tmp_path):
    """De dagelijkse controle gebruikt de zoekcode uit de app; deze test merkt het als die twee niet meer passen."""
    import os
    import shutil
    import subprocess
    if not shutil.which("node"):
        return
    root = os.path.join(os.path.dirname(__file__), "..")
    shutil.copy(os.path.join(root, "site", "index.html"), tmp_path / "index.html")
    (tmp_path / "prijzen").mkdir()
    rows = [[0, "AH Kaas smaak flips", 1.09, "200 g", "a", 0, 5.45, "kg"], [0, "AH Goudse kaas jong 48+ stuk", 4.5, "450 g", "b", 0, 10, "kg"],
            [0, "Gedemineraliseerd water", 0.5, "1 l", "c", 0, 0.5, "l"], [0, "Lay's Paprika", 2.0, "200 g", "d", 0, 10, "kg"]]
    rows += [[0, f"Vulling {i}", 1, "", f"v{i}"] for i in range(1000)]
    (tmp_path / "prijzen" / "ah-1.json").write_text(json.dumps({"rows": rows}))
    (tmp_path / "prijzen" / "index.json").write_text(json.dumps({"date": "2026-12-23", "stores": [{"id": "ah", "n": "AH", "f": ["prijzen/ah-1.json"]}]}))
    subprocess.run(["node", os.path.join(root, "scraper", "top100.mjs"), str(tmp_path)], check=True, timeout=60)
    d = json.loads((tmp_path / "top100.json").read_text())
    assert d["fout"] == []
    assert "ah|kaas" not in d["niets"] and "ah|water" in d["niets"] and "ah|paprika" in d["niets"]


def test_top100_mail():
    from scraper.controle import problems_top100
    old = {"woorden": 100, "fout": [["ah", "kaas", "x"]], "winkels": {"ah": {"goed": 95}}}
    assert problems_top100(old, old) == [] and problems_top100(old, None) == []
    new = {"woorden": 100, "fout": [["ah", w, "y"] for w in ("kaas", "melk", "vla", "ham")], "winkels": {"ah": {"goed": 60}}}
    assert len(problems_top100(new, old)) == 4


def test_bonnen():
    """Leest tekst van nagemaakte bonnen: winkel, totaal en regels moeten kloppen."""
    import os
    import shutil
    import subprocess
    if not shutil.which("node"):
        return
    bon = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "site", "bon", "bon.js"))
    ah = "Albert Heijn 1\n2 HALFV MELK 1,15 2,30\n1 KIPFILET 5,49 25%\n0.512KG TROSTOMAAT 2,99 1,53\n+STATIEGELD 0,15\nBONUS KIPFILET -1,37\nTOTAAL 8,10\nPINNEN 8,10"
    jumbo = "JUMBO\nMAGGI SAUS 39 G 2,58\n2 XxX 1,25\nROND WIT 1,85\nActie korting -0,50\nTOTAAL 3,85"
    code = f"const B=require({json.dumps(bon)});console.log(JSON.stringify([{json.dumps(ah)},{json.dumps(jumbo)}].map(B.ontleed)))"
    a, j = json.loads(subprocess.run(["node", "-e", code], check=True, capture_output=True, text=True, timeout=30).stdout)
    assert (a["winkel"], a["totaal"], a["klopt"], len(a["regels"])) == ("ah", 8.10, True, 3)
    assert (j["winkel"], j["totaal"], j["klopt"], j["regels"][0]["t"], j["regels"][0]["q"]) == ("jumbo", 3.85, True, 2.5, 2)
    # korting hoort bij het product dat erbij staat, en twee foto's van een lange bon worden één bon
    assert [x.get("kb") for x in a["regels"]] == [None, 1.37, None]
    een = "JUMBO\nKOMKOMMER 0,85\nBANANEN 1,69\nKIPFILET 5,49\nRIJST 1,39"
    twee = "KIPFlLET 5,49\nRIJST 1,39\nVOLKOREN BROOD 1,89\nTOTAAL 11,31"
    code = f"const B=require({json.dumps(bon)});const p=B.plak({json.dumps(een)},{json.dumps(twee)});console.log(JSON.stringify([p.n,B.ontleed(p.t)]))"
    n, b = json.loads(subprocess.run(["node", "-e", code], check=True, capture_output=True, text=True, timeout=30).stdout)
    assert (n, len(b["regels"]), b["totaal"], b["klopt"]) == (2, 5, 11.31, True)


# ---------------- betere scrapers ----------------
def _nuxt(boom):
    """Maakt een pagina zoals Nuxt die verstuurt: één platte lijst waarin alles naar elkaar verwijst."""
    a = []

    def zet(x):
        i = len(a)
        a.append(None)
        if isinstance(x, dict):
            a[i] = {k: zet(v) for k, v in x.items()}
        elif isinstance(x, list):
            a[i] = [zet(v) for v in x]
        else:
            a[i] = x
        return i
    zet(boom)
    return f'<script type="application/json" id="__NUXT_DATA__">{json.dumps(a)}</script>'


def _dirk(naam, normaal, actie=0, teken="", id_=1, maat="1 liter"):
    return {"headerText": naam, "packaging": maat, "productId": id_, "url": f"/boodschappen/zuivel-kaas/melk-karnemelk/{naam.lower().replace(' ', '%20')}/{id_}",
            "image": "https://x.nl/a.png", "price": {"offerPrice": actie, "normalPrice": normaal, "priceToShow": actie or normaal,
                                                     "textPriceSign": teken, "isOffer": bool(actie)}}


def test_dirk_onder_een_euro_en_acties():
    from scraper.lezers import detailresult
    html = _nuxt({"p": [_dirk("1 de Beste Halfvolle melk", 0.89, id_=54869), _dirk("Zoete aardappelen", 2.98, 1.98, "", 2),
                        _dirk("Rode kriel", 2.29, 1.99, "1 KILO", 3), _dirk("Snoep komkommer", 2.29, 2.29, "2 voor 3,5", 4)]})
    r = detailresult(html, "https://www.dirk.nl/boodschappen/zuivel-kaas/melk-karnemelk").items
    assert [(x["n"], x["p"], x["now"], x["l"]) for x in r] == [
        ("1 de Beste Halfvolle melk", 0.89, 0, ""), ("Zoete aardappelen", 2.98, 1.98, ""), ("Rode kriel", 2.29, 1.99, ""),
        ("Snoep komkommer", 2.29, 0, "2 voor 3,5")]
    assert r[0]["c"] == "z" and R.key_of("dirk", r[0]["u"]) == "54869"
    assert detailresult("<html>geen gegevens</html>", "https://www.dirk.nl/") is None


def test_aanbiedingen_van_dirk_en_deka():
    from scraper.lezers import detail_acties
    from scraper.stores import van_lezer
    nu = date.today()
    d = lambda n: (nu + timedelta(days=n)).isoformat()
    def p(nr, naam, normaal, actie, teken="", van=-1, tot=3):
        return {"productId": nr, "normalPrice": normaal, "offerPrice": actie, "startDate": d(van) + "T00:00:00.000+01:00", "endDate": d(tot) + "T23:59:59.000+01:00",
                "productOffer": {"textPriceSign": teken}, "productInformation": {"headerText": naam, "packaging": "500 g", "image": "artikelen/1.png"}}
    offers = [{"offerId": 1, "textPriceSign": "2 voor 3,5", "products": [p(1, "Komkommer", 2.29, 2.29, "2 voor 3,5")]},
              {"offerId": 2, "textPriceSign": "450 gram 2,49", "products": [p(2, "Friet", 3.19, 2.49, "450 gram 2,49"), p(3, "Lychees", 5.98, 5.98), p(4, "Volgende week", 2, 1, "", 2, 9)]},
              {"offerId": 3, "packagingDescription": "Pak 2 stuks. VAN 7.99", "products": [p(5, "Biefstuk", 5.99, 5.99)]}]
    r = {x["key"]: (x["was"], x["code"], x["text"]) for x in van_lezer("dirk", detail_acties(_nuxt({"data": {"offers": offers}}), "dirk.nl"))}
    assert r == {"1": (2.29, "n2:3.50", "2 voor 3,50"), "2": (3.19, "f2.49", "Nu € 2,49"), "3": (5.98, "", "Aanbieding"), "5": (7.99, "f5.99", "Nu € 5,99")}


def _jdag(n):
    d = date.today() + timedelta(days=n)
    return {"date": d.day, "monthShort": "jan feb mrt apr mei jun jul aug sep okt nov dec".split()[d.month - 1]}


def test_jumbo_gegevens():
    from scraper.lezers import jumbo
    def p(sku, prijs, promo, tags, van=-2, tot=4):
        return {"sku": sku, "title": "Mezzacorona Pinot Grigio", "subtitle": "75 cl", "category": "Bier en wijn", "link": f"/producten/mezzacorona-{sku}",
                "image": "https://www.jumbo.com/x/05112025_1762349643442_1762349646674_8004305000088_1.png", "inAssortment": True, "price": {"price": prijs, "promoPrice": promo},
                "promotions": [{"tags": [{"text": t.strip("!"), "inverse": t.startswith("!")} for t in tg], "start": _jdag(van), "end": _jdag(tot)} for tg in tags]}
    a = p("33033FLS", 679, 549, [["Gratis bezorging"], ["voor 5,49"]])
    r = jumbo(_nuxt({"kop": {"__typename": "SearchResultPageHeader", "count": 17472}, "x": [
        a, dict(a), p("1STK", 2299, 1899, [["voor 18,99", "!Alleen online"]]), p("2STK", 500, 400, [["20% korting"]], 3, 9), p("3STK", 289, None, [["2 voor 5,00"]])]}))
    assert r.totaal == 17472 and len(r.items) == 4
    x = r.items[0]
    assert {k: x[k] for k in ("p", "now", "l", "z", "c", "e")} == {"p": 6.79, "now": 5.49, "l": "voor 5,49", "z": "75 cl", "c": "a", "e": "8004305000088"}
    assert x["tm"] == "t/m {date} {monthShort}".format(**_jdag(4))
    assert [(y["now"], y["l"]) for y in r.items[1:]] == [(0, ""), (0, ""), (0, "2 voor 5,00")]   # alleen online, nog niet begonnen, gewone actie


def test_kaartjes_geven_de_echte_naam():
    from scraper.catalogus import goede_naam, to_item
    hv = {"text": "PER STUK 0.69 | Hollandse worteltjes | 500 gram | 0. | 69 | 0. | 99", "nm": "Hollandse worteltjes", "href": "https://hoogvliet.nl/product/x-1", "img": ""}
    r = to_item(hv, "https://hoogvliet.nl/aardappelen-groente-fruit/groente/wortelen")
    assert (r["n"], r["p"], r["now"], r["c"]) == ("Hollandse worteltjes", 0.99, 0.69, "g")
    plus = {"text": "Gratis bezorging bij 2 stuks | PLUS Amandelstaaf | Per 250 g | 2. | 99 | 0", "nm": "PLUS Amandelstaaf", "href": "https://www.plus.nl/product/x-1", "img": ""}
    r = to_item(plus, "https://www.plus.nl/producten/kerst/kerstlekkernijen")
    assert (r["n"], r["p"], r["l"], r["c"]) == ("PLUS Amandelstaaf", 2.99, "", "")
    for n in ("1 Kilo van 2.29", "van 2.19", "Per Stuk van 1.79", "Kerstknaller van 3.85", "filter en sorteer", "home", "Gratis bezorging bij 2 stuks", "1.00 korting", "Prijs: € 3,15"):
        assert not goede_naam(n), n
    for n in ("Van Gilse Kristalsuiker", "Van 't Huijs Hasselback aardappelen", "7up", "Dove", "Nieuwe aardappelen", "Homemade cake", "Perla koffie", "Filterkoffie", "Aanmaaklimonade"):
        assert goede_naam(n), n


def test_hoogvliet():
    from scraper.lezers import hoogvliet
    d = lambda n: (datetime.now(timezone.utc) + timedelta(days=n)).isoformat()
    def p(sku, prijs, nu, label="", van=-3, **k):
        return {"sku": sku, "display_name": "Snack tomaten", "is_promotion": bool(label), "is_promotion_online_only": False, "is_promotion_group": False, "discount_label": label,
                "promotion_meta_data": {"valid_from": d(van), "valid_to": d(3)}, "sub_title_attributes": {"volume": "500", "unit": "Gram"}, "gtin13": "8715817010372",
                "price_range": {"minimum_price": {"regular_price": {"value": prijs}, "final_price": {"value": nu}}}, "product_link": f"/product/snack-tomaten-{sku}",
                "categories": [{"url_path": "aardappelen-groente-fruit/groente"}], "small_image": {"url": "https://x/1.jpg"}, **k}
    items = {"a": p("047519000", 2.89, 1.99, "per stuk 1,99"), "b": p("2", 2.36, 2.36, "1 + 1 Gratis"), "c": p("3", 2, 1, "per stuk 1,00", 2), "d": p("4", 0, 0), "e": p("5", 3, 2, "x", is_promotion_online_only=True)}
    html = '<script id="__NEXT_DATA__" type="application/json">' + json.dumps({"props": {"pageProps": {"fallbackData": json.dumps({"items": items, "total_count": 489, "totalPages": 25})}}}) + "</script>"
    r = hoogvliet(html)
    assert (r.totaal, r.paginas, r.gezien, len(r.items)) == (489, 25, 5, 4)
    x = r.items[0]
    assert (x["p"], x["now"], x["z"], x["c"], x["e"], R.key_of("hoogvliet", x["u"])) == (2.89, 1.99, "500 g", "g", "8715817010372", "047519000") and x["tm"].startswith("t/m ")
    assert [(y["now"], y["l"]) for y in r.items[1:]] == [(0, "1 + 1 Gratis"), (0, ""), (0, "")]   # nog niet begonnen, alleen online
    assert hoogvliet("<html></html>") is None


def test_poiesz():
    from scraper import lezers as L
    u = "https://webwinkel.poiesz-supermarkten.nl/boodschappen/koffie-thee/koffie/filterkoffie"
    def p(nr, prijs, was=None, label=None, ean="8711000003244"):
        return {"id": nr, "name": "Aroma Rood", "price": prijs, "strikeThroughPrice": was, "promotion": bool(label), "promotionLabel": label, "description": "500.00 Gram", "ean": ean, "image": "https://x/1.png"}
    r = L.poiesz(_nuxt({"data": {"subsubcat-products-1": {"items": [p(1, 9.59), p(2, 4.0, 5.0, "1 fles 4.00"), p(3, 8.65, None, "1+1 gratis"), p(4, 2.0, None, "2 flessen 3.50")], "paging": {"pages": 2, "total": 31}}}}), u + "?page=1")
    assert (r.totaal, r.paginas) == (31, 2)
    assert [(x["p"], x["now"], x["l"]) for x in r.items] == [(9.59, 0, ""), (5.0, 4.0, ""), (8.65, 0, "1+1 gratis"), (2.0, 0, "2 voor 3,50")]
    assert (r.items[0]["z"], r.items[0]["c"], r.items[0]["e"]) == ("500 g", "d", "8711000003244")
    menu = [{"url": "koffie", "subCategories": [{"url": "thee", "subSubCategories": [{"url": "groen"}, {"url": "zwart"}]}]}]
    assert L.poiesz_afdelingen(_nuxt({"data": {"menu": menu}})) == ["https://webwinkel.poiesz-supermarkten.nl/boodschappen/koffie/thee/groen", "https://webwinkel.poiesz-supermarkten.nl/boodschappen/koffie/thee/zwart"]
    d = lambda n: (datetime.now() + timedelta(days=n)).isoformat()
    folder = {"validFrom": d(-2), "validUntil": d(3), "categories": [{"offers": [
        {"promotionType": 2, "offerTypeLine1": "3", "newPriceLow": 5.0, "productIDs": [7, 8]}, {"promotionType": 4, "offerTypeLine1": "1+1", "offerTypeLine2": "GRATIS", "productIDs": [9]},
        {"promotionType": 1, "newPriceLow": 1.5, "newPriceHigh": 1.5, "productIDs": [10]}, {"promotionType": 1, "newPriceLow": 1.0, "newPriceHigh": 1.0, "productIDs": [11], "validFrom": d(2)}]}]}
    a = L.poiesz_acties(_nuxt({"data": {"offers": {"offers": folder}}}))
    assert {k: x[0] for k, x in a.items()} == {"7": "n3:5.00", "8": "n3:5.00", "9": "1+1", "10": "f1.50"}
    assert L.poiesz_product(_nuxt({"x": [{"id": 5, "price": 2, "name": "Ander"}, {"id": 261545, "price": 1.19, "name": "Picos", "ean": "8718989072520"}]}), "261545") == (1.19, "8718989072520")


def test_vomar():
    from scraper import lezers as L
    html = _nuxt({"data": {"departments": [{"mainGroups": [{"to": "/producten/vers/kaas"}, {"to": "/producten/vers/fruit"}]}],
                           "p": [{"articleNumber": 215929, "description": "Van Gilse  Poedersuiker", "price": 0.89, "contents": 250, "unit": "gram", "images": [{"fileName": "a.png"}]}]}})
    x = L.vomar(html, "https://www.vomar.nl/producten/voorraadkast/zoetstoffen").items[0]
    assert (x["n"], x["p"], x["z"], x["u"]) == ("Van Gilse Poedersuiker", 0.89, "250 g", "https://www.vomar.nl/producten/voorraadkast/zoetstoffen/van-gilse-poedersuiker/215929")
    assert L.vomar_afdelingen(html) == ["https://www.vomar.nl/producten/vers/kaas", "https://www.vomar.nl/producten/vers/fruit"]
    assert L.vomar(_nuxt({"data": {}}), "https://www.vomar.nl/producten/vers/fruit") is None


def test_lidl():
    import html as H
    import time
    from scraper import lezers as L
    nu = time.time()
    iso = lambda n: datetime.fromtimestamp(nu + n * 86400, timezone.utc).isoformat()
    def p(ian, naam, prijs, soort="Food", oud=0, plus=None, van=0, tot=0, maat="500 g"):
        cp = {"price": prijs, "packaging": {"text": maat}, "endDate": iso(3), **({"oldPrice": oud} if oud else {})}
        x = {"ians": [ian], "fullTitle": naam, "category": soort, "price": cp, "canonicalUrl": f"/p/x/p{ian}", "image": "https://x/1.png", "storeStartDate": van and nu + van * 86400,
             "storeEndDate": tot and nu + tot * 86400, "regionsPrices": {"1": {"currentPrice": cp}}, "keyfacts": {"wonCategoryPrimary": "Werelden/Eten/Kaas & zuivel/Kaas"}}
        if plus:
            x["regionsPrices"]["1"]["currentLidlPlusPrice"] = {"price": {"price": plus, "oldPrice": prijs, "startDate": iso(-1), "endDate": iso(3)}}
        return f'<div data-grid-data="{H.escape(json.dumps(x))}"></div>'
    html = p("1", "Goudse kaas", 4.99) + p("2", "Meloen", 1.99, "F+V", plus=1.49) + p("3", "Brownietaart", 2.99, van=-1, tot=4) + p("4", "Volgende week", 1, van=2, tot=9) + \
        p("5", "Fiets", 499, "Assortiment/Sport en hobby/Fietsen") + p("6", "Brood", 0.89, oud=0.99) + p("7", "Oude actie", 2.0, tot=-30)
    r = L.lidl(html + '<x products-message="72 producten"></html>', "https://www.lidl.nl/h/x/h1", nu)
    x = {y["k"]: y for y in r.items}
    assert r.totaal == 72 and r.gezien == 7 and sorted(x) == ["1", "2", "3", "6", "7"]
    assert (x["1"]["p"], x["1"]["c"], x["1"]["z"]) == (4.99, "z", "500 g") and x["2"]["c"] == "g"
    assert (x["2"]["p"], x["2"]["now"], x["2"]["l"]) == (1.99, 1.49, "Nu € 1,49 met Lidl Plus") and x["2"]["tm"]
    assert x["3"]["tot"] and x["3"]["tm"] and "tot" not in x["7"] and (x["6"]["p"], x["6"]["now"]) == (0.99, 0.89)
    pil = '<li data-testselector="s-navigation-pill-slide-10096197"><a data-label="Diepvriespizza&#39;s &amp; snacks"></a></li>'
    assert L.lidl_onderverdeling(pil) == ["https://www.lidl.nl/h/diepvriespizza-s-snacks/h10096197"]


def _spartegel(nr, naam, prijs):
    import html as H
    g = H.escape(json.dumps({"ProductName": naam, "Price": prijs, "ProductGroupUrl": "vlees-kip-vis-vega/kip"}))
    return f'<div id="product-tile-{nr}"><a href="/{naam.lower()}-{9000000 + nr}/" data-ga-product-data="{g}"></a><img data-src="https://media.spar.nl/product/x.jpg"><span>450 Gram</span></div>'


def test_spar():
    from scraper.lezers import spar
    html = "".join(_spartegel(i, f"Kip{i}", 4.99 if i else 0) for i in range(36)) + "<p> Je hebt <span>36</span> van de <span>170</span> producten gezien </p>"
    r = spar(html, "https://www.spar.nl/boodschappen/vlees-kip-vis-vega/")
    assert (r.totaal, r.paginas, r.gezien, len(r.items)) == (170, 5, 36, 35)   # eentje zonder prijs
    x = r.items[0]
    assert (x["n"], x["p"], x["z"], x["c"], R.key_of("spar", x["u"])) == ("Kip1", 4.99, "450 g", "v", "9000001")
    assert spar(_spartegel(1, "Kip1", 2)).paginas == 1


def test_amazing():
    from scraper.stores import van_lezer
    from scraper.lezers import amazing
    d = lambda n: (date.today() + timedelta(days=n)).strftime("%d/%m/%Y")
    def k(promo, oud, nieuw, naam, merk="Knorr", per="per pak"):
        return (f'<div class="item"><span class="promo">{promo}</span><div class="price"><span class="original-price ">{oud}</span>' + (f'<span class="new-price">{nieuw}</span>' if nieuw else "") +
                f'<span class="label">{per}</span></div><span class="brand">{merk}</span><h4>{naam}<br /></h4><a href="https://amazingoriental.com/product/{naam.lower()}-75g/">x</a></div>')
    html = f"<h1>Aanbiedingen</h1><h2>Weekly<br>Geldig van {d(-1)} t/m {d(5)}</h2>" + k("Amazing Deals", "3,99", "2,99", "Bouillon") + k("3 voor 1,00", "0,49", "", "Noodles") + \
        k("Weekly", "", "4,99", "Qiuyue Pear", "Dag Vers", "per kilo") + f"<h2>Later Geldig van {d(3)} t/m {d(9)}</h2>" + k("x", "2,00", "1,00", "Later")
    assert [(x["title"], x["was"], x["code"], x["text"], x["size"]) for x in van_lezer("amazing", amazing(html))] == [
        ("Knorr Bouillon", 3.99, "f2.99", "Nu € 2,99", "75 g"), ("Knorr Noodles", 0.49, "n3:1.00", "3 voor 1,00", "75 g"), ("Qiuyue Pear", 4.99, "", "Aanbieding", "1 kg")]


def test_aldi_folder():
    from scraper.catalog import aldi_acties
    def t(naam, prijs, was="", promo=""):
        return (f'<div class="product-tile"><h2 class="x product-name" data-testid="product-name">{naam}</h2><span data-testid="tag-promo-label">{promo}</span>'
                f'<span class="tag__label--price">{prijs}</span><span class="tag__marker--salesunit">Inhoud: 10 stuks</span>' + (f'<div class="tag__cross-price"><span><span>{was}</span></span></div>' if was else "") +
                f'<a href="https://www.aldi.nl/product/{naam}-1234567.html"></a></div>')
    html = '<h2 class="k">Vanaf maandag</h2><h2>Vlees, vis en vega</h2>' + t("kip", "5.65", "6.28", "-10%") + t("broodjes", "3.00", "3.70", "2 VOOR") + t("kauwgom", "4.50", "", "2 VOOR") + \
        '<h2>Vanaf woensdag</h2><h2>Keuken</h2>' + t("pan", "14.99", "", "OP=OP") + '<h2>Aardappelen, groenten en fruit</h2>' + t("broccoli", "0.99")
    ma, wo = date(2026, 12, 21), date(2026, 12, 23)
    assert [x["name"] for x, _ in aldi_acties(html, ma)] == ["kip", "broodjes", "kauwgom"]
    r = aldi_acties(html, wo)
    assert [(x["name"], c) for x, c in r] == [("kip", "v"), ("broodjes", "v"), ("kauwgom", "v"), ("broccoli", "g")]   # de pan is geen boodschap
    assert (r[1][0]["price"], r[1][0]["code"], r[1][0]["los"]) == (1.85, "n2:3.00", True) and r[2][0]["los"] is False


def test_officiele_prijs():
    from scraper.lezers import officiele_prijs
    ld = lambda d: f'<script type="application/ld+json" data-x>{json.dumps(d)}</script>'
    assert officiele_prijs(ld({"@type": "Product", "gtin13": ["4335619138230"], "offers": [{"price": 3.69}]})) == (3.69, "4335619138230")
    assert officiele_prijs(ld({"@type": "BreadcrumbList"}) + ld({"@type": "Product", "offers": {"@type": "AggregateOffer", "lowPrice": 1.89}})) == (1.89, "")
    assert officiele_prijs(ld({"@graph": [{"@type": ["Product"], "Gtin13": "8710552289625", "offers": {"Price": "2,15"}}]})) == (2.15, "8710552289625")
    assert officiele_prijs("<html></html>") == (0, "")


def test_robots_met_jokers():
    from scraper.common import lees_robots, mag
    lidl = "User-agent: *\nDisallow: /user-api/*\nDisallow: *?offset=*\nDisallow: *sort=*\n\nUser-agent: SlechteBot\nDisallow: /\n"
    jumbo = "User-agent: * \nAllow: /producten/*?offSet=\nDisallow: /producten/*?searchType=keyword&searchTerms=\nDisallow: /mijn/ # privé\nCrawl-delay: 4"
    for tekst, url, goed in ((lidl, "https://www.lidl.nl/h/fruit/h10095592", True), (lidl, "https://www.lidl.nl/h/fruit/h10095592?offset=48", False),
                             (jumbo, "https://www.jumbo.com/producten/?offSet=24", True), (jumbo, "https://www.jumbo.com/mijn/x", False),
                             (jumbo, "https://www.jumbo.com/producten/x?searchType=keyword&searchTerms=melk", False), ("", "https://x.nl/a", True),
                             ("User-agent: *\nDisallow:\n", "https://x.nl/a", True), ("User-agent: *\nDisallow: /can$\nAllow: /", "https://x.nl/canada", True),
                             ("User-agent: *\nAllow: /\nUser-agent: BoodschappenVergelijker\nDisallow: /", "https://x.nl/a", False)):
        assert mag(lees_robots(tekst)[0], url) is goed, url
    assert lees_robots(jumbo)[1] == 4


def test_afdeling_van_de_winkel():
    from scraper.afdeling import Rader, van_naam, van_pad
    b = "https://hoogvliet.nl/"
    for url, c in ((b + "koffie-thee/thee/kruidenthee", "d"), (b + "zuivel-eieren-boter/boter-margarine/kruidenboter", "z"), (b + "aanbiedingen/zuivel", ""),
                   ("https://www.vomar.nl/producten/diepvries/diepvries-vis-schaaldieren", "i"), ("https://www.vomar.nl/producten/huisdieren/diepvries-dierenvoeding", "r"),
                   ("https://www.dirk.nl/boodschappen/huishoud-huisdieren/toilet-keukenpapier-tissues", "h"), ("https://www.dirk.nl/boodschappen/kind-drogisterij/luiers", "y"),
                   ("https://www.plus.nl/producten/koken-non-food-service/elektronica", "n"), ("https://www.aldi.nl/producten/kaas.html", "z"),
                   (b + "huishoud/diepvries-en-boterhamzakken", "h"), (b + "huishoudelijk/folie-diepvrieszakken", "h"), (b + "diepvries/diepvriesgroente", "i"),
                   ("https://www.aldi.nl/producten/baby-persoonlijke-verzorging.html", "py"), ("https://www.aldi.nl/producten/baby-persoonlijke-verzorging/luiers-baby.html", "y"),
                   ("https://www.aldi.nl/producten/baby-persoonlijke-verzorging/haarverzorging.html", "p"), ("https://www.dirk.nl/boodschappen/baby/voeding", "y")):
        assert van_pad(url) == c, url
    assert van_naam("Koffie en thee") == "d" and van_naam("Non-food en HEMA") == "n" and van_naam("Huishouden en dieren") == "hr"
    vb = [(f"Merk{i} koffiebonen espresso", "d") for i in range(300)] + [(f"Merk{i} vloeibaar wasmiddel kleur", "h") for i in range(300)]
    r = Rader(vb)
    assert r.raad("AH Koffiebonen crema") == "d" and r.raad("Perla wasmiddel") == "h" and r.raad("Onbekend ding") == ""


def _rij(si, naam, prijs, maat="", link="", actie=""):
    return [si, naam, prijs, maat, link, 0, 0, "", actie, "x" if actie else "", "", "", ""]


def test_prijswacht():
    from scraper import kwaliteit as K
    st = [{"id": "dirk", "n": "Dirk"}]
    oud = {("dirk", "1"): (1.00, "1 kg"), ("dirk", "2"): (1.00, "1 kg"), ("dirk", "3"): (1.00, "1 kg"), ("dirk", "4"): (0.20, "1 st")}
    def rijen():
        return [_rij(0, "Melk", 9.99, "1 kg", "1", "f8.00"), _rij(0, "Brood", 1.49, "1 kg", "2"), _rij(0, "Kaas", 6.0, "6 kg", "3"), _rij(0, "Snoepje", 0.75, "1 st", "4")]
    r = rijen()
    stand, vast = K.prijswacht(st, r, oud, {}, R.key_of, "2026-12-23")
    assert [x[2] for x in r] == [1.00, 1.49, 6.0, 0.75] and r[0][8] == "" and len(vast) == 1
    r = rijen()   # zelfde dag nog een keer: nog steeds wachten
    stand2, _ = K.prijswacht(st, r, oud, stand, R.key_of, "2026-12-23")
    assert r[0][2] == 1.00 and stand2 == stand
    r = rijen()   # de volgende dag staat hij er nog zo: dan klopt het
    stand3, vast = K.prijswacht(st, r, oud, stand2, R.key_of, "2026-12-24")
    assert r[0][2] == 9.99 and r[0][8] == "f8.00" and not stand3 and not vast


def test_opruimen_en_dubbel():
    from scraper import kwaliteit as K
    st = [{"id": "dirk", "n": "Dirk"}]
    vers, dub, weg, actie = _rij(0, "Uien", 1.69, "2 kg", "10"), _rij(0, "Uien", 1.50, "2000 g", "11"), _rij(0, "Oude soep", 1, "", "12"), _rij(0, "In actie", 1, "", "13", "1+1")
    stale = [dub, weg, actie]
    b, stand, n = K.opruimen(st, [vers, dub, weg, actie], stale, {}, R.key_of, R._nm, R._maat, "2026-12-01")
    assert b == [vers, weg, actie] and n == 1
    b, stand, n = K.opruimen(st, [vers, weg], [weg], stand, R.key_of, R._nm, R._maat, "2026-12-14")
    assert b == [vers, weg]
    b, stand, n = K.opruimen(st, [vers, weg], [weg], stand, R.key_of, R._nm, R._maat, "2026-12-15")
    assert b == [vers] and n == 1
    b, stand, n = K.opruimen(st, [vers, weg], [weg], stand, R.key_of, R._nm, R._maat, "2026-12-16")   # blijft weg
    assert b == [vers]
    b, stand, n = K.opruimen(st, [vers, weg], [], stand, R.key_of, R._nm, R._maat, "2026-12-17")      # is terug in de winkel
    assert b == [vers, weg] and not stand
    a, c = _rij(0, "Melk", 1, "1 l", "1"), _rij(0, "melk ", 1, "1 L", "2", "1+1")
    assert K.dubbel([a, c, _rij(0, "Melk", 1.1, "1 l", "3")])[0][0] is c


def test_half_geladen_pagina_gooit_niets_weg():
    from scraper.catalogus import bewaar, opschonen
    it = [{"n": f"Product {i}", "p": 1.0, "now": 0, "u": f"https://x.nl/{i}", "c": "g"} for i in range(20)]
    st = {"items": {}, "pages": {}}
    assert bewaar(st, "https://x.nl/groente", it, 100)
    assert bewaar(st, "https://x.nl/groente", it[:3], 150, heel=False) and len(st["items"]) == 20   # niet alles gelezen: niets weggooien
    for _ in range(2):
        assert not bewaar(st, "https://x.nl/groente", it[:3], 200) and len(st["items"]) == 20
    assert bewaar(st, "https://x.nl/groente", it[:3], 300) and len(st["items"]) == 3   # drie keer: het klopt echt
    assert bewaar(st, "https://x.nl/kerst", [{"n": "Product 1", "p": 1.0, "now": 0, "u": "https://x.nl/1", "c": ""}], 400)
    assert st["items"]["https://x.nl/1"]["c"] == "g" and st["items"]["https://x.nl/1"]["pg"] == "https://x.nl/groente"
    dag = 86400
    items = {"a": {"n": "Melk", "t": 100 * dag}, "b": {"n": "Brood", "t": 93 * dag, "pg": "https://x.nl/brood"}, "c": {"n": "van 2.19", "t": 100 * dag},
             "d": {"n": "Weekproduct", "t": 100 * dag, "tot": 99 * dag}}
    assert list(opschonen(items, 100 * dag)) == ["a"]
    assert list(opschonen(items, 100 * dag, {"https://x.nl/brood"})) == ["a", "b"]   # die afdeling doet het even niet
    assert list(opschonen({"b": items["b"]}, 100 * dag)) == ["b"]   # winkel ligt eruit: niet meteen alles kwijt


class _Haler:
    """Een winkel zonder internet: paginas = {adres: broncode of fout}."""

    def __new__(cls, cfg, paginas):
        from scraper import catalogus as C

        class H(C.Haler):
            def bron(self, url):
                self.gezien.append(url)
                p = paginas[url]
                if isinstance(p, Exception):
                    raise p
                self.laatste = p
                return p
        h = H(cfg)
        h.gezien = []
        return h


def test_hele_afdeling_met_alle_paginas(monkeypatch):
    import time
    from scraper import catalogus as C
    monkeypatch.setattr(C, "wachttijd", lambda h: 0)
    P = C.L.Pagina
    it = lambda *n: [{"k": str(i), "n": f"P{i}", "p": 1.0, "u": f"https://x.nl/{i}"} for i in n]
    blad = {"1": P(it(1, 2), 5, 3), "2": P(it(2, 3), 5, 3), "3": P(it(4), 5, 3, 2)}
    cfg = {"lezer": lambda b, u: blad.get(b), "volgende": "{url}?p={n}"}
    eind = time.time() + 60
    items, totaal, gezien, heel = C.lees_afdeling(_Haler(cfg, {"a": "1", "a?p=2": "2", "a?p=3": "3"}), cfg, "a", eind)
    assert [i["k"] for i in items] == ["1", "2", "3", "4"] and (totaal, gezien, heel) == (5, 5, True)
    h = _Haler(cfg, {"a": "1", "a?p=2": C.Storing("status 503"), "a?p=3": "3"})
    items, totaal, gezien, heel = C.lees_afdeling(h, cfg, "a", eind)
    assert len(items) == 3 and not heel and h.gezien.count("a?p=2") == 2   # kapot: nog een keer geprobeerd, de rest gaat door
    cfg = {"lezer": lambda b, u: {"1": P(it(1, 2), 5, 3), "alles": P(it(1, 2, 3, 4, 5), 5, 3)}[b], "alles": "{url}?p={n}"}
    h = _Haler(cfg, {"a": "1", "a?p=3": "alles"})
    assert C.lees_afdeling(h, cfg, "a", eind)[2:] == (5, True) and h.gezien == ["a", "a?p=3"]
    cfg = {"lezer": lambda b, u: {"1": P(it(1, 2), 3), "s": P(it(3), 1)}[b], "onder": lambda b: ["s1"]}
    assert len(C.lees_afdeling(_Haler(cfg, {"a": "1", "s1": "s"}), cfg, "a", eind)[0]) == 3


def test_jumbo_hele_lijst(monkeypatch):
    """De lijst van Jumbo is te lang voor één keer: we gaan verder waar we waren, en tellen of we rond zijn."""
    import time
    from scraper import catalogus as C
    monkeypatch.setattr(C, "wachttijd", lambda h: 0)
    P, N = C.L.Pagina, 100
    cfg = {"lijst": "https://x.nl/?offSet={n}", "stap": 24, "max": 30000,
           "lezer": lambda b, u: P([{"k": f"{i}STK", "n": f"P{i}", "p": 1.0, "u": f"https://www.jumbo.com/producten/p-{i}STK"} for i in range(int(b), min(N, int(b) + 24))], N)}
    def draai(st, stuk=()):
        class H(C.Haler):
            def bron(self, url):
                n = int(url.split("=")[1])
                bezocht.append(n)
                if n in stuk:
                    raise stuk[n]
                return str(n)
        bezocht = []
        return C._lijst(H(cfg), cfg, st, time.time() + 60, int(time.time())), bezocht
    st = {"items": {}, "pages": {}, "telling": {}, "cursor": 0, "bekend": []}
    (gedaan, note), b = draai(st)
    assert len(st["items"]) == N and note == "" and st["cursor"] == 0 and st["telling"]["lijst"] == [N, N, 0] and b[:5] == [0, 24, 48, 72, 96]
    assert C.oordeel(st, time.time())["volledig"]
    st = {"items": {}, "pages": {}, "telling": {}, "cursor": 72, "bekend": []}   # vorige keer tot 72 gekomen
    (gedaan, note), b = draai(st, {24: C.Storing("status 503")})
    assert len(st["items"]) == N - 24 and st["cursor"] == 72 and b[0] == 72 and b.count(24) == 2 and not C.oordeel(st, time.time())["volledig"]
    st = {"items": {}, "pages": {}, "telling": {}, "cursor": 0, "bekend": []}
    try:
        draai(st, {48: C.Blocked("gaf status 403")})
        assert False
    except C.Blocked:
        assert len(st["items"]) == 48 and st["cursor"] == 48   # wat we hadden blijft, volgende keer verder


def test_volgorde_en_oordeel():
    from scraper import catalogus as C
    dag, nu = 86400, 100 * 86400
    b = "https://x.nl/"
    st = {"bekend": [b + "melk", b + "kaas", b + "kerst/bier", b + "leeg", b + "nieuw"],
          "pages": {b + "melk": nu - dag, b + "kaas": nu - 2 * dag, b + "kerst/bier": nu - dag, b + "leeg": nu - dag}, "telling": {b + "melk": [100, 98, 0], b + "kaas": [50, 50, 0], b + "leeg": [0, 0, 2]}}
    assert C.volgorde(st["bekend"], st, nu) == [b + "nieuw", b + "kaas", b + "melk"]
    zelfde = {"pages": {b + str(i): nu - dag for i in range(10)}, "telling": {}}   # Plus: elke nacht de helft
    helft = C.volgorde(list(zelfde["pages"]), zelfde, nu, 2)
    assert len(helft) == 5
    zelfde["pages"].update({u: nu for u in helft})
    volgende = C.volgorde(list(zelfde["pages"]), zelfde, nu + dag, 2)
    assert len(volgende) == 5 and not set(volgende) & set(helft)
    o = C.oordeel(st, nu)
    assert o == {"afdelingen": [2, 3], "producten": [148, 150], "volledig": False}
    st["pages"][b + "nieuw"] = nu
    assert C.oordeel(st, nu)["volledig"]


def test_site_niet_bereikbaar(monkeypatch):
    import pytest
    import requests
    from scraper import common
    class Antwoord:
        ok, status_code = True, 200
        def __init__(self, d):
            self.d = d
        def json(self):
            if self.d is None:
                raise ValueError("geen JSON")
            return self.d
    def get(url, **k):
        if "stuk" in url:
            raise requests.ConnectionError()
        return Antwoord({"a": 1} if url.endswith("wel.json") else None)
    monkeypatch.setattr(common.requests, "get", get)
    monkeypatch.setattr(common.time, "sleep", lambda s: None)
    monkeypatch.setenv("SITE_URL", "https://stuk.nl/ https://goed.nl/")
    assert common.previous("wel.json", streng=True) == {"a": 1}
    monkeypatch.setenv("SITE_URL", "https://goed.nl/")
    assert common.previous("niet.json", streng=True) is None     # bestaat gewoon nog niet
    monkeypatch.setenv("SITE_URL", "https://stuk.nl/")
    assert common.previous("wel.json") is None
    with pytest.raises(common.Onbereikbaar):
        common.previous("wel.json", streng=True)


def test_volledige_winkel_zonder_open_data():
    import time
    nu = time.time()
    it = lambda n, p, nr, **k: {"n": n, "p": p, "z": "1 kg", "u": f"https://www.dirk.nl/boodschappen/a/b/x/{nr}", "t": nu, "c": "g", **k}
    cat = {"dirk": {"items": [it("Uien", 1.5, 1), it("Peren", 3.0, 2, now=2.0, l=""), it("Oud", 3.0, 3, now=2.0, t=nu - 3 * 86400)], "note": "", "date": "", "laatst": nu, "volledig": True}}
    stores, rows, afd, status = [{"id": "ah", "n": "AH", "u": "a/"}, {"id": "dirk", "n": "Dirk", "u": "oud/"}], [_rij(0, "Kaas", 5, "", "wi1/x"), _rij(1, "Bestaat niet meer", 1, "", "99")], {}, {}
    assert R.add_catalogus(stores, rows, status, afd, cat) == []
    assert [(r[0], r[1], r[2], r[8], r[9]) for r in rows] == [(0, "Kaas", 5, "", ""), (1, "Uien", 1.5, "", ""), (1, "Peren", 3.0, "f2.00", "Nu € 2,00"), (1, "Oud", 3.0, "", "")]
    assert stores[1]["u"] == "https://www.dirk.nl/boodschappen/" and R.compact(stores, rows)[1][4] == "a/b/x/1" and afd[id(rows[1])] == "g"
    assert R.vers(cat, "dirk") and not R.vers(cat, "jumbo")
    # één afdeling kapot (zoals het fruit bij Vomar): alleen daarvoor blijft de open data staan, met een merkje
    eigen = [it(f"Merk{i} vloeibaar wasmiddel kleur", 5, 1000 + i, c="h") for i in range(300)] + [it(f"Merk{i} elstar appels", 2, 2000 + i, c="g") for i in range(300)]
    cat = {"vomar": {"items": eigen, "note": "", "date": "", "laatst": nu, "volledig": True, "storing": ["https://www.vomar.nl/producten/vers/fruit"]}}
    rows, twijfel = [_rij(0, "Elstar appels los", 1.69, "", "vers/x/x/1"), _rij(0, "Oud wasmiddel kleur", 1.0, "", "x/x/x/2")], []
    assert R.add_catalogus([{"id": "vomar", "n": "Vomar", "u": "https://www.vomar.nl/producten/"}], rows, {}, {}, cat, twijfel) == []
    assert len(rows) == 601 and [r[1] for r in twijfel] == ["Elstar appels los"] and rows[0][4] == "https://www.vomar.nl/producten/vers/x/x/1"


def test_lidl_op_artikelnummer():
    import time
    nu = time.time()
    it = lambda k, n, p, z, **x: {"k": k, "n": n, "p": p, "z": z, "u": f"https://www.lidl.nl/p/x/p{k}", "t": nu, **x}
    cat = {"lidl": {"items": [it("8128671", "Milbona Halfvolle melk", 1.05, "1 liter"), it("7", "Romanesco", 1.69, "1 stuk", tot=nu + 86400, tm="t/m 27 dec")], "note": "", "date": "", "laatst": nu, "volledig": True}}
    rows = [_rij(0, "Halfv. melk 1L", 0.95, "", "8128671"), _rij(0, "Pindakaas", 1.5, "350 g", "55"), _rij(0, "Milbona halfvolle melk", 0.9, "1 L", "56")]
    twijfel = []
    assert R.add_catalogus([{"id": "lidl", "n": "Lidl", "u": "b/"}], rows, {}, {}, cat, twijfel) == []
    assert [(r[1], r[2], r[4]) for r in rows] == [("Milbona Halfvolle melk", 1.05, "https://www.lidl.nl/p/x/p8128671"), ("Pindakaas", 1.5, "55"), ("Romanesco", 1.69, "https://www.lidl.nl/p/x/p7")]
    assert [r[1] for r in twijfel] == ["Pindakaas"] and rows[2][9:11] == ["Alleen deze week", "t/m 27 dec"]


def test_ah_onthoudt_de_schapprijzen(monkeypatch, tmp_path):
    monkeypatch.setattr(R, "OUT", str(tmp_path))
    vorige = {"ah_prijzen.json": {"p": {"wi3": ["AH Nieuw product", 2.0, "1 l", "wi3/ah-nieuw", "", "d", "2026-12-01"], "wi4": ["AH Al lang weg", 2.0, "", "wi4/x", "", "", "2026-06-01"],
                                        "wi5": ["AH Jam", 1.8, "450 g", "wi5/ah-jam", "", "b", "2026-08-01"]}}}
    monkeypatch.setattr(R, "previous", lambda n, **k: vorige.get(n))
    (tmp_path / "ah_bonus.json").write_text(json.dumps({"fetched": "2026-12-21", "items": [
        {"productId": "1", "name": "AH Halfvolle melk", "price": 1.25, "promotionLabel": "2 voor 2.00", "packSize": "1 l", "url": "https://www.ah.nl/producten/product/wi1/ah-melk", "category": "Zuivel, eieren"}]}))
    stores = [{"id": "ah", "n": "AH", "u": "https://www.ah.nl/producten/product/"}]
    rows, afd, st = [_rij(0, "AH Halfv melk", 1.05, "1 l", "wi1/ah-melk"), _rij(0, "AH Kaas", 5.0, "", "wi2/x"), _rij(0, "AH Jam", 1.5, "450 g", "wi5/ah-jam")], {}, {}
    oud = R.ah_prijzen(stores, rows, afd, st, "2025-11-13", "2026-12-23")
    assert [(r[1], r[2]) for r in rows] == [("AH Halfvolle melk", 1.25), ("AH Kaas", 5.0), ("AH Jam", 1.8), ("AH Nieuw product", 2.0)]
    assert [r[1] for r in oud] == ["AH Kaas", "AH Jam"] and afd[id(rows[0])] == "z" and rows[0][7] == "l"
    assert set(json.loads((tmp_path / "ah_prijzen.json").read_text())["p"]) == {"wi1", "wi3", "wi4", "wi5"}
    assert R.ah_prijzen(stores, rows, afd, st, "2026-12-20", "2026-12-23") == []   # de open data loopt weer


def test_aanbieding_koppelen():
    from scraper.common import promo
    stores = [{"id": "dirk", "n": "Dirk", "u": ""}, {"id": "plus", "n": "Plus", "u": ""}]
    rows = [_rij(0, "Friet", 3.19, "450 g", "a/2", "f2.89"), _rij(1, "PLUS Melk", 1.29, "1 l", "x-55"), _rij(1, "Kaas", 5, "400 g", "x-56"), _rij(1, "Kaas", 9, "800 g", "x-57")]
    R.merge(stores, rows, {"dirk": [promo("dirk", "Friet", "", "Aanbieding", "t/m 27 dec", key="2", was=3.29, vast=True)],
                           "plus": [promo("plus", "PLUS Melk", "1+1", "1+1 gratis", key="", was=2.58, size="Per 1000 ml"), promo("plus", "Kaas", "", "Aanbieding", key="x", now=7.0, size="800 g"),
                                    promo("plus", "Alle Maggi", "2e", "2e halve prijs", was=1.58)]})
    assert rows[0][2] == 3.29 and rows[0][8] == "f2.89"                    # gewone prijs bijgewerkt, de actie blijft staan
    assert rows[1][2] == 1.29 and rows[1][8] == "1+1"                      # zelfde naam en inhoud
    assert rows[2][8] == "" and rows[3][8:10] == ["f7.00", "Nu € 7,00"]    # de goede verpakking
    assert len(rows) == 5 and rows[4][1] == "Alle Maggi"


def test_acties_narekenen():
    from scraper import kwaliteit as K
    st = [{"id": "ah", "n": "AH"}]
    rows = [_rij(0, "Paprika", 1.99, "", "1", "n3:1.00"), _rij(0, "Kip", 5.0, "", "2", "f5.00"), _rij(0, "Kaas", 5.0, "", "3", "1+1"), _rij(0, "Melk", 1.0, "", "4", "n2:1.60")]
    rows[1][9] = "Nu € 5,00"
    weg = K.acties(st, rows)
    assert len(weg) == 1 and "Paprika" in weg[0] and [r[8] for r in rows] == ["", "", "1+1", "n2:1.60"] and rows[1][9] == "Aanbieding"


def test_open_data_staat_stil():
    from scraper import kwaliteit as K
    st, rows = [{"id": "ah", "n": "AH"}, {"id": "dirk", "n": "Dirk"}], [_rij(0, f"P{i}", 1.0, "", f"wi{i}/x") for i in range(400)] + [_rij(1, "x", 1, "", "1")]
    a = K.bron_stand(st, rows, {}, "2026-12-23")
    assert list(a) == ["ah"] and a["ah"]["d"] == "2025-11-13" and 5 < len(a["ah"]["v"]) < 60
    assert K.bron_stand(st, rows, a, "2026-12-24")["ah"]["d"] == "2025-11-13"
    for r in rows:
        r[2] = 1.1
    b = K.bron_stand(st, rows, a, "2026-12-25")
    assert b["ah"]["d"] == "2026-12-25" and K.bron_stand(st, rows, b, "2026-12-26")["ah"]["d"] == "2026-12-25"


def test_prijsgeschiedenis():
    from scraper import historie as H
    st, bak = [{"id": "dirk", "n": "Dirk"}, {"id": "ah", "n": "AH"}], {}
    def dag(d, prijs, code=""):
        rows = [_rij(0, "Uien", prijs, "", "1", code), _rij(1, "Kaas", prijs, "", "2")]
        return rows, H.bijwerken(st, rows, lambda s, r: r[4], bak.get, bak.__setitem__, {"dirk"}, d)
    assert dag(date(2026, 12, 23), 2.0)[1] == (1, 0, 0, 0) and list(bak) == ["historie/dirk.json", "laag.json"]
    r, uit = dag(date(2026, 12, 24), 1.7)
    assert uit == (1, 1, 1, 0) and r[0][5] == 2.0 and r[1][5] == 0
    assert dag(date(2027, 1, 3), 1.7)[0][0][5] == 2.0 and dag(date(2027, 1, 20), 1.7)[0][0][5] == 0   # na twee weken is het geen nieuws meer
    assert dag(date(2027, 1, 21), 1.65)[0][0][5] == 0                                                   # te klein verschil
    assert [x[1] for x in bak["historie/dirk.json"]["p"]["1"]] == [2.0, 1.7, 1.65]


def test_prijsgeschiedenis_aanbiedingen():
    from scraper import historie as H
    st, bak = [{"id": "lidl", "n": "Lidl"}, {"id": "ah", "n": "AH"}], {}
    def dag(d, prijs, code="", link="https://l/p1#spoor=1"):
        ah = _rij(1, "Kaas", 5.0, "", "2", "1+1") + [2]
        while len(ah) < 14:
            ah.insert(-1, "")
        rows = [_rij(0, "Uien", prijs, "", link, code), ah]
        H.bijwerken(st, rows, lambda s, r: r[4], bak.get, bak.__setitem__, {"lidl"}, d)
        return bak["laag.json"].get("lidl")
    assert dag(date(2026, 12, 23), 2.0) is None
    dag(date(2026, 12, 24), 2.0, "1+1", "https://l/p1#spoor=2")   # zelfde product, ander adres
    dag(date(2026, 12, 25), 2.0, "1+1")
    dag(date(2026, 12, 26), 1.9)
    dag(date(2026, 12, 26), 2.0)                                  # tweede run: toch weer de oude prijs
    h = bak["historie/lidl.json"]
    assert h == {"p": {"https://l/p1": [[356, 2.0]]}, "a": {"https://l/p1": [[357, 358, "1+1", 2.0]]}}
    assert bak["historie/ah.json"] == {"p": {}, "a": {"2": [[356, 359, "1+1", 0]]}}   # de gewone prijs weten we daar niet zeker
    assert dag(date(2027, 1, 4), 2.0) is None                                          # pas na twee weken zeggen we iets
    assert dag(date(2027, 1, 20), 2.0, "f1.10") is None                                # was al eens goedkoper
    assert dag(date(2027, 1, 21), 2.0) == {"l": {}, "v": {"https://l/p1#spoor=1": 1.1}}
    assert dag(date(2027, 1, 22), 0.9)["l"] == {"https://l/p1#spoor=1": 4}
    assert H._netjes({"1": [[356, 3.99], [357, 3.99]]}) == {"1": [[356, 3.99]]}
    assert [round(H.per_stuk(3, c), 2) for c in ("", "1+1", "2+1", "2e", "p20", "f2.5", "v5", "n3:6.00", "raar")] == [3, 1.5, 2, 2.25, 2.4, 2.5, 2.5, 2, 3]


def test_slot(monkeypatch):
    import pytest
    from scraper import historie as H, slot as S
    d = {"p": {"1": [[356, 2.0]]}, "a": {"1": [[357, 358, "1+1", 2.0]]}}
    monkeypatch.delenv("HISTORIE_SLEUTEL", raising=False)
    assert S.dicht(d) == d and S.los(d) == d and S.los(None) is None      # zonder wachtwoord verandert er niets
    monkeypatch.setenv("HISTORIE_SLEUTEL", "kort")
    assert S.dicht(d) == d and S.te_kort()
    monkeypatch.setenv("HISTORIE_SLEUTEL", " een-lang-geheim-wachtwoord\n")   # een spatie te veel bij het plakken geeft niets
    x = S.dicht(d)
    assert set(x) == {"slot", "x"} and "356" not in json.dumps(x)[:40] and json.loads(json.dumps(x)) == x and S.los(x) == d and S.dicht(d) != x
    monkeypatch.setenv("HISTORIE_SLEUTEL", "een-ander-wachtwoord")
    with pytest.raises(S.OpSlot):
        S.los(x)
    # fout of geen wachtwoord: dan blijven we van de bestanden af
    for w in ("een-ander-wachtwoord", ""):
        monkeypatch.setenv("HISTORIE_SLEUTEL", w)
        bak = {"historie/dirk.json": x}
        with pytest.raises(S.OpSlot):
            H.bijwerken([{"id": "dirk", "n": "Dirk"}], [_rij(0, "Uien", 1.5, "", "1")], lambda s, r: r[4], lambda f: S.los(bak.get(f)), bak.__setitem__, {"dirk"}, date(2027, 1, 3))
        assert bak == {"historie/dirk.json": x}


def test_ophalen_stopt_als_de_site_niet_antwoordt(monkeypatch, tmp_path):
    """Bij het publiceren van de app mogen we nooit gegevens kwijtraken."""
    from scraper import ophalen as O
    site = {"prijzen/index.json": {"stores": [{"id": "dirk", "f": ["prijzen/dirk-1.json"]}]}, "prijzen/dirk-1.json": [[0, "Melk", 1]], "historie/dirk.json": {"p": {}}, "status.json": {"a": 1}}
    stuk = set()
    def get(base, name):
        if name in stuk:
            O.onzeker.add(name)
            return None
        return json.dumps(site[name]).encode() if name in site else None
    monkeypatch.setattr(O, "get", get)
    monkeypatch.setattr(O, "SITE", str(tmp_path / "goed"))
    O.onzeker.clear()
    assert O.main() == 0 and (tmp_path / "goed" / "historie" / "dirk.json").exists() and (tmp_path / "goed" / "prijzen" / "dirk-1.json").exists()
    stuk.add("historie/dirk.json")
    monkeypatch.setattr(O, "SITE", str(tmp_path / "fout"))
    assert O.main() == 1
    O.onzeker.clear()


def test_mail_over_het_assortiment(monkeypatch, tmp_path):
    from scraper import controle
    dag, nu = 86400, 1000 * 86400
    (tmp_path / "catalogus").mkdir()
    def zet(naam, n, dagen, **k):
        d = {"items": {str(i): {"t": nu - dagen * dag} for i in range(n)}, "note": "x", "date": "vandaag", **k}
        (tmp_path / "catalogus" / f"{naam}.json").write_text(json.dumps(d))
        return d
    oud = {"catalogus/a.json": zet("a", 200, 0), "catalogus/b.json": zet("b", 200, 0, kwaliteit={"volledig": True}), "catalogus/c.json": zet("c", 200, 0), "catalogus/d.json": {"items": {}}}
    monkeypatch.setattr(controle, "SITE", str(tmp_path))
    monkeypatch.setattr(controle, "previous", lambda n, **k: oud.get(n))
    zet("d", 0, 0)
    assert controle.problems_catalogus(nu) == []
    zet("a", 100, 0), zet("b", 200, 0, kwaliteit={"volledig": False}), zet("c", 200, 3.2, note="gestopt: status 403")
    r = " | ".join(controle.problems_catalogus(nu))
    assert "a: aantal producten gedaald van 200 naar 100" in r and "b: niet meer compleet" in r and "c: al 3 dagen niet gelezen (gestopt: status 403)" in r
    zet("a", 200, 0, proef={"d": "vandaag", "goed": 10, "fout": 4, "vb": [["Melk", 1.0, 1.2]]}), zet("b", 200, 0, kwaliteit={"volledig": True}), zet("c", 200, 4.5)
    assert controle.problems_catalogus(nu) == ["a: 4 van de 14 nagekeken prijzen klopten niet (Melk: wij 1.00, winkel 1.20)"]


def test_barcode_en_inhoud():
    from scraper.common import barcode, geldige_ean, maat_uit_naam
    assert barcode("17012024_1705457125984_1705457129528_437945_FLS_08710716030254_1.png") == "8710716030254"
    assert barcode("17082026_1786973808361_1786973816582_2333577000000_1.png") == "" and barcode("151912PAK-1692280406025.png") == ""
    assert barcode("1691596489035_1.png") == "" and geldige_ean("1691596489035") == ""   # het controlecijfer klopt, maar het is een tijdstempel
    assert barcode("17082026_00000080938385_1.png") == "80938385" and geldige_ean("80938385") == "80938385"   # een korte code met nullen ervoor
    assert geldige_ean("041500888125") == "0041500888125" and geldige_ean("8710398502507") == ""
    assert maat_uit_naam("Zaanse Mayonaise 750 ml") == "750 ml" and maat_uit_naam("Fanta 24 x 330 ml") == "24 x 330 ml"
    assert maat_uit_naam("Campina melk 1,5 L") == "1,5 liter" and maat_uit_naam("Maat 5 luiers") == ""


def _action(*ps, totaal=57):
    """Een pagina van Action: de gegevens staan in stukjes tekst in de broncode."""
    t = '7:["$","div",null,{"data-testid":"product-grid-number-of-items","children":[%d," ","resultaten"]}]' % totaal
    for nr, naam, maat, nu, oud, week, foto in ps:
        t += '["$","$L87",null,' + json.dumps({"product": {
            "id": nr, "code": nr, "href": f"https://{'shop' if nr == '9' else 'www'}.action.com/nl-nl/p/{nr}/x/", "title": naam, "description": maat, "image": "https://asset.action.com/image/upload/" + foto,
            "price": {"current": {"amount": nu}, "original": {"amount": oud} if oud else None},
            "stickers": [{"code": "IS_DEAL", "value": "Weekactie", "subValue": week}] if week else []}}, separators=(",", ":")) + "]"
    helft = len(t) // 2
    return "<html>" + "".join(f"<script>self.__next_f.push([1,{json.dumps(x)}])</script>" for x in (t[:helft], t[helft:])) + "</html>"


def test_action():
    from scraper.lezers import action
    h = _action(("1", "Kaneelkoekjes", "150 gram", 0.99, 1.19, "23-12 t/m 29-12", "1_4006894222500-111_01_wzcx2m"), ("2", "Red Bull", "2 x 250 ml", 2.79, 0, "", "29704976"),
                ("3", "Toiletpapier", "10 rollen | 220 vel | 3-laags", 2.85, 0, "", "3_7322542698519-111"), ("4", "Hersluitbare zakken", "1 liter | 20 stuks", 0.99, 0, "", "4"),
                ("5", "Smarties", "4-pack | diverse varianten", 1.69, 0, "", "5"), ("9", "Krabpaal uit de webshop", "", 39.95, 0, "", "9"))
    p = action(h, "https://www.action.com/nl-nl/c/eten--drinken/drinken/?page=2")
    assert (p.totaal, p.paginas, p.gezien) == (57, 3, 6)
    assert [(x["n"], x["p"], x["now"], x["tm"], x["z"], x["e"], x["c"]) for x in p.items] == [
        ("Kaneelkoekjes", 1.19, 0.99, "t/m 29 dec", "150 g", "4006894222500", "d"), ("Red Bull", 2.79, 0, "", "2 x 250 ml", "", "d"),
        ("Toiletpapier", 2.85, 0, "", "10 rollen", "", "d"), ("Hersluitbare zakken", 0.99, 0, "", "20 stuks", "", "d"), ("Smarties", 1.69, 0, "", "4 stuks", "", "d")]
    assert p.items[0]["i"] == "https://asset.action.com/image/upload/t_digital_product_image/w_256/1_4006894222500-111_01_wzcx2m.webp"
    assert action("<html>storing</html>") is None and action(_action(totaal=0)).items == []


def _gall(*ps):
    uit = "<a href='/acties/wijn/'>x</a> <a href=\"/acties/glaswerk/\">x</a> <a href=\"/acties/?start=24\">volgende</a>"
    for nr, naam, prijs, korting, maat, soort, badge in ps:
        d = json.dumps({"name": naam, "id": nr, "price": prijs, "discount": korting, "variant": maat, "category": soort}).replace('"', "&quot;")
        uit += (f'<li class="product-grid__product " itemprop="x"><div class="ptile" data-product="{d}"><a class="ptile_link" href="/x-{nr}.html"><img src="https://static.gall.nl/images/{nr}_200.png?rev=1.1">'
                f'<span class="price-value" data-decimals="99"> 18.</span><s>24.99</s><h2>{naam}</h2><div class="ptile_badges"><span>{badge}</span></div></a></div></li>')
    return uit


def test_gall():
    """De centen staan daar los van de euro's: 18,99 werd 18,00."""
    from scraper.common import Blocked
    from scraper.stores import gall
    h = _gall(("1", "Limoncello", 24.99, 6, "70CL", "Likeuren", "Kersttip!"), ("2", "Bier Blik", 26.6, 6.65, "4X6X33CL", "Bier/Pils", ""), ("3", "Alleen voor leden", 7.29, 0, "75CL", "Wijn", "NIEUW"),
              ("4", "Gin Tonic", 2.19, 0, "25CL", "Mixen", "2e halve prijs"), ("5", "Wijnglas", 9.99, 3, "", "Glaswerk", ""))
    gezien = []

    def haal(url):
        gezien.append(url)
        if len(gezien) == 3:
            raise Blocked("403")
        return h if len(gezien) == 1 else _gall(("6", "Rode wijn", 9.99, 2, "75CL", "Wijn/Rode wijn", ""), ("1", "Limoncello", 24.99, 6, "70CL", "Likeuren", ""))
    r = gall(haal)
    assert gezien == ["https://www.gall.nl/acties/", "https://www.gall.nl/acties/wijn/"]
    assert [(x["title"], x["was"], x["code"], x["text"], x["size"], x["afd"]) for x in r] == [
        ("Limoncello", 24.99, "f18.99", "Nu € 18,99", "70 cl", "a"), ("Bier Blik", 26.6, "f19.95", "Nu € 19,95", "24 x 33 cl", "a"),
        ("Gin Tonic", 2.19, "2e", "2e halve prijs", "25 cl", "a"), ("Rode wijn", 9.99, "f7.99", "Nu € 7,99", "75 cl", "a")]
    stores, rows, afd = [], [], {}
    R.merge(stores, rows, {"gall": r}, afd)
    assert stores[0]["u"] == "https://www.gall.nl/" and [afd[id(x)] for x in rows] == ["a"] * 4 and rows[0][2] == 24.99


def test_halve_prijs_op_kaartje():
    """Staan de centen niet in de tekst, dan verzinnen we ze niet."""
    assert parse_card("Limoncello | 18. | Normaal | 24.99") == ("Limoncello", "", "", 24.99, 0.0)
    assert parse_card("Limoncello | 18. | 24.99") is None


def test_barcode_bij_actie():
    from scraper.common import promo
    stores, rows, afd = [{"id": "dirk", "n": "Dirk", "u": ""}], [[0, "Cola", 2.0, "1 l", "x/5", 0, 2.0, "l", "", "", "", "", ""]], {}
    R.merge(stores, rows, {"dirk": [promo("dirk", "Cola", "1+1", "1+1 gratis", key="5", was=2.0, ean="5449000000996", vast=True), promo("dirk", "Nieuw", "p25", "25% korting", was=1.0, ean="8710400000990", afd="z")]}, afd)
    assert rows[0][12] == "5449000000996" and rows[0][8] == "1+1" and rows[1][12] == "8710400000990" and afd == {id(rows[1]): "z"}


def test_action_in_de_ochtendrun(monkeypatch, tmp_path):
    """Heeft deze run Action net zelf gelezen, dan gebruiken we dat bestand en niet dat van gisteren."""
    import time as _t
    monkeypatch.setattr(R, "OUT", str(tmp_path))
    monkeypatch.setattr(R, "CAT_STORES", ["action"])
    it = lambda p, uren: {"items": {"1": {"k": "1", "n": "Koekjes", "p": p, "u": "https://www.action.com/nl-nl/p/1/x/", "t": _t.time() - uren * 3600, "c": "s"}}, "kwaliteit": {"volledig": True}}
    monkeypatch.setattr(R, "previous", lambda naam, streng=False: it(1.0, 24))
    (tmp_path / "catalogus").mkdir()
    (tmp_path / "catalogus" / "action.json").write_text(json.dumps(it(2.0, 0)))
    assert R.laad_catalogi({"action"})["action"]["items"][0]["p"] == 2.0
    cat = R.laad_catalogi()
    assert cat["action"]["items"][0]["p"] == 1.0 and R.vers(cat, "action")
    stores, rows, status = [], [], {}
    R.add_catalogus(stores, rows, status, {}, cat)
    assert stores == [{"id": "action", "n": "Action", "u": "https://www.action.com/nl-nl/p/"}] and rows[0][2] == 1.0


def test_vasthouden(monkeypatch):
    """Is Aldi een keer niet te lezen, dan verdwijnt hij niet van de site."""
    vandaag = date(2027, 1, 14)
    dag = lambda n: (vandaag - timedelta(days=n)).isoformat()
    oud = [[0, "Kiwi", 0.59, "1 stuk", "kiwi-1.html", 0, 0, "", "f0.39", "Nu € 0,39", "t/m 17 jan"], [0, "Melk", 1.09, "1 l", "melk-2.html", 0, 1.09, "l", "", "", "", "", "", "", "z"],
           [0, "Chips", 1.5, "", "chips-3.html", 0, 0, "", "f1.00", "Nu € 1,00", "t/m 12 jan", "", "", "", "S"], [0, "Koek", 2.0, "", "koek-4.html", 0, 0, "", "f1.50", "Nu € 1,50", "", "", "", "", "e"]]
    oud += [[0, f"Product {i}", 1.0, "", f"p-{i}.html"] for i in range(30)]

    def proef(dagen, gelezen):
        bestanden = {"prijzen/index.json": {"date": dag(dagen), "stores": [{"id": "aldi", "n": "Aldi", "u": "https://www.aldi.nl/product/", "c": 34, "f": ["prijzen/aldi-1.json"]},
                                                                     {"id": "jumbo", "n": "Jumbo", "u": "", "c": 900, "f": ["prijzen/jumbo-1.json"]}]}, "prijzen/aldi-1.json": oud}
        monkeypatch.setattr(R, "previous", lambda naam, streng=False: bestanden.get(naam))
        stores, afd, status = [{"id": "ah", "n": "AH", "u": ""}], {}, {}
        rows = [[0, "Cola", 1.0, "", "x", 0, 0, "", "", "", "", "", ""]]
        if gelezen:
            stores.append({"id": "aldi", "n": "Aldi", "u": "https://www.aldi.nl/product/"})
            rows += [[1, f"Nieuw {i}", 1.0, "", f"https://www.aldi.nl/product/n-{i}.html", 0, 0, "", "", "", "", "", ""] for i in range(gelezen)]
        return R.vasthouden(stores, rows, afd, status, vandaag), stores, rows, afd, status

    uit, stores, rows, afd, status = proef(1, 0)
    assert uit == {"aldi": dag(1)} and stores[1]["id"] == "aldi" and len(rows) == 35 and all(len(r) == 13 for r in rows)
    assert [r[8] for r in rows[1:5]] == ["f0.39", "", "", "f1.50"]   # de chips-actie liep tot 12 januari
    assert rows[1][4] == "https://www.aldi.nl/product/kiwi-1.html" and [afd.get(id(r)) for r in rows[1:5]] == [None, "z", None, "E"]
    assert "blijven staan" in status["aldi"] and "dagen niet gelezen" not in status["aldi"]
    uit, _, rows, _, status = proef(4, 3)   # drie producten gelezen is ook niet goed; na vier dagen weten we niet of de actie zonder einddatum nog loopt
    assert uit == {"aldi": dag(4)} and len(rows) == 35 and [r[8] for r in rows[1:5]] == ["f0.39", "", "", ""] and "al 4 dagen niet gelezen" in status["aldi"]
    assert proef(1, 30)[0] == {} and proef(9, 0)[0] == {}   # genoeg gelezen, of te lang geleden


def _aldi(naam, nr, nu, was="", label="", voor=""):
    """Een kaartje van Aldi. voor = wat de browser voor de namen zet ('product-tile-grid-product-tile-9-')."""
    return (f'<div class="product-tile" data-testid="x"><h2 class="heading product-tile__content__upper__product-name" data-testid="{voor}product-name">{naam}</h2>'
            + (f'<div class="tag__promo"><span class="tag__label label" title="{label}" data-testid="{voor}tag-promo-label">{label}</span></div>' if label else "")
            + f'<span class="tag__label tag__label--price" data-testid="{voor}tag-current-price-amount">{nu}</span>'
            + (f'<div class="tag__cross-price"><span class="tag__label strike-price"><span>{was}</span></span></div>' if was else "")
            + f'<span class="tag__marker tag__marker--salesunit">10 stuks</span><a href="https://www.aldi.nl/product/x-{nr}.html">x</a></div>')


def test_aldi_label_in_de_browser():
    """'2 VOOR 3.00' werd één zak van 3,70 voor 3,00, omdat het label in de browser anders heet."""
    from scraper.catalog import parse_aldi_tiles
    for voor in ("", "product-tile-grid-product-tile-9-"):
        it = parse_aldi_tiles(_aldi("Schnittbroodjes", "1221046", "3.00", "3.70", "2 VOOR", voor))[0]
        assert (it["price"], it["code"], it["text"], it["was"]) == (1.85, "n2:3.00", "2 voor 3,00", 0.0), voor


def test_aldi_folder_lukt_niet_meteen(monkeypatch):
    from scraper import catalog as A
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr(A, "allowed", lambda u: True)
    vol = "<h2>Weekacties</h2>" + _aldi("Kaas", "1200001", "1.49", "1.73", "-13%")

    class Tab:
        def __init__(self, *beurten):
            self.beurten, self.nu, self.keer = list(beurten), "", 0

        def goto(self, url, **k):
            self.keer += 1
            b = self.beurten.pop(0)
            if isinstance(b, Exception):
                raise b
            self.nu = b[1]
            return type("R", (), {"status": b[0], "ok": b[0] < 400})()

        def wait_for_timeout(self, ms):
            pass

        def content(self):
            return self.nu

    t = Tab((200, vol))
    uit, reden = A._folder(t)
    assert [x["name"] for x, _ in uit] == ["Kaas"] and reden == "" and t.keer == 1
    uit, reden = A._folder(Tab(Exception("net::ERR_TIMED_OUT\nlang verhaal"), (503, ""), (200, vol)))
    assert len(uit) == 1 and reden == ""
    assert A._folder(Tab((200, "leeg"), (200, "leeg"), (200, "leeg"))) == ([], "geen aanbiedingen op de pagina gevonden")
    t = Tab((403, ""))
    uit, reden = A._folder(t)
    assert uit == [] and "403" in reden and t.keer == 1   # een weigering proberen we niet nog eens


def test_rommel_eruit():
    stores = [{"id": "lidl"}, {"id": "dirk"}]
    rij = lambda si, naam, prijs: [si, naam, prijs, "", "x", 0, 0, "", "", "", "", "", ""]
    rows = [rij(0, "Mars display", 1.0), rij(0, "Test artikel BP", 0.01), rij(0, "Statiegeld Gerardus FL", 0.1), rij(0, "Pils losse fles", 0.32), rij(0, "11.12.2026", 1.0), rij(0, "Vanillesuiker 8 g", 0.19),
            rij(1, "Fruittella dummy", 1.0), rij(1, "Pritt poster buddies", 3.0), rij(1, "Stickerjacht", 0.01)]
    R.netjes(rows, stores)
    assert [r[1] for r in rows] == ["Pils losse fles", "Vanillesuiker 8 g", "Fruittella dummy", "Pritt poster buddies"]
    assert rows[1][3] == "8 g"


def test_action_zonder_productpaginas():
    from scraper import catalogus as C
    assert C.STORES["action"]["proef"] is False and all(c.get("proef", True) for n, c in C.STORES.items() if n != "action")


# ---------------- zelfde product bij meer winkels ----------------
def _groepen(*regels):
    """regels: 'winkel | naam | maat | prijs [| barcode]' -> welke regels samen één product zijn, bijvoorbeeld [{0, 1, 2}, {3, 4}]"""
    p = []
    for x in regels:
        w, naam, maat, prijs, *ean = [d.strip() for d in x.split("|")]
        p.append((w, naam, maat, float(prijs), ean[0] if ean else ""))
    uit = zelfde.zelfde(p, merken="unox calve heineken snickers milner dalphin gordons liefmans pepsi healthy knorr honig smaakt grolsch olvarit gwoon axe bonduelle lipton kleenex zwitsal lays amstel robijn bio+ o.b. dove aperol ariel nestle sisi verkade skittles".split())
    per = {}
    for i, g in uit.items():
        per.setdefault(g, set()).add(i)
    return sorted(per.values(), key=min)


def test_zelfde_product_andere_schrijfwijze():
    assert _groepen("dirk | Unox Knaks mager | 400 g | 2.89", "jumbo | Unox Magere Knaks 400 g | 400 g | 2.99", "spar | Unox magere knaks | 400 Gram | 3.39", "plus | Unox Magere party knaks 34st | Per 400 g | 2.99") == [{0, 1, 2}]
    assert _groepen("dirk | Healthy People Blauwe bosbes - framboos | 1 liter | 2.99", "plus | Healthy People Blauwe bosbes-framboos sap | Per 1000 ml | 3.29") == [{0, 1}]
    # maatjes, kruiden en vulwoorden
    assert _groepen("ah | Honig Kruidenmix voor bami speciaal | 37 g | 1.89", "plus | Honig Mix voor bami speciaal | Per 37 g | 1.89", "dirk | Honig Bami speciaal | 37 g | 1.85") == [{0, 1, 2}]
    assert _groepen("ah | Knorr Champignon roomsaus | 300 ml | 2.99", "dekamarkt | Knorr Champignonroomsaus | 300 ml | 2.99", "vomar | Knorr Tomaten roomsaus | 300 ml | 2.99") == [{0, 1}]
    assert _groepen("jumbo | Olvarit 12+ Maanden Spinazie Kip 250 g | 250 g | 1.79", "plus | Olvarit 12+mnd Spinazie Kip | Per 250 g | 1.85", "ah | Olvarit Spinazie kip 8m+ | 250 g | 1.75") == [{0, 1}]
    assert _groepen("ah | Dove Men+care clean comfort douchegel | 250 ml | 3.29", "dirk | Dove Douchegel men care clean comfort | 250 ml | 2.99") == [{0, 1}]
    assert _groepen("ah | o.b. ProComfort tampons super plus | 16 stuks | 3.19", "dekamarkt | O.B. Tampons pro comfort super plus | 16 stuks | 3.15", "poiesz | O.B. Tampons pro comfort super+ | 16 Stuks | 3.99") == [{0, 1, 2}]
    # in een andere volgorde komt er hetzelfde uit, met hetzelfde nummer
    p = [("dirk", "Unox Knaks mager", "400 g", 2.89, ""), ("jumbo", "Unox Magere Knaks 400 g", "400 g", 2.99, ""), ("spar", "Unox magere knaks", "400 Gram", 3.39, "")]
    a, b = zelfde.zelfde(p, merken={"unox"}), zelfde.zelfde(p[::-1], merken={"unox"})
    assert len(set(a.values()) | set(b.values())) == 1 and re.fullmatch(r"[0-9a-z]{6}", a[0])


def test_bijna_hetzelfde_is_niet_hetzelfde():
    for a, b in (("ah | Snickers ijs 5-pack | 5 stuks | 4.49", "spar | Snickers 5-pack | 5 stuks | 3.19"),
                 ("ah | Gordon's Pink gin 0% | 0,7 l | 18.49", "plus | Gordon's Pink gin | Per 700 ml | 20.59"),
                 ("spar | Liefmans fruitbier 0.0% | 250 ml | 1.69", "dirk | Liefmans Fruitbier | 250 ml | 1.75"),
                 ("plus | Dalphin Mineraalwater met koolzuur | Per 9000 ml | 1.65", "hoogvliet | Dalphin Mineraalwater koolzuurvrij | 9 liter | 1.59"),
                 ("ah | Healthy People Appel | 1 l | 2.99", "jumbo | Healthy People Sinaasappel 1 L | 1 L | 2.99"),
                 ("ah | Smaakt Amandelen ongezoet | 200 g | 2.99", "jumbo | Smaakt Amandelen ongezouten | 200 g | 2.99"),
                 ("dirk | G'woon Hondenvoer pate kip | 300 g | 0.85", "vomar | G'woon Kattenvoer Pate Kip | 300 gram | 0.79"),
                 ("dirk | AXE Deospray dark temptation | 150 ml | 5.89", "jumbo | AXE Anti-Transpirant Spray Dark Temptation 150 ml | 150 ml | 7.49"),
                 ("hoogvliet | Zwitsal Billendoekjes Sensitive | 57 stuks | 3.42", "ah | Zwitsal Sensitive billendoekjes 2-pack | 2 x 57 stuks | 6.29"),
                 ("hoogvliet | Bio+ Biologische appel | 1 kilo | 3.98", "spar | Bio+ Bio appelsap | 1 Liter | 2.99"),
                 ("dirk | O.B. Tampons pro comfort super | 16 Stuks | 2.99", "poiesz | O.B. Tampons pro comfort super+ | 16 Stuks | 3.49"),
                 ("spar | Aperol | 200 Milliliter | 3.69", "lidl | Aperol | 0.2 L | 11.99"),
                 ("ah | AH Halfvolle melk | 1 l | 0.99", "jumbo | Jumbo Halfvolle Melk 1 L | 1 L | 0.99"),
                 ("ah | Komkommer | per stuk | 0.89", "jumbo | Komkommer | per stuk | 0.99"),
                 ("ah | Lay's Naturel of paprika | 225 g | 2.09", "jumbo | Lay's Naturel 225 g | 225 g | 2.09")):
        assert _groepen(a, b) == [], (a, b)


def test_fles_of_multipack():
    # 1 liter en 4 x 250 ml zijn even veel, maar niet hetzelfde. Plus zegt het niet: dan kijken we naar de prijs.
    assert _groepen("jumbo | Pepsi Zero Sugar 1 L | 1 liter | 2.39", "dirk | Pepsi Zero 4x25 cl | 1 liter | 3.45", "plus | Pepsi Zero sugar | Per 1000 ml | 2.45", "spar | Pepsi zero | 1 Liter | 3.59",
                    "vomar | Pepsi Zero 4x250ml Blik | 1000 ml | 3.39") == [{0, 2}, {1, 3, 4}]
    assert _groepen("ah | Heineken Pilsener | 6 x 0,33 l | 6.65", "dirk | Heineken Pilsener 6x33 cl | 1,98 liter | 5.99", "plus | Heineken Premium pilsener bier blik | Per 1980 ml | 6.65", "plus | Heineken Premium pilsener coolcan blik | Per 1980 ml | 8.99",
                    "jumbo | Heineken Premium Pilsener 0.0 Bier Blik 6 x 330ml | 6 x 330 ml | 6.19", "vomar | Heineken 0% 6x330ml Blik | 1980 ml | 5.59") == [{0, 1, 2}, {4, 5}]
    assert zelfde.inhoud("Vivera Kaasschnitzel 2 Stuks 150 g", "150 g") == ("g", 150, 1)   # samen 150 gram, niet twee keer
    assert zelfde.inhoud("Lipton Ice Tea Green 4 x 250 ml", "250 ml") == ("l", 1000, 4)
    assert zelfde.inhoud("Spa Intense 6x500ml", "3 liter") == ("l", 3000, 6)
    assert zelfde.inhoud("Fanta Cassis 4- pack", "1 liter") == ("l", 1000, 4)
    assert zelfde.inhoud("Rio Mare Tonijnmoot 2-pack", "240 g") == ("g", 240, 2)
    assert zelfde.inhoud("Swirl Pedaalemmerzakken", "2 x 20 stuks") == ("st", 40, 1)
    assert zelfde.inhoud("Komkommer", "per stuk") is None
    assert zelfde.inhoud("Grolsch Radler Blik 4 x 6 x 330ML", "6 x 330 ml") == ("l", 7920, 24)
    assert zelfde.inhoud("Heineken Pilsener Blik 7+1 x 330ml", "330 ml") == ("l", 2640, 8)
    assert zelfde.inhoud("Pampers maat 4+ 20 stuks", "") == ("st", 20, 1)


def test_een_winkel_verkoopt_ze_allebei():
    # Dekamarkt heeft gewone pindakaas én 100% pindakaas: dan is dat verschil dus belangrijk
    assert _groepen("dekamarkt | Calvé Pindakaas | 350 g | 3.29", "dekamarkt | Calvé 100% pindakaas | 350 g | 4.45", "dirk | Calvé Pindakaas | 350 g | 3.29", "plus | Calvé 100% pindakaas | Per 350 g | 4.49", "lidl | Calvé pindakaas | 350 g | 1.99") == [{0, 2, 4}, {1, 3}]
    # "Milner belegen" kan 30+ én 35+ zijn: dan gokken we niet
    assert _groepen("ah | Milner Belegen 30+ plakken | 150 g | 3.29", "dirk | Milner Belegen 35+ plakken | 150 g | 2.99", "hoogvliet | Milner Belegen Plakken | 150 gram | 2.99", "jumbo | Milner Belegen 35+ plakken 150 g | 150 g | 3.09") == [{1, 3}]
    # Bij Bonduelle zijn 'extra fijn' en gewoon twee producten
    assert _groepen("ah | Bonduelle Tuinboontjes extra fijn | 265 g | 1.39", "ah | Bonduelle Tuinboontjes | 265 g | 1.29", "dirk | Bonduelle Tuinboontjes extra fijn | 265 g | 1.35") == [{0, 2}]


def test_barcode_beslist():
    a, b, c = "8712100000010", "8712100000027", "5000112546415"
    # zelfde barcode, heel andere naam
    assert _groepen(f"jumbo | Grolsch Premium Pilsner Beugel 45 cl | 450 ml | 1.39 | {a}", f"action | Grolsch beugelfles | 45 cl | 1.19 | {a}") == [{0, 1}]
    # andere barcode: dan is 'bijna gelijk' niet genoeg
    assert _groepen(f"jumbo | Robijn Wasmiddel Color | 1 l | 7.49 | {a}", f"action | Robijn Color original | 1 l | 6.99 | {b}") == []
    assert _groepen("jumbo | Robijn Wasmiddel Color | 1 l | 7.49", "action | Robijn Color original | 1 l | 6.99") == [{0, 1}]
    # een merk dat we niet kennen, maar wel dezelfde code
    assert _groepen(f"jumbo | Onbekendmerk Zeep | 100 g | 1.49 | {c}", f"action | Zeep van Onbekendmerk | 100 g | 0.99 | {c}") == [{0, 1}]


def test_veel_barcodes_maken_de_herkenning_niet_slechter():
    a, b, c, d = "8710412042599", "8710412042575", "8710398502292", "4009900482967"
    # Jumbo verkoopt twee soorten met elk een eigen barcode. De andere winkels horen nog steeds bij de goede soort.
    assert _groepen("ah | Verkade Nobo sprits melkchocolade | 150 g | 2.35", f"jumbo | Verkade Nobo Sprits melkchocolade koekjes 150 g | 150 g | 2.35 | {a}", "ah | Verkade Nobo sprits naturel | 150 g | 1.79",
                    f"jumbo | Verkade Nobo Sprits Naturel koekjes 150 g | 150 g | 1.89 | {b}", "dirk | Verkade Nobo sprits naturel | 150 g | 1.84") == [{0, 1}, {2, 3, 4}]
    # Action noemt de smaak niet. Door de barcode weten we het toch, en dan horen de twee groepen bij elkaar.
    assert _groepen("ah | Lay's Mama mia's cheese & paprika | 125 g | 2.49", f"jumbo | Lay's Mama Mia's Paprika Kaas Chips 125 gr | 125 Gram | 2.49 | {c}", f"action | Lay's Mama Mia's | 125 g | 1.49 | {c}",
                    "dirk | Lay's Mama mia's | 125 g | 2.34") == [{0, 1, 2, 3}]
    # Jumbo heeft een lange naam; Action heeft dezelfde barcode en heet bijna net als bij Dirk
    assert _groepen(f"jumbo | Skittles Taste the Rainbow Fruits 152 g | 152 g | 2.49 | {d}", f"action | Skittles Fruits | 152 g | 1.55 | {d}", "dirk | Skittles Fruits | 152 g | 2.39") == [{0, 1, 2}]


def test_mail_als_herkenning_of_barcodes_inzakken():
    from scraper import controle
    st = lambda a, b: {"stores": {"zelfde product": f"{a} producten herkend bij meer winkels", "barcodes": f"{b} verschillende, bij 9 producten"}}
    assert controle.problems_prices(st(13900, 16100), st(13979, 16415)) == []
    assert controle.problems_prices(st(13900, 300), st(13979, 16415)) == ["barcodes: nog maar 300 barcodes bekend (eerst 16415)"]
    assert len(controle.problems_prices(st(5000, 300), st(13979, 16415))) == 2 and controle.problems_prices(st(5000, 300), {}) == []


def test_barcodes_voor_de_scanner(tmp_path):
    from scraper import ophalen as O
    stores = [{"id": "dirk", "n": "Dirk", "u": ""}, {"id": "jumbo", "n": "Jumbo", "u": "https://www.jumbo.com/producten/"}, {"id": "lidl", "n": "Lidl", "u": ""}, {"id": "aldi", "n": "Aldi", "u": ""}]
    foto = "https://www.jumbo.com/dam-images/fit-in/360x360/Products/17082026_1786973808361_1786973816582_08710398502506_1.png"
    rows = [[0, "Unox Knaks mager", 2.19, "400 g", "a", 0, 0, "", "1+1", "1+1 gratis", "", "", ""], [1, "Unox Magere Knaks 400 g", 2.49, "400 g", "https://www.jumbo.com/producten/b", 0, 0, "", "", "", "", foto, ""],
            [1, "Jumbo Zeep 1 L", 1.5, "1 L", "https://www.jumbo.com/producten/c", 0, 0, "", "", "", "", "https://x/1691596489035_1.png", ""],
            [2, "Hagelslag", 1.09, "400 g", "d", 0, 0, "", "", "", "", "", "20304058"], [3, "Hagel", 1.05, "400 g", "e", 0, 0, "", "", "", "", "", "20304058"]]
    rows += [[k, f"Unox Product{n} smaak{n}", 2, "300 g", f"x{k}{n}", 0, 0, "", "", "", "", "", ""] for k in range(3) for n in range(4)]
    assert R.barcodes_erbij(rows) == "2 verschillende, bij 3 producten" and rows[1][12] == "8710398502506" and rows[2][12] == ""
    zelfde.zet(stores, rows)
    assert rows[0][15] and rows[0][15] == rows[1][15]
    assert rows[3][15] == rows[4][15] == ""   # codes van 8 cijfers die met een 2 beginnen maakt elke winkel zelf
    R.write_split(stores, rows, "2026-12-24", str(tmp_path))
    idx = json.loads((tmp_path / "prijzen" / "index.json").read_text())
    assert idx["codes"] == 2 and sorted(x.name for x in (tmp_path / "prijzen" / "codes").iterdir()) == ["05.json", "50.json"]
    d = json.loads((tmp_path / "prijzen" / "codes" / "50.json").read_text())
    assert d == {"8710398502506": [rows[0][15], "Unox Knaks mager", "400 g", foto, {"dirk": [2.19, "1+1"], "jumbo": [2.49]}]}
    # zonder barcodes komt die map er niet, en de app blijft dan gewoon werken
    R.write_split(stores, [r[:12] + [""] + r[13:] for r in rows], "2026-12-24", str(tmp_path / "leeg"))
    assert json.loads((tmp_path / "leeg" / "prijzen" / "index.json").read_text())["codes"] == 0 and not (tmp_path / "leeg" / "prijzen" / "codes").exists()
    # Zetten we alleen een nieuwe versie van de app online, dan gaan deze bestanden mee
    oud, O.SITE = O.SITE, str(tmp_path / "nieuw")
    get, O.get = O.get, lambda base, naam: (tmp_path / naam).read_bytes() if (tmp_path / naam).exists() else None
    try:
        assert O.prijzen() and json.loads((tmp_path / "nieuw" / "prijzen" / "codes" / "50.json").read_text()) == d
    finally:
        O.SITE, O.get = oud, get


def test_nummer_in_de_rij():
    stores = [{"id": "dirk"}, {"id": "jumbo"}, {"id": "spar"}]
    rows = [[0, "Unox Knaks mager", 2.89, "400 g", "a", 0, 0, "", "", "", "", "", ""],
            [1, "Unox Magere Knaks 400 g", 1.50, "400 g", "b", 2.99, 0, "", "p50", "50% korting", "2026-12-29", "", "", "", "v"],   # halve prijs: de gewone prijs telt
            [2, "Unox magere knaks", 3.39, "400 Gram", "c", 0, 0, "", "", "", "", "", "", 1, "v"],
            [2, "Losse komkommer", 0.99, "per stuk", "d", 0, 0, "", "", "", "", "", ""]] + [[k, f"Unox Product{n} smaak{n}", 2, "300 g", f"x{k}{n}", 0, 0, "", "", "", "", "", ""] for k in range(3) for n in range(4)]
    oud = [list(r) for r in rows]
    regel = zelfde.zet(stores, rows)
    assert all(len(r) == 16 for r in rows) and rows[0][15] and rows[0][15] == rows[1][15] == rows[2][15] and rows[3][15] == ""
    assert all(r[:len(o)] == o for r, o in zip(rows, oud))   # verder verandert er niets
    assert regel.startswith("5 producten herkend bij meer winkels (0 bij vier of meer), samen 15 van de 16 regels")
    kort = R.compact([{"id": s["id"], "u": ""} for s in stores], rows)
    assert kort[0][15] == rows[0][15] and len(kort[3]) == 7   # lege velden achteraan gaan niet mee


def test_oude_actieprijzen_eruit():
    """Lidl had de pindakaas weken geleden voor 1,99. Dat willen we niemand meer als goedkoopste laten zien."""
    def rij(w, prijs, merkje, nr="abc123"):
        return [w, "Calvé pindakaas", prijs, "350 g", "x", 0, 0, "", "", "", "", "", "", merkje, "", nr]
    oud, nu = rij(0, 1.99, 1), [rij(1, 3.49, ""), rij(2, 3.29, ""), rij(3, 3.35, 2)]
    assert zelfde.oude_acties([oud] + nu) == [oud]
    assert zelfde.oude_acties([rij(0, 1.99, "")] + nu) == []          # deze prijs is van vandaag: dan is hij echt zo goedkoop
    assert zelfde.oude_acties([rij(0, 2.79, 1)] + nu) == []           # een beetje goedkoper kan best
    assert zelfde.oude_acties([oud, nu[0], nu[2]]) == []              # maar één winkel om mee te vergelijken: te weinig
    assert zelfde.oude_acties([rij(0, 1.99, 1, "")] + nu) == []       # niet herkend, dan weten we het ook niet


def test_wasmiddel_in_wasbeurten_of_liters():
    # Albert Heijn schrijft wasbeurten, DekaMarkt liters: DekaMarkt zegt hoeveel wasbeurten er in die fles zitten
    assert _groepen("ah | Robijn Klein & krachtig color wasmiddel | 22 wasbeurten | 17.99", "dekamarkt | Robijn Vloeibaar wasmiddel k&k color 22 wasbeurten | 665 ml | 16.49", "jumbo | Robijn Klein & Krachtig Wasmiddel Color 665 ML | 665 ml | 19.59") == [{0, 1, 2}]
    # 19 en 24 wasbeurten uit dezelfde fles: oude en nieuwe versie, dat is niet hetzelfde
    assert _groepen("plus | Robijn Klein & krachtig black velvet 19sc | Per 665 ml | 11.19", "jumbo | Robijn Klein & Krachtig Wasmiddel Black Velvet 24 wasbeurten | 665 ml | 14.59") == []
    # zonder andere winkel weten we het niet
    assert _groepen("ah | Robijn Klein & krachtig color wasmiddel | 22 wasbeurten | 17.99", "jumbo | Robijn Klein & Krachtig Wasmiddel Color 665 ML | 665 ml | 19.59") == []
    # capsules: elke winkel een eigen naam. 'Pods+' is een duurdere soort dan 'pods'
    assert _groepen("ah | Ariel 3-in-1 pods color wasmiddelcapsules | 15 wasbeurten | 12.99", "dirk | Ariel All-in-1 pods color | 15 Stuks | 11.19", "vomar | Ariel pods color 15st | 15 stuks | 11.19", "vomar | Ariel pods+ color 15st | 15 stuks | 15.99",
                    "jumbo | Ariel All-in-1 Pods Wasmiddel Kleur, 15 Wasbeurten |  | 12.39") == [{0, 1, 2, 4}]
    assert _groepen("ah | Ariel 4in1 pods+ black wasmiddelcapsules | 15 wasbeurten | 15.99", "jumbo | Ariel 4in1 Pods Zwart Wasmiddel 15 Capsules |  | 15.99") == [{0, 1}]


def test_andere_schrijfwijze_van_de_maat():
    for naam, maat, uit in (("Alfa Bier", "50 Centiliter", ("l", 500, 1)), ("Dreft Citroen", "520 Mililiters", ("l", 520, 1)), ("Ariel Color", "0.9 Liters", ("l", 900, 1)), ("Ariel Waspoeder", "1.25 KGrams", ("g", 1250, 1)),
                            ("Cheetos Chips", "185 GRM", ("g", 185, 1)), ("Gourmet Kroketjes", "6 stuks, 240 g", ("g", 240, 1))):
        assert zelfde.inhoud(naam, maat) == uit
    assert _groepen("plus | Nestlé 6+ Yogolino toetje aardbei | Per 400 g | 3.29", "dirk | Nestlé Yogolino 6+ maanden aardbei | 400 g | 2.99", "vomar | Nestle 12m Yogolino Aardbei | 400 gram | 3.29") == [{0, 1}]
    assert _groepen("hoogvliet | Sisi Sinas zero | 1.5 liter | 2.44", "spar | SiSi Frisdrank orange 0% suiker | 1.5 Liter | 3.09", "dirk | Sisi Sinas | 1,5 liter | 2.29") == [{0, 1}]


def test_prijs_per_kilo_of_liter():
    for prijs, maat, uit in ((2, "500 g", (4, "kg")), (3, "6 x 0,5 l", (1, "l")), (1.98, "Per 330 ml", (6, "l")), (4, "ca. 2 kg", (2, "kg")), (1, "50 cl", (2, "l")),
                             (2.4, "6 stuks, 240 g", (10, "kg")), (3, "2 stuks, 300 ml", (10, "l")), (4.44, "185 GRM", (24, "kg")), (4.44, "185 Mililiters", (24, "l")), (9, "0.9 Liters", (10, "l")),
                             (12, "1.25 KGrams", (9.6, "kg")), (30, "6 x 2 x 500 g \u2022 Zonder doos", (5, "kg")), (1, "per stuk", (0, "")), (1, "4 pers | 40 min", (0, "")), (1, "2 x 20 stuks", (0, "")), (1, "20 cups", (0, "")), (1, "", (0, ""))):
        assert unit_price(prijs, maat) == uit, maat


def test_controle_foto_maken(monkeypatch):
    """Twee keer per dag vragen we of het herkennen van een foto het nog doet."""
    import base64
    from scraper import controle

    class Antwoord:
        def __init__(self, status, d):
            self.status_code, self.d = status, d

        def json(self):
            if self.d is None:
                raise ValueError("geen json")
            return self.d

    gezien = {}

    def nep(status, d):
        def post(url, headers=None, files=None, timeout=None):
            gezien.update(url=url, van=headers["Origin"], foto=files["foto"])
            return Antwoord(status, d)
        monkeypatch.setattr(controle.requests, "post", post)
        return controle.problems_foto()

    assert nep(200, {"merk": "", "naam": "rode appel", "soort": "appels"}) == []
    assert gezien["url"] == "https://spaarmand.nl/api/foto" and gezien["van"] == "https://spaarmand.nl"
    foto = gezien["foto"][1]
    assert foto[:3] == b"\xff\xd8\xff" and 500 < len(foto) < 6000 and gezien["foto"][2] == "image/jpeg"
    assert foto == base64.b64decode(controle.PROEFFOTO)
    assert nep(429, {"fout": "druk"}) == []                      # even druk is geen probleem
    assert "op voor vandaag" in nep(429, {"fout": "op"})[0]
    assert "de AI doet het niet (ai)" in nep(502, {"fout": "ai"})[0]
    assert "geen goed antwoord" in nep(200, None)[0]             # bijvoorbeeld de startpagina, als de functie niet online staat

    def stuk(*a, **k):
        raise controle.requests.ConnectionError("weg")
    monkeypatch.setattr(controle.requests, "post", stuk)
    assert "geen goed antwoord" in controle.problems_foto()[0]


def test_publiceren_neemt_de_functie_mee():
    """De serverdelen (functions) komen uit de kluis. Elke taak die de site online zet, moet eerst kijken of ze er zijn. Anders verdwijnen bonnen lezen en 'Maak een foto'."""
    import glob
    import os
    hier = os.path.join(os.path.dirname(__file__), "..")
    toml = open(os.path.join(hier, "wrangler.toml"), encoding="utf-8").read()
    assert 'pages_build_output_dir = "site"' in toml and 'binding = "AI"' in toml
    paden = glob.glob(os.path.join(hier, ".github", "workflows", "*.yml"))
    assert len(paden) >= 3
    for p in paden:
        s = open(p, encoding="utf-8").read()
        if "git checkout FETCH_HEAD" in s:
            assert "git checkout FETCH_HEAD -- site wrangler.toml\n" in s, p
        if "pages deploy site" in s:   # en de pagina met de prijzen van vandaag maken, anders is die weg tot de volgende keer
            assert s.index("node scraper/pagina.mjs") < s.index("pages deploy site"), p
            assert s.index("actions/kluis") < s.index("-s functions/api/$f.js") < s.index("pages deploy site"), p
    app = open(os.path.join(hier, ".github", "workflows", "app-publiceren.yml"), encoding="utf-8").read()
    assert "branches: [main]" in app   # een proeftak mag nooit op spaarmand.nl komen


def test_namen_zonder_actietekst():
    """Hoogvliet en Lidl zetten soms de prijs in de naam. Die hoort daar niet."""
    from scraper.catalogus import goede_naam, netjes, schone_naam
    for n, goed in (("Bananen voor 1.29 EUR", "Bananen"), ("Per Blik 1.79 Unox Kalfsragout", "Unox Kalfsragout"), ("3 Voor 5.00 Snack tomaten", "Snack tomaten"),
                    ("1 + 1 Gratis Robijn Quickwash spring blossom", "Robijn Quickwash spring blossom"), ("Op=Op Bolsius Theelichten 8-uur doos 30 Wit", "Bolsius Theelichten 8-uur doos 30 Wit"),
                    ("Champagne premium cuvée voor 22.99 EUR", "Champagne premium cuvée"), ("Zoete aardappels voor 2,78 EUR", "Zoete aardappels")):
        assert schone_naam(n) == (goed, 0), n
        assert goede_naam(goed), goed
    # deze namen horen zo
    for n in ("Aardappelschijfjes voor 1 persoon", "Liga Kinder Biscuits vanaf 12-36 Maanden", "Bic Tipp-Ex Mini Pocket Mouse 2+1", "Lowlander 0.00% Wit", "1 de Beste Uien", "Honig Mix voor Macaroni",
              "8.6 Extreme", "Dr Pepper blik 330 ml", "7-Up regular", "Peijnenburg ontbijtkoek dubbel lekker per stuk verpakt", "Pils 0.0% 0.33", "Sum&Sam kokosmelk 0.17"):
        assert schone_naam(n) == (n, 0), n
        assert goede_naam(n), n
    it = netjes({"n": "3 Voor Gourmet mini's", "p": 5.99})
    assert (it["n"], it["z"]) == ("Gourmet mini's", "3 stuks")       # de prijs is voor drie
    assert netjes({"n": "2 Voor Druiven wit", "z": "500 gram"})["z"] == "500 gram"
    for n in ("Extreem Goedkoop elders 7,99", "Prijsdoorbraak elders 21,99 - 24,19", "2 zakken 3.00", "1 pak 5.00", "3 blisters 5.00", "Kerstkraker van 3.25", "2 Kilo van 2.69"):
        assert not goede_naam(schone_naam(n)[0]), n                   # hier staat helemaal geen productnaam in


def test_lidl_prijzen_die_nog_leven():
    """De open data van Lidl bewaart ook prijzen van jaren geleden. Alleen wat pas nog veranderde, vertrouwen we."""
    from datetime import date
    from scraper import kwaliteit as K
    st = [{"id": "ah"}, {"id": "lidl"}]
    rij = lambda k, p, si=1: [si, f"product {k}", p, "", k, 0, 0, "", "", "", "", "", ""]
    rows = [rij("11", 1.0), rij("12", 0.49), rij("13", 2.0), rij("wi5", 1.0, 0), rij("https://www.lidl.nl/p/x", 3.0)]
    stand, vers = K.lidl_sinds(st, rows, None, date(2026, 12, 24), {"11": 357, "13": 100})
    assert [r[4] for r in vers] == ["11"]                          # 12 is onbekend, 13 veranderde al lang niet meer
    assert stand == {"11": [1.0, 357], "12": [0.49, -200], "13": [2.0, 100]}
    rows = [rij("11", 1.0), rij("12", 0.59), rij("13", 2.0), rij("14", 5.0)]
    stand, vers = K.lidl_sinds(st, rows, stand, date(2026, 12, 25))
    assert [r[4] for r in vers] == ["11", "12", "14"]              # 12 kreeg een nieuwe prijs, 14 is nieuw
    assert stand["12"] == [0.59, 358] and stand["14"] == [5.0, 358]
    stand, vers = K.lidl_sinds(st, rows, stand, date(2027, 8, 1))
    assert vers == []                                               # een half jaar niets veranderd: niet meer zeker
    begin = K.lidl_begin()
    assert len(begin) > 5000 and all(k.isdigit() for k in begin) and max(begin.values()) < 366
    assert K.lidl_sinds([{"id": "ah"}], rows, None) == ({}, [])


def test_merkjes_oud_en_ongeveer():
    from scraper import run
    st = [{"id": "lidl", "n": "Lidl"}]
    rij = lambda n: [0, n, 1.0, "500 g", n, 0, 2.0, "kg", "", "", "", "", ""]
    a, b, c = rij("Rijst wit"), rij("Macaroni kort"), rij("Zout fijn")
    c[8] = "f0.80"                                                  # staat in de aanbiedingen: die prijs is van nu
    rows = [a, b, c]
    oud = run.bewaard, run.bewaar, run.kwaliteit.vorige_prijzen
    run.bewaard, run.bewaar, run.kwaliteit.vorige_prijzen = (lambda n: None), (lambda n, d: None), (lambda k: {})
    try:
        run.laatste_controle(st, rows, [], {}, {}, twijfel=[a, b, c], ongeveer=[b, c])
    finally:
        run.bewaard, run.bewaar, run.kwaliteit.vorige_prijzen = oud
    assert a[13] == 1 and b[13] == 3 and (len(c) == 13 or not c[13])


def test_fotos_apart(tmp_path, monkeypatch):
    """De adressen van de foto's staan in kleine bestanden; in de rij staat alleen een nummer. En ze zijn terug te halen."""
    st = [{"id": "jumbo", "n": "Jumbo", "u": ""}, {"id": "dirk", "n": "Dirk", "u": ""}]
    rows = [[0, f"Product {i}", 1.0, "", f"p{i}", 0, 0, "", "", "", "", f"https://foto.nl/x/{i}.png" if i % 3 else "", ""] for i in range(1700)]
    rows += [[1, "Zonder foto", 1.0, "", "z", 0, 0, "", "", "", "", "", ""]]
    idx = R.write_split(st, rows, "2026-12-24", str(tmp_path))
    assert [s["fo"] for s in idx] == [3, 0]
    uit = json.loads((tmp_path / "prijzen/jumbo-1.json").read_text())
    assert [r[11] if len(r) > 11 else "" for r in uit[:4]] == ["", 1, 2, ""] and "foto.nl" not in (tmp_path / "prijzen/jumbo-1.json").read_text()
    bak = json.loads((tmp_path / "prijzen/foto/jumbo-0.json").read_text())
    assert len(bak) == 513 and bak[0] + bak[1] == "https://foto.nl/x/1.png"
    monkeypatch.setattr(R, "previous", lambda n, streng=False: json.loads((tmp_path / n).read_text()) if (tmp_path / n).exists() else None)
    terug = R.fotos_terug(uit, "jumbo")
    assert all((r[11] if len(r) > 11 else "") == rows[i][11] for i, r in enumerate(terug))


def test_ah_schatten():
    """Een oude prijs van Albert Heijn wordt de prijs van hetzelfde merkproduct bij Jumbo of Plus; huismerken en rare verschillen blijven."""
    from scraper import kwaliteit as K
    st = [{"id": "ah"}, {"id": "jumbo"}, {"id": "plus"}, {"id": "dirk"}]
    rij = lambda w, naam, prijs, vlag, groep: [w, naam, prijs, "500 g", "x", 0, prijs * 2, "kg", "", "", "", "", "", vlag, "k", groep]
    rows = [rij(0, "Calvé Pindakaas", 4.00, 2, 1), rij(1, "Calvé Pindakaas", 4.59, "", 1), rij(2, "Calvé Pindakaas", 4.49, "", 1), rij(3, "Calvé Pindakaas", 3.99, "", 1),
            rij(0, "AH Pindakaas", 2.00, 2, 2), rij(1, "Pindakaas", 2.50, "", 2), rij(0, "Heinz Ketchup", 3.00, 2, 3), rij(1, "Heinz Ketchup 3x", 9.00, "", 3),
            rij(0, "Unox Soep", 2.00, "", 4), rij(1, "Unox Soep", 2.50, "", 4), rij(0, "Lay's", 2.00, 2, 5), rij(1, "Lay's", 2.30, 1, 5)]
    assert K.ah_schatten(st, rows) == 1
    assert (rows[0][2], rows[0][6], rows[0][13]) == (4.49, 8.98, 3)
    assert [rows[i][2] for i in (4, 6, 8, 10)] == [2.00, 3.00, 2.00, 2.00] and rows[10][13] == 2


def test_bericht_aan_zoekmachines():
    from scraper import vindbaar
    alles, dagelijks = vindbaar.bericht(), vindbaar.bericht(alleen_prijzen=True)
    assert alles["host"] == "spaarmand.nl" and "https://spaarmand.nl/" in alles["urlList"] and "https://spaarmand.nl/privacy" in alles["urlList"]
    assert "https://spaarmand.nl/supermarktprijzen" in dagelijks["urlList"] and "https://spaarmand.nl/pl" in dagelijks["urlList"] and "https://spaarmand.nl/privacy" not in dagelijks["urlList"]
    with open(os.path.join(vindbaar.SITE, alles["key"] + ".txt")) as f:
        assert f.read() == alles["key"]
