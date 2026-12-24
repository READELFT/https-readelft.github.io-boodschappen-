"""Haalt de huidige gegevens van de live site op, zodat een nieuwe versie van de app met de bestaande prijzen online kan.

Welke bestanden er per winkel zijn staat in prijzen/index.json; nieuwe winkels hoeven hier dus niet te worden toegevoegd.
Bestanden die al in de map site staan (bijvoorbeeld net opgehaald) blijven staan.

Gebruik:  python3 scraper/ophalen.py        (alleen standaard-Python nodig)
"""
import gzip
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

SITE = os.environ.get("SITE_MAP") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site")
LIVE = (os.environ.get("SITE_URL") or "https://spaarmand.nl https://spaarmand.pages.dev").replace(",", " ").split()
VAST = ["prices.json", "status.json", "top100.json", "deals.json", "ah_bonus.json", "kruidvat.json", "trekpleister.json", "winkels.json",
        "prijswacht.json", "oud.json", "bron.json", "ah_prijzen.json", "lidl_sinds.json", "laag.json"]
CATALOGUS = ["jumbo", "plus", "dirk", "dekamarkt", "hoogvliet", "spar", "vomar", "poiesz", "ekoplaza", "lidl", "action"]


onzeker = set()   # bestanden waarvan we niet weten of ze bestaan, omdat de site niet goed antwoordde


def get(base, name):
    """Geeft de inhoud, of None. Bestaat een bestand niet, dan stuurt de site de app-pagina terug: dat is geen JSON."""
    url = f"{base.rstrip('/')}/{name}?v={os.environ.get('GITHUB_RUN_ID') or int(time.time())}"
    for poging in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; Spaarmand-publiceren)", "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=90) as r:
                data = r.read()
            if data[:2] == b"\x1f\x8b":
                data = gzip.decompress(data)
            if data[:1] not in (b"{", b"["):
                return None
            json.loads(data)
            return data
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
        except (OSError, ValueError):
            pass
        time.sleep(2 * (poging + 1))
    onzeker.add(name)
    return None


def winkels():
    """De winkels die nu op de site staan (voor de prijsgeschiedenis)."""
    try:
        with open(os.path.join(SITE, "prijzen", "index.json"), encoding="utf-8") as f:
            return [s["id"] for s in json.load(f)["stores"]]
    except (OSError, ValueError, KeyError):
        return []


def put(name, data):
    path = os.path.join(SITE, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def has(name):
    p = os.path.join(SITE, name)
    return os.path.exists(p) and os.path.getsize(p) > 0


def prijzen():
    """De prijzen per winkel: alles van dezelfde site, of niets (dan gebruikt de app prices.json)."""
    if has("prijzen/index.json"):
        return True
    for base in LIVE:
        idx = get(base, "prijzen/index.json")
        if not idx:
            continue
        files = [f for s in json.loads(idx)["stores"] for f in s.get("f", [])]
        ok = bool(files)
        for f in files:
            data = get(base, f)
            if not data:
                print(f"{f} ontbreekt op {base}")
                ok = False
                break
            put(f, data)
        if ok:
            # voor de scanner, en de adressen van de foto's; mist er een, dan werkt de app ook (alleen zonder die foto's)
            klein = [f"prijzen/codes/{n:02d}.json" for n in range(100)] if json.loads(idx).get("codes") else []
            klein += [f"{f.rsplit('-', 1)[0].replace('prijzen/', 'prijzen/foto/')}-{k}.json" for s in json.loads(idx)["stores"] for f in s.get("f", [])[:1] for k in range(s.get("fo", 0))]
            for s in json.loads(idx)["stores"]:   # het basisbestand met de wijzigingen (verschil.py)
                klein += s.get("v", []) + [s["v"][0].replace(".json", f"-f{k}.json") for k in range(s.get("vf", 0)) if s.get("v")]
            with ThreadPoolExecutor(8) as bak:
                for f, data in zip(klein, bak.map(lambda f: get(base, f), klein)):
                    if data:
                        put(f, data)
            put("prijzen/index.json", idx)
            onzeker.clear()
            print(f"prijzen van {len(files)} winkelbestanden opgehaald van {base}")
            return True
        shutil.rmtree(os.path.join(SITE, "prijzen"), ignore_errors=True)
    return False


def main():
    prijzen()
    for name in VAST + [f"catalogus/{c}.json" for c in CATALOGUS] + [f"historie/{w}.json" for w in winkels()]:
        if has(name):
            print(f"{name}: staat er al")
            continue
        for base in LIVE:
            data = get(base, name)
            if data:
                put(name, data)
                onzeker.discard(name)
                print(f"{name} opgehaald van {base}")
                break
        else:
            print(f"{name}: niet gevonden")
    if onzeker:   # liever de vorige versie online laten dan gegevens kwijtraken
        print("De site gaf geen goed antwoord voor: " + ", ".join(sorted(onzeker)) + ". Probeer het over een paar minuten nog een keer.")
        return 1
    if not has("prijzen/index.json") and not has("prices.json"):
        print("Geen prijzen gevonden: start eerst de workflow 'Prijzen en aanbiedingen bijwerken'.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
