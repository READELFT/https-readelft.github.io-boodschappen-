"""Albert Heijn-bonus via Apify (de scraper 'ratatoskr/albert-heijn-scraper').

- Draait alleen als APIFY_TOKEN is ingesteld (als geheim in GitHub).
- Haalt de bonus één keer per week op (maandag), om binnen het gratis tegoed van $5 per maand te blijven.
- Op andere dagen gebruiken we de lijst van maandag opnieuw, die we op de website bewaren (ah_bonus.json).
"""
import json
import os
import time
from datetime import date

import requests

from .common import log, money, parse_deal, promo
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


def _from_previous_site(site_url):
    if not site_url:
        return None
    try:
        r = requests.get(site_url.rstrip("/") + "/" + CACHE_NAME, timeout=60)
        return r.json() if r.ok else None
    except (requests.RequestException, ValueError):
        return None


def _to_promos(items):
    today = date.today().isoformat()
    out = []
    for it in items:
        start, end = str(it.get("promotionStart") or "")[:10], str(it.get("promotionEnd") or "")[:10]
        if (start and start > today) or (end and end < today):
            continue  # actie loopt (nog) niet
        price, was = money(it.get("price")), money(it.get("wasPrice"))
        label = it.get("promotionLabel") or ""
        qf, qp = it.get("quantityFrom"), money(it.get("quantityPrice"))
        if qf and int(qf) > 1 and qp:
            code = f"n{int(qf)}:{qp:.2f}"
        else:
            # Is de bonusprijs bekend, dan is die exacter dan zelf narekenen
            code = f"f{price:.2f}" if was and price < was else parse_deal(label, 0, 0)
        pid = str(it.get("productId") or "")
        img = it.get("image") or it.get("imageUrl") or ""
        if not img and it.get("images"):
            first = it["images"][0]
            img = first.get("url", "") if isinstance(first, dict) else str(first)
        out.append(promo("ah", it.get("name"), code, label or "Bonus", tm(end) if end else "",
                         key=f"wi{pid}" if pid else "", now=price if was else 0, was=was or price,
                         size=it.get("packSize") or "", url=it.get("url") or "", img=img))
    return out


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
