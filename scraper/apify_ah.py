"""Albert Heijn-bonus via Apify (de scraper 'ratatoskr/albert-heijn-scraper').

- Draait alleen als APIFY_TOKEN is ingesteld (als geheim in GitHub).
- Haalt de bonus één keer per week op (maandag), om binnen het gratis tegoed van $5 per maand te blijven.
- Op andere dagen gebruiken we de lijst van maandag opnieuw, die we op de website bewaren (ah_bonus.json).
"""
import json
import os
import re
import time
from datetime import date

import requests

from .afdeling import van_ah
from .common import actie_tekst, log, money, prijs_en_actie, previous, promo
from .stores import tm

ACTOR = "ratatoskr~albert-heijn-scraper"
API = "https://api.apify.com/v2"
CACHE_NAME = "ah_bonus.json"


def _fetch_from_apify(token, max_items):
    body = {"countries": ["NL"], "bonusOnly": True, "leaveOutBundles": True, "includeDetails": False,
            "maxItems": max_items, "sendErrorReports": False}
    auth = {"Authorization": f"Bearer {token}"}  # sleutel in de kop, zodat hij nooit in een foutmelding of adres staat
    r = requests.post(f"{API}/acts/{ACTOR}/runs", headers=auth, json=body, timeout=60)
    if not r.ok:
        raise RuntimeError(f"Apify weigerde het starten ({r.status_code}): {_msg(r)}")
    run = r.json()["data"]
    log(f"ah (Apify): run gestart, maximaal {max_items} producten")
    for _ in range(120):  # maximaal ~40 minuten wachten
        time.sleep(20)
        run = requests.get(f"{API}/actor-runs/{run['id']}", headers=auth, timeout=60).json()["data"]
        if run["status"] not in ("READY", "RUNNING"):
            break
    if run["status"] != "SUCCEEDED":
        raise RuntimeError(f"Apify-run eindigde met status {run['status']}: {(run.get('statusMessage') or '')[:150]}")
    items = requests.get(f"{API}/datasets/{run['defaultDatasetId']}/items", headers=auth,
                         params={"clean": "true", "format": "json"}, timeout=120).json()
    return {"fetched": date.today().isoformat(), "items": items}


def _msg(r):
    try:
        return str((r.json().get("error") or {}).get("message") or r.text)[:200]
    except ValueError:
        return r.text[:200]


def _from_previous_site(_site_url=""):
    return previous(CACHE_NAME)


def schapprijs(it):
    """De gewone prijs in het schap. Bij een korting staat die in wasPrice; bij '2 voor 5.00' en '1+1 gratis' in price.
    Staat er alleen 'BONUS', dan weten we de gewone prijs niet: 0."""
    was, prijs = money(it.get("wasPrice")), money(it.get("price"))
    if was:
        return was
    return 0.0 if re.fullmatch(r"\s*bonus\s*", it.get("promotionLabel") or "", re.I) else prijs


def _actie(it):
    """(gewone prijs, actiecode, tekst). Let op: quantityPrice is de prijs per stuk, niet voor het hele setje."""
    label, prijs, was = (it.get("promotionLabel") or "").strip(), money(it.get("price")), money(it.get("wasPrice"))
    normaal = schapprijs(it) or prijs
    m = re.match(r"^(\d+)\s*gram\s*voor\s*(\d+[.,]\d{2})$", label, re.I)
    if m:   # '100 GRAM VOOR 1.99' op een schaaltje van ca. 110 g
        g = re.search(r"([\d.,]+)\s*(kg|g)\b", it.get("packSize") or "")
        gewicht = float(g.group(1).replace(",", ".")) * (1000 if g.group(2) == "kg" else 1) if g else 0
        nu = round(money(m.group(2)) * gewicht / int(m.group(1)), 2) if gewicht else 0
        return normaal, f"f{nu:.2f}" if 0 < nu < normaal else "", label.lower().replace(".", ",")
    normaal, code = prijs_en_actie(normaal, prijs if was else 0, label)
    qf, qp = int(it.get("quantityFrom") or 0), float(it.get("quantityPrice") or 0)
    if not code and qf > 1 and 0 < qp < normaal and not re.search("online", label, re.I):
        code = f"n{qf}:{qf * qp:.2f}"
    return normaal, code, actie_tekst(code, label, normaal) if code else ("" if re.search("online", label, re.I) else "Bonus")


def _to_promos(items):
    today = date.today().isoformat()
    out = []
    for it in items:
        start, end = str(it.get("promotionStart") or "")[:10], str(it.get("promotionEnd") or "")[:10]
        if (start and start > today) or (end and end < today):
            continue  # actie loopt (nog) niet
        normaal, code, tekst = _actie(it)
        pid = str(it.get("productId") or "")
        img = it.get("image") or it.get("imageUrl") or ""
        if not img and it.get("images"):
            first = it["images"][0]
            img = first.get("url", "") if isinstance(first, dict) else str(first)
        out.append(promo("ah", it.get("name"), code, tekst, tm(end) if end else "", key=f"wi{pid}" if pid else "", was=normaal,
                         size=it.get("packSize") or "", url=it.get("url") or "", img=img, vast=bool(schapprijs(it))))
    return out


def ah_geheugen(lijst, oud):
    """Onthoudt de schapprijzen die we in de Bonuslijst zien. Elke week staan er andere producten in, dus zo worden steeds meer
    prijzen van AH vers. {wi-nummer: [naam, prijs, inhoud, link, foto, afdeling, datum]}"""
    nieuw = dict(oud or {})
    for it in (lijst or {}).get("items") or []:
        prijs, m = schapprijs(it), re.search(r"/product/((wi\d+)/[^/?#]*)", it.get("url") or "")
        if prijs > 0 and m and it.get("name"):
            nieuw[m.group(2)] = [it["name"], prijs, it.get("packSize") or "", m.group(1), it.get("image") or "", van_ah(it.get("category"), it.get("subcategory")),
                                 lijst.get("fetched") or date.today().isoformat()]
    return nieuw


def ah_bonus(out_dir):
    """Geeft (aanbiedingen, statustekst). Schrijft de ruwe lijst ook naar site/ah_bonus.json voor de volgende dagen."""
    token = os.environ.get("APIFY_TOKEN", "").strip()
    if not token:
        return None, "geen Apify-sleutel ingesteld"
    max_items = int(os.environ.get("APIFY_MAX_ITEMS", "1200"))
    cache = _from_previous_site(os.environ.get("SITE_URL", ""))
    today = date.today().isoformat()
    # maandag één keer ophalen (ook als de scraper die dag twee keer draait), of als er nog niets is
    fresh_needed = (not cache or (date.today().weekday() == 0 and cache.get("fetched") != today) or os.environ.get("AH_FORCE") == "1")
    note = ""
    if fresh_needed:
        try:
            cache = _fetch_from_apify(token, max_items)
            note = "vandaag opgehaald via Apify"
        except Exception as e:  # bv. gratis tegoed op: dan de vorige lijst blijven gebruiken
            log(f"ah (Apify): mislukt ({e})")
            note = f"Apify mislukt: {str(e)[:220]}"
    else:
        note = f"lijst van {cache.get('fetched', '?')} via Apify"
    if not cache:
        return None, f"nog geen AH-bonus beschikbaar ({note})"
    with open(os.path.join(out_dir, CACHE_NAME), "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, separators=(",", ":"))
    promos = _to_promos(cache.get("items") or [])
    return promos, f"{len(promos)} bonusproducten ({note})"
