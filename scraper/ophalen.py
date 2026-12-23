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

SITE = os.environ.get("SITE_MAP") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site")
LIVE = (os.environ.get("SITE_URL") or "https://spaarmand.nl https://spaarmand.pages.dev").replace(",", " ").split()
VAST = ["prices.json", "status.json", "top100.json", "deals.json", "ah_bonus.json", "kruidvat.json", "trekpleister.json", "winkels.json"]
CATALOGUS = ["jumbo", "plus", "dirk", "dekamarkt", "hoogvliet", "spar", "vomar", "poiesz", "ekoplaza", "lidl"]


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
    return None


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
            put("prijzen/index.json", idx)
            print(f"prijzen van {len(files)} winkelbestanden opgehaald van {base}")
            return True
        shutil.rmtree(os.path.join(SITE, "prijzen"), ignore_errors=True)
    return False


def main():
    for name in VAST + [f"catalogus/{c}.json" for c in CATALOGUS]:
        if has(name):
            print(f"{name}: staat er al")
            continue
        for base in LIVE:
            data = get(base, name)
            if data:
                put(name, data)
                print(f"{name} opgehaald van {base}")
                break
        else:
            print(f"{name}: niet gevonden")
    if not prijzen() and not has("prices.json"):
        print("Geen prijzen gevonden: start eerst de workflow 'Prijzen en aanbiedingen bijwerken'.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
