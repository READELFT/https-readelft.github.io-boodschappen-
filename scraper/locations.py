"""Supermarktfilialen in Nederland uit OpenStreetMap (© OpenStreetMap-bijdragers, ODbL).

Eén keer per week opgehaald (maandag), of als er nog geen lijst is. Anders gebruiken we de lijst van de website.
"""
import json
import os
from datetime import date
from urllib.parse import quote

import requests

from .common import USER_AGENT, log

OVERPASS = os.environ.get("OVERPASS_URL", "https://overpass-api.de/api/interpreter")
QUERY = '[out:json][timeout:180];area["ISO3166-1"="NL"][admin_level=2]->.nl;nwr["shop"="supermarket"](area.nl);out center tags;'
NAME = "winkels.json"

# merknaam in OpenStreetMap -> winkelcode in de app (op volgorde: langste eerst)
BRANDS = [
    ("albert heijn", "ah"), ("ah ", "ah"), ("jumbo", "jumbo"), ("aldi", "aldi"), ("lidl", "lidl"), ("plus", "plus"),
    ("spar", "spar"), ("dirk", "dirk"), ("vomar", "vomar"), ("dekamarkt", "dekamarkt"), ("deka", "dekamarkt"),
    ("poiesz", "poiesz"), ("hoogvliet", "hoogvliet"),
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
    r = requests.get(OVERPASS + "?data=" + quote(QUERY), headers={"User-Agent": USER_AGENT, "Accept": "*/*"}, timeout=240)
    r.raise_for_status()
    out = []
    for e in r.json().get("elements", []):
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
    data = prev
    if date.today().weekday() == 0 or not prev:
        try:
            data = {"date": date.today().isoformat(), "bron": "© OpenStreetMap-bijdragers (ODbL)", "w": fetch()}
            log(f"winkels: {len(data['w'])} filialen opgehaald")
        except Exception as e:
            log(f"winkels: ophalen mislukt ({e}), vorige lijst gebruikt")
    if data:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        return f"{len(data['w'])} filialen (lijst van {data.get('date', '?')})"
    return "geen filialenlijst"
