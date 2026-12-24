"""Basisbestand + kleine wijzigingen: komt er altijd precies uit wat we erin stoppen?"""
import json
import os
import random
import re

import pytest

from scraper import run as R
from scraper import verschil as V


def maak(n, begin=0):
    return [[0, f"Product {i}", round(.5 + i % 40 / 10, 2), f"{i % 9 + 1}00 g", f"p{i}", 0, 1.5, "kg", "", "", "", f"https://foto.test/{i}.jpg" if i % 5 else "", "", "", "k"] for i in range(begin, begin + n)]


def lezer(map_):
    def lees(naam):
        p = os.path.join(map_, naam.replace("prijzen/", "", 1))
        return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None
    return lees


def samen(uit, lees):
    """Wat de app ervan maakt, met de adressen van de foto's erbij."""
    basis, v = (lees(x) for x in uit["v"])
    fotos = [d[0] + x for k in range(uit["vf"]) for d in [lees(uit["v"][0].replace(".json", f"-f{k}.json"))] for x in d[1:]]
    return sorted(json.dumps(r) for r in V._met_adres(V.toepassen(basis, v), fotos))


def kaal(rijen):
    return sorted(json.dumps(V._kort(r)) for r in rijen)


def test_dag_na_dag(tmp_path):
    """Tien dagen lang verandert er van alles; elke dag klopt de som, en het grote bestand blijft zo lang mogelijk gelijk."""
    kans, lees, nu, uit, bases = random.Random(7), lezer(tmp_path), maak(1500), None, []
    for dag in range(10):
        if dag:
            for r in kans.sample(nu, 25):
                r[2] = round(r[2] + .1, 2)
            for r in kans.sample(nu, 5):
                r[11] = f"https://foto.test/nieuw{dag}-{r[1]}.jpg"
            for r in kans.sample(nu, 5):
                r[1] += " nieuwe naam"
            for r in kans.sample(nu, 8):
                nu.remove(r)
            nu += maak(6, 10000 + dag * 10)
            kans.shuffle(nu)
        uit = V.schrijf(str(tmp_path), "winkel", [list(r) for r in nu], V.vorige_basis(uit, lees), f"2026-12-{dag + 10}")
        assert samen(uit, lees) == kaal(nu)
        bases.append(uit["v"][0])
        if dag and bases[-1] == bases[-2]:
            assert uit["vb"] < .13 * os.path.getsize(os.path.join(tmp_path, uit["v"][0].replace("prijzen/", "", 1)))
    assert bases[0] == bases[2] and 2 <= len(set(bases)) <= 5   # niet elke dag een nieuw groot bestand, maar ook niet eeuwig hetzelfde


def test_dubbele_regels_en_zelfde_link(tmp_path):
    a = maak(200)
    a += [list(a[3]), list(a[3])]   # drie keer dezelfde regel
    uit = V.schrijf(str(tmp_path), "w", a)
    b = [list(r) for r in a[:-1]]
    b[3][1], b[3][3] = "Andere naam", "1 kg"
    nieuw = V.schrijf(str(tmp_path), "w", b, V.vorige_basis(uit, lezer(tmp_path)))
    assert nieuw["v"][0] == uit["v"][0] and samen(nieuw, lezer(tmp_path)) == kaal(b)


def test_kapotte_basis_geeft_een_nieuwe(tmp_path):
    a = maak(700)
    uit, lees = V.schrijf(str(tmp_path), "w", a), lezer(tmp_path)
    assert uit["vf"] == 2 and V.vorige_basis(uit, lees)
    os.remove(os.path.join(tmp_path, uit["v"][0].replace("prijzen/", "", 1).replace(".json", "-f1.json")))
    assert V.vorige_basis(uit, lees) is None and V.vorige_basis({}, lees) is None and V.vorige_basis(None, lees) is None


def test_in_de_prijzenrun(tmp_path):
    """write_split schrijft het erbij en gebruikt de vorige keer als basis; de gewone bestanden blijven."""
    st = [{"id": "jumbo", "n": "Jumbo", "u": "https://j.test/"}, {"id": "gall & gall", "n": "Gall", "u": ""}]
    rows = [r[:4] + ["https://j.test/" + r[4]] + r[5:] for r in maak(900)] + [[1] + r[1:] for r in maak(30)]
    een, twee = tmp_path / "een", tmp_path / "twee"
    i1 = R.write_split(st, [list(r) for r in rows], "2026-12-24", str(een))
    rows[5][2] = 9.99
    i2 = R.write_split(st, [list(r) for r in rows], "2026-12-25", str(twee), lees=lambda n: json.load(open(een / n, encoding="utf-8")) if (een / n).exists() else None)
    assert [x["v"][0] for x in i1] == [x["v"][0] for x in i2] and i1[0]["v"][1] != i2[0]["v"][1]
    for x in i2:
        assert all((twee / f).exists() for f in x["f"] + x["v"] + [x["v"][0].replace(".json", f"-f{k}.json") for k in range(x["vf"])])
    v = json.load(open(twee / i2[0]["v"][1], encoding="utf-8"))
    assert len(v["w"]) == 1 and v["w"][0][1][2] == 9.99 and not v["x"] and not v["n"]
    assert i2[0]["v"][0] == f"prijzen/basis/{v['b']}.json" and v["d"] == "2026-12-25"   # voor slecht bereik: welke basis, en van wanneer


def test_gaat_mee_met_een_nieuwe_versie_van_de_app(tmp_path, monkeypatch):
    """Zetten we alleen de app online, dan haalt ophalen.py ook deze bestanden van de site."""
    from scraper import ophalen as O
    live, nieuw = tmp_path / "live", tmp_path / "nieuw"
    idx = R.write_split([{"id": "gall & gall", "n": "Gall", "u": ""}], maak(700), "2026-12-24", str(live))[0]
    monkeypatch.setattr(O, "SITE", str(nieuw))
    monkeypatch.setattr(O, "get", lambda base, naam: (live / naam).read_bytes() if (live / naam).exists() else None)
    assert O.prijzen() and idx["vf"] == 2
    for f in idx["v"] + [idx["v"][0].replace(".json", f"-f{k}.json") for k in range(2)]:
        assert (nieuw / f).read_bytes() == (live / f).read_bytes()


def test_de_app_telt_het_net_zo_op(tmp_path):
    """samenV in index.html moet hetzelfde doen als toepassen() hier."""
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("geen node")
    html = open(os.path.join(os.path.dirname(__file__), "..", "site", "index.html"), encoding="utf-8").read()
    functie = re.search(r"^const samenV=.*$", html, re.M)[0]
    a = maak(300)
    uit = V.schrijf(str(tmp_path), "w", a)
    b = [list(r) for r in a[7:]] + maak(4, 5000)
    b[2][2] = 7.77
    nieuw = V.schrijf(str(tmp_path), "w", b, V.vorige_basis(uit, lezer(tmp_path)))
    basis, v = (lezer(tmp_path)(x) for x in nieuw["v"])
    r = subprocess.run(["node", "-e", functie + ";const d=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify(samenV(d[0],d[1])))"], input=json.dumps([basis, v]), capture_output=True, text=True, timeout=60)
    assert json.loads(r.stdout) == V.toepassen(basis, v)
