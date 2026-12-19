"""Supermarktfilialen in Nederland uit OpenStreetMap (© OpenStreetMap-bijdragers, ODbL).

Eén keer per week opgehaald (maandag), of als er nog geen lijst is. Anders gebruiken we de lijst van de website.
"""
import json
import os
from datetime import date
from urllib.parse import quote

import requests

from .common import USER_AGENT, log

# Openbare Overpass-servers; als de eerste niet antwoordt, proberen we de volgende
OVERPASS = [u for u in os.environ.get("OVERPASS_URL", "").split(",") if u] or [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]
QUERY = '[out:json][timeout:180];area["ISO3166-1"="NL"][admin_level=2]->.nl;nwr["shop"~"^(supermarket|chemist|variety_store|alcohol)$"](area.nl);out center tags;'
NAME = "winkels.json"

# merknaam in OpenStreetMap -> winkelcode in de app (op volgorde: langste eerst)
BRANDS = [
    ("albert heijn", "ah"), ("ah ", "ah"), ("jumbo", "jumbo"), ("aldi", "aldi"), ("lidl", "lidl"), ("plus", "plus"),
    ("spar", "spar"), ("dirk", "dirk"), ("vomar", "vomar"), ("dekamarkt", "dekamarkt"), ("deka", "dekamarkt"),
    ("poiesz", "poiesz"), ("hoogvliet", "hoogvliet"), ("kruidvat", "kruidvat"), ("etos", "etos"),
    ("trekpleister", "trekpleister"), ("action", "action"), ("ekoplaza", "ekoplaza"), ("gall", "gall"),
    ("amazing oriental", "amazing"), ("nettorama", "nettorama"), ("boni", "boni"), ("boon", "boons"), ("da ", "da"),
]


def brand_of(tags):
    b = (tags.get("brand") or tags.get("name") or "").strip().lower() + " "
    if "to go" in b:  # AH to go en Jumbo City-achtige winkeltjes hebben andere prijzen dan de gewone supermarkt
        return ""
    for prefix, sid in BRANDS:
        if b.startswith(prefix):
            return sid
    return ""


def fetch():
    errors, data = [], None
    for url in OVERPASS:
        try:
            r = requests.get(url + "?data=" + quote(QUERY), headers={"User-Agent": USER_AGENT, "Accept": "*/*"}, timeout=240)
            if r.ok:
                data = r.json()
                break
            errors.append(f"{url.split('/')[2]}: {r.status_code}")
        except (requests.RequestException, ValueError) as e:
            errors.append(f"{url.split('/')[2]}: {type(e).__name__}")
    if data is None:
        raise RuntimeError("; ".join(errors))
    out = []
    for e in data.get("elements", []):
        t = e.get("tags") or {}
        sid = brand_of(t)
        lat = e.get("lat") or (e.get("center") or {}).get("lat")
        lon = e.get("lon") or (e.get("center") or {}).get("lon")
        if not sid or lat is None or lon is None:
            continue
        street = " ".join(x for x in (t.get("addr:street"), t.get("addr:housenumber")) if x)
        place = ", ".join(x for x in (street, t.get("addr:city")) if x)
        out.append([sid, round(lat, 5), round(lon, 5), t.get("branch") or "", place, t.get("opening_hours") or ""])
    return out


def update(out_dir):
    path = os.path.join(out_dir, NAME)
    prev = None
    site = os.environ.get("SITE_URL", "")
    if site:
        try:
            r = requests.get(site.rstrip("/") + "/" + NAME, timeout=60)
            prev = r.json() if r.ok else None
        except (requests.RequestException, ValueError):
            prev = None
    data, err = prev, ""
    if not prev or (date.today().weekday() == 0 and prev.get("date") != date.today().isoformat()):
        try:
            data = {"date": date.today().isoformat(), "bron": "© OpenStreetMap-bijdragers (ODbL)", "w": fetch()}
            log(f"winkels: {len(data['w'])} filialen opgehaald")
        except Exception as e:
            err = str(e)[:200]
            log(f"winkels: ophalen mislukt ({err}), vorige lijst gebruikt")
    if data:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        return f"{len(data['w'])} filialen (lijst van {data.get('date', '?')})"
    return f"geen filialenlijst ({err or 'onbekende fout'})"
