"""Alles in één keer: basisprijzen ophalen, aanbiedingen scrapen, samenvoegen tot site/prices.json.

Gebruik:  python -m scraper.run            (alle winkels)
          python -m scraper.run ah jumbo   (alleen deze winkels voor aanbiedingen)
"""
import json
import os
import re
import sys
from datetime import date

import requests

from . import stores as S
from .apify_ah import ah_bonus
from . import locations
from .kruidvat import kruidvat
from .catalog import aldi_catalog
from .common import Blocked, log, unit_price, previous
from .catalogus import STORES as CAT_STORES

BASE_URL = "https://raw.githubusercontent.com/supermarkt/checkjebon/main/data/supermarkets.json"
NAMES = {"kruidvat": "Kruidvat", "trekpleister": "Trekpleister", "action": "Action", "ekoplaza": "Ekoplaza", "gall": "Gall & Gall", "amazing": "Amazing Oriental", "ah": "Albert Heijn", "jumbo": "Jumbo", "lidl": "Lidl", "plus": "Plus", "dirk": "Dirk", "hoogvliet": "Hoogvliet",
         "dekamarkt": "DekaMarkt", "spar": "Spar", "vomar": "Vomar", "poiesz": "Poiesz", "aldi": "Aldi"}
OUT = os.path.join(os.path.dirname(__file__), "..", "site")


def key_of(store, link):
    """Maak van een productlink een sleutel die we ook uit de aanbiedingen kunnen halen."""
    if store == "ah":
        m = re.match(r"(wi\d+)", link)
        return m.group(1) if m else ""
    if store == "jumbo":
        return link.rstrip("/").rsplit("-", 1)[-1]
    if store == "plus":
        m = re.search(r"-(\d+)$", link)
        return m.group(1) if m else ""
    if store == "aldi":
        m = re.search(r"-(\d{5,})\.html", link)
        return m.group(1) if m else ""
    if store in ("dirk", "hoogvliet"):
        return link.strip("/").split("/")[-1]
    return ""


def base_rows():
    log("Basisprijzen ophalen (open data van Checkjebon.nl)…")
    data = requests.get(BASE_URL, timeout=120).json()
    stores, rows = [], []
    for s in data:
        if not s.get("d"):
            continue
        si = len(stores)
        stores.append({"id": s["n"], "n": NAMES.get(s["n"], s.get("c", s["n"])), "u": s["u"]})
        for p in s["d"]:
            pr = p.get("p")
            if not isinstance(pr, (int, float)) or pr <= 0:
                continue
            if s["n"] == "lidl" and re.search(r"-\d{6,}\s*$", p["n"]):  # non-food uit de Lidl-webshop
                continue
            up, unit = unit_price(pr, p.get("s") or "")
            # [winkel, naam, prijs, verpakking, link, was, prijs/eenheid, eenheid, actiecode, actietekst, geldig t/m, foto, barcode]
            rows.append([si, p["n"], pr, p.get("s") or "", p["l"], 0, up, unit, "", "", "", "", ""])
    return stores, rows


def _nm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def _maat(s):
    """Inhoud als vergelijkbare waarde: '1,5 liter', 'Per 1500 ml' en '150 cl' worden gelijk. Onbekend = None."""
    t = (s or "").lower().replace(",", ".")
    m = re.search(r"(?:(\d+)\s*x\s*)?(\d+(?:\.\d+)?)\s*(kg|kilo|gram|gr|g|ml|cl|liter|lt|l|stuks?|st)\b", t)
    if not m:
        return None
    n, u = int(m.group(1) or 1) * float(m.group(2)), m.group(3)
    if u in ("kg", "kilo"):
        return "g", round(n * 1000)
    if u in ("gram", "gr", "g"):
        return "g", round(n)
    if u in ("liter", "lt", "l", "ml", "cl"):
        return "ml", round(n * {"ml": 1, "cl": 10}.get(u, 1000))
    return "st", round(n)


def add_catalogus(stores, rows, status):
    """Voegt het zelf verzamelde assortiment toe (zie catalogus.py): betere prijzen en ontbrekende producten."""
    os.makedirs(os.path.join(OUT, "catalogus"), exist_ok=True)
    sidx = {s["id"]: i for i, s in enumerate(stores)}
    stale = []   # producten uit de open data die we niet meer op de site van de winkel zien
    for store in CAT_STORES:
        data = previous(f"catalogus/{store}.json")
        if not data:
            continue
        with open(os.path.join(OUT, "catalogus", f"{store}.json"), "w", encoding="utf-8") as f:   # bewaren voor de volgende keer
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        items = list((data.get("items") or {}).values())
        if not items:
            continue
        if store not in sidx:
            sidx[store] = len(stores)
            stores.append({"id": store, "n": NAMES.get(store, store), "u": ""})
        si = sidx[store]
        by_key, by_name = {}, {}
        for i, r in enumerate(rows):
            if r[0] != si:
                continue
            k = key_of(store, r[4])
            if k:
                by_key[k] = i
            by_name.setdefault(_nm(r[1]), []).append(i)
        names = {}
        for it in items:
            names[_nm(it.get("n"))] = names.get(_nm(it.get("n")), 0) + 1
        used = set()   # elke regel krijgt hooguit van één product de prijs
        item_keys = {key_of(store, it.get("u") or "") for it in items} - {""}
        upd = new = 0
        for it in items:
            price = it.get("p") or 0
            if not price or not it.get("n"):
                continue
            k = key_of(store, it.get("u") or "")
            i = by_key.get(k) if k else None
            if i is None:   # geen artikelnummer: zelfde naam mag alleen als ook de inhoud klopt
                nm, size = _nm(it["n"]), _maat(it.get("z") or it["n"])
                same = [j for j in by_name.get(nm, []) if j not in used and key_of(store, rows[j][4]) not in item_keys]
                i = next((j for j in same if size and _maat(rows[j][3] or rows[j][1]) == size), None)
                if i is None and len(same) == 1 and names[nm] == 1 and not (size and _maat(rows[same[0]][3] or rows[same[0]][1])):
                    i = same[0]   # inhoud onbekend, maar er is maar één product met deze naam
            code = text = ""
            if it.get("now") and it["now"] < price:
                code = f"f{it['now']:.2f}"
                text = it.get("l") or f"Nu € {it['now']:.2f}".replace(".", ",")
            if i is not None:
                used.add(i)
                r = rows[i]
                r[2] = price
                r[6], r[7] = unit_price(price, r[3] or it.get("z") or "")
                if not r[11] and it.get("i"):
                    r[11] = it["i"]
                if code and not r[8]:
                    r[8], r[9] = code, text
                upd += 1
            else:
                up, unit = unit_price(price, it.get("z") or "")
                rows.append([si, it["n"], price, it.get("z") or "", it.get("u") or "", 0, up, unit, code, text, "", it.get("i") or "", ""])
                used.add(len(rows) - 1)
                new += 1
        base = [i for i, r in enumerate(rows) if r[0] == si and i not in used]
        if len(items) >= 1000 and len(items) >= 0.4 * (len(base) + upd):   # alleen als ons eigen assortiment redelijk volledig is
            stale += [rows[i] for i in base]
        status[f"assortiment {store}"] = f"{len(items)} producten van de eigen site ({upd} prijzen bijgewerkt, {new} nieuw) · {data.get('note', '')} · {data.get('date', '')}"
        log(f"assortiment {store}: {upd} bijgewerkt, {new} nieuw")
    return stale


def scrape(selected):
    found, status = {}, {}
    plain = {"jumbo": S.jumbo, "ah": S.ah, "dirk": S.dirk}
    if "ah" in selected and os.environ.get("APIFY_TOKEN"):
        # AH weigert verzoeken vanaf GitHub; met een Apify-sleutel halen we de bonus daar op.
        del plain["ah"]
        try:
            promos, status["ah"] = ah_bonus(OUT)
            if promos is not None:
                found["ah"] = promos
        except Exception as e:
            status["ah"] = f"fout: {type(e).__name__}: {e}"
        log(f"ah: {status['ah']}")
    for s, fn in plain.items():
        if s not in selected:
            continue
        try:
            found[s] = fn()
            note = getattr(fn, "note", "")
            status[s] = f"{len(found[s])} aanbiedingen" + (f" ({note})" if note else "")
        except Blocked as e:
            status[s] = f"overgeslagen: {e}"
        except Exception as e:
            status[s] = f"fout: {type(e).__name__}: {e}"
        log(f"{s}: {status[s]}")
    cards = [s for s in S.CARD_STORES if s in selected]
    if cards:
        try:
            res = S.card_stores(cards)
        except Exception as e:
            res = {}
            log(f"browser-winkels: fout {e}")
        for s in cards:
            if s in res:
                found[s] = res[s]
                note = S.card_store.notes.get(s, "")
                status[s] = f"{len(res[s])} aanbiedingen" + (f" ({note})" if note else "")
            else:
                note = S.card_store.notes.get(s, "")
                status[s] = "overgeslagen" + (f" ({note})" if note else "")
    for s in ("lidl", "spar", "vomar", "poiesz"):
        status.setdefault(s, "geen aanbiedingen online beschikbaar (alleen in folder of per winkel)")
    for s in ("nettorama", "boni", "boons", "da", "etos"):
        status.setdefault(s, "alleen folder (geen prijzen online, of de winkel weert automatische bezoekers)")
    return found, status


def merge(stores, rows, found):
    sidx = {s["id"]: i for i, s in enumerate(stores)}
    for s in found:
        if s not in sidx:
            sidx[s] = len(stores)
            stores.append({"id": s, "n": NAMES.get(s, s), "u": ""})
    lookup = {}
    for i, r in enumerate(rows):
        k = key_of(stores[r[0]]["id"], r[4])
        if k:
            lookup[(r[0], k)] = i
    linked = extra = 0
    for s, promos in found.items():
        si = sidx[s]
        for p in promos:
            i = lookup.get((si, p["key"])) if p["key"] else None
            if i is not None:
                rows[i][8], rows[i][9], rows[i][10] = p["code"], p["text"], p["until"]
                if p["img"]:
                    rows[i][11] = p["img"]
                linked += 1
                continue
            normal = p["was"] or p["now"]
            if not normal or not p["title"]:
                continue
            up, unit = unit_price(normal, p["size"])
            rows.append([si, p["title"], normal, p["size"], p["url"], 0, up, unit, p["code"], p["text"], p["until"], p["img"], ""])
            extra += 1
    log(f"Aanbiedingen gekoppeld aan producten: {linked}, los toegevoegd: {extra}")


def discount(price, code):
    """Hoeveel korting een actiecode geeft (0..1), om de beste deals te vinden."""
    try:
        if not code or not price:
            return 0.0
        m = re.match(r"^(\d+)\+(\d+)$", code)
        if m:
            a, g = int(m.group(1)), int(m.group(2))
            return g / (a + g)
        if code == "2e":
            return 0.25
        if code[0] == "p":
            return int(code[1:]) / 100
        if code[0] == "f":
            return max(0.0, 1 - float(code[1:]) / price)
        if code[0] == "n":
            k, tot = code[1:].split(":")
            return max(0.0, 1 - float(tot) / (int(k) * price))
    except (ValueError, ZeroDivisionError):
        pass
    return 0.0


def best_deals(stores, rows, per_store=15):
    out = {}
    for si, st in enumerate(stores):
        cand = []
        for r in rows:
            if r[0] != si or not r[8]:
                continue
            d = discount(r[2], r[8])
            if 0.2 <= d < 0.95:
                cand.append({"n": r[1], "z": r[3], "prijs": r[2], "actie": r[9] or r[8], "tm": r[10], "korting": round(d * 100)})
        cand.sort(key=lambda x: -x["korting"])
        seen, top = set(), []
        for c in cand:
            if c["n"].lower() in seen:
                continue
            seen.add(c["n"].lower())
            top.append(c)
            if len(top) >= per_store:
                break
        if top:
            out[st["n"]] = top
    return out


def main(argv):
    selected = set(argv) if argv else {"jumbo", "ah", "dirk", "kruidvat", "trekpleister", *S.CARD_STORES}
    os.makedirs(OUT, exist_ok=True)
    stores, rows = base_rows()
    status_cat = {}
    if "aldi" in selected and not any(s["id"] == "aldi" for s in stores):
        try:
            items, status_cat["aldi"] = aldi_catalog()
            if items:
                stores.append({"id": "aldi", "n": NAMES["aldi"], "u": ""})
                si = len(stores) - 1
                for it in items:
                    up, unit = unit_price(it["price"], it["size"])
                    code = text = ""
                    if it["was"]:
                        code = f"f{it['now']:.2f}"  # exacte actieprijs
                        m = re.match(r"-\s*(\d+)\s*%", it["promo"] or "")
                        text = f"{m.group(1)}% korting" if m else f"Nu € {it['now']:.2f}".replace(".", ",")
                    rows.append([si, it["name"], it["price"], it["size"], it["url"], 0, up, unit, code, text, "", it["img"], ""])
        except Exception as e:
            status_cat["aldi"] = f"assortiment: fout {type(e).__name__}: {e}"
        log(f"aldi assortiment: {status_cat.get('aldi')}")
    found, status = scrape(selected)
    stale = []
    try:
        stale = add_catalogus(stores, rows, status)
    except Exception as e:
        status["assortiment"] = f"fout: {type(e).__name__}: {e}"
    for s, note in status_cat.items():
        status[s] = f"{status.get(s, '')} · {note}".strip(" ·")
    merge(stores, rows, found)
    for r in stale:
        if not r[8] and not r[9]:   # staat hij in de aanbiedingen, dan bestaat hij nog
            r.append(1)             # 14e veld: prijs is mogelijk oud
    status["mogelijk oude prijzen"] = f"{sum(1 for r in rows if len(r) > 13)} producten"
    for shop in ("kruidvat", "trekpleister"):
        if shop not in selected:
            continue
        try:
            items, status[shop] = kruidvat(OUT, shop)
            if items:
                stores.append({"id": shop, "n": NAMES[shop], "u": ""})
                si = len(stores) - 1
                for it in items:
                    up, unit = unit_price(it["price"], it["size"])
                    rows.append([si, it["name"], it["price"], it["size"], it["url"], 0, up, unit,
                                 it["code"], it["text"], "", it["img"], it["ean"]])
        except Exception as e:
            status[shop] = f"fout: {type(e).__name__}: {e}"
        log(f"{shop}: {status[shop]}")
    try:
        status["winkels"] = locations.update(OUT)
    except Exception as e:
        status["winkels"] = f"fout: {e}"
    today = date.today().isoformat()
    with open(os.path.join(OUT, "prices.json"), "w", encoding="utf-8") as f:
        json.dump({"date": today, "stores": stores, "rows": rows}, f, ensure_ascii=False, separators=(",", ":"))
    counts = {}
    for r in rows:
        k = stores[r[0]]["id"]
        counts[k] = counts.get(k, 0) + 1
    deals = {}
    for r in rows:
        if r[8] or r[9]:
            k = stores[r[0]]["id"]
            deals[k] = deals.get(k, 0) + 1
    with open(os.path.join(OUT, "status.json"), "w", encoding="utf-8") as f:
        json.dump({"date": today, "stores": status, "producten": counts, "aanbiedingen": deals}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "deals.json"), "w", encoding="utf-8") as f:   # voor de wekelijkse marketing
        json.dump({"date": today, "winkels": best_deals(stores, rows)}, f, ensure_ascii=False, indent=1)
    log(f"Klaar: {len(rows)} producten, {sum(1 for r in rows if r[8] or r[9])} met aanbieding.")


if __name__ == "__main__":
    main(sys.argv[1:])
