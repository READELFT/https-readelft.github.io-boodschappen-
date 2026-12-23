"""Controle na een run: stuurt een mail naar info@spaarmand.nl als er iets mis lijkt.

Vergelijkt de nieuwe site/status.json met de vorige versie op de live site. Een mail gaat alleen
als er een probleem is (dus niet elke dag). Versturen gaat via Resend met de geheime sleutel
RESEND_API_KEY uit GitHub Secrets; zonder sleutel wordt alleen gelogd.

Gebruik:  python -m scraper.controle                (na de prijzenrun)
          python -m scraper.controle catalogus      (na het assortiment ophalen)
          python -m scraper.controle mislukt "naam" (als een workflow is mislukt)
"""
import glob
import json
import os
import subprocess
import sys
import time

import requests

from .common import log, previous

SITE = os.path.join(os.path.dirname(__file__), "..", "site")
TO = os.environ.get("CONTROLE_AAN", "info@spaarmand.nl")
FROM = os.environ.get("CONTROLE_VAN", "Spaarmand controle <noreply@spaarmand.nl>")
BAD_WORDS = ("fout", "overgeslagen", "gestopt", "gaf status", "niet toe", "dagen niet gelezen")
IGNORE = ("geen aanbiedingen online", "alleen folder")   # vaste meldingen, geen probleem


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def problems_prices(new, old):
    out = []
    if not new:
        return ["Er is geen status.json gemaakt: de prijzenrun is waarschijnlijk halverwege gestopt."]
    bad = lambda t: any(w in str(t).lower() for w in BAD_WORDS) and not any(w in str(t).lower() for w in IGNORE)
    old_s = (old or {}).get("stores") or {}
    for store, text in (new.get("stores") or {}).items():
        if store.startswith("assortiment"):   # daar kijkt problems_catalogus elke nacht al naar
            continue
        if bad(text) and not bad(old_s.get(store, "")):   # alleen nieuwe problemen, geen dagelijkse herhaling
            out.append(f"{store}: {text}")
    now_c, old_c = new.get("producten") or {}, (old or {}).get("producten") or {}
    for store, before in old_c.items():
        after = now_c.get(store, 0)
        if before >= 50 and after < before * 0.6:
            out.append(f"{store}: aantal producten gedaald van {before} naar {after}")
    now_d, old_d = new.get("aanbiedingen") or {}, (old or {}).get("aanbiedingen") or {}
    for store, before in old_d.items():
        after = now_d.get(store, 0)
        if before >= 20 and after < before * 0.4:
            out.append(f"{store}: aantal aanbiedingen gedaald van {before} naar {after}")
    for sleutel, wat in (("zelfde product", "producten bij meer winkels herkend"), ("barcodes", "barcodes bekend")):
        nu, eerst = ((str((x or {}).get("stores", {}).get(sleutel, "")).split() or ["0"])[0] for x in (new, old))
        if nu.isdigit() and eerst.isdigit() and int(nu) < int(eerst) * 0.6:
            out.append(f"{sleutel}: nog maar {nu} {wat} (eerst {eerst})")
    return out


def problems_catalogus(nu=None):
    """Wat ging er vannacht mis bij het lezen van de winkels? Eén gemiste nacht is niet erg: dan houden we de prijzen van gisteren.
    Daarom pas een mail na drie dagen, en daarna één keer per week."""
    nu, out = nu or time.time(), []
    for path in sorted(glob.glob(os.path.join(SITE, "catalogus", "*.json"))):
        store = os.path.basename(path)[:-5]
        d = _load(path) or {}
        note, items = str(d.get("note", "")), d.get("items") or {}
        old = previous(f"catalogus/{store}.json") or {}
        n, before = len(items), len(old.get("items") or {})
        if n == 0:
            if before:   # al eerder leeg (zoals Ekoplaza)? dan niet elke nacht opnieuw mailen
                out.append(f"{store}: geen producten gevonden ({note})")
            continue
        if before >= 100 and n < before * 0.6:
            out.append(f"{store}: aantal producten gedaald van {before} naar {n} ({note})")
        dagen = (nu - max(x.get("t") or 0 for x in items.values())) / 86400
        if dagen >= 3 and int(dagen) % 7 == 3:
            out.append(f"{store}: al {int(dagen)} dagen niet gelezen ({note})")
        proef, k, ok = d.get("proef") or {}, d.get("kwaliteit") or {}, old.get("kwaliteit") or {}
        if proef.get("d") == d.get("date") and proef.get("fout", 0) >= 3 and proef["fout"] > 0.2 * (proef["fout"] + proef.get("goed", 0)):
            vb = "; ".join(f"{a}: wij {b:.2f}, winkel {c:.2f}" for a, b, c in (proef.get("vb") or [])[:4])
            out.append(f"{store}: {proef['fout']} van de {proef['fout'] + proef.get('goed', 0)} nagekeken prijzen klopten niet ({vb})")
        if ok.get("volledig") and k and not k.get("volledig") and dagen < 3:
            out.append(f"{store}: niet meer compleet ({note})")
    return out


def maak_top100():
    """Laat de zoekcode van de app de meest gekochte boodschappen opzoeken (scraper/top100.mjs, met Node)."""
    try:
        r = subprocess.run(["node", os.path.join(os.path.dirname(__file__), "top100.mjs"), SITE],
                           capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as e:
        log(f"Top 100: controle kon niet draaien ({e})")
        return False
    log("Top 100 boodschappen:\n" + (r.stdout or r.stderr)[-3000:])
    return r.returncode == 0


def problems_top100(new, old):
    """Alleen nieuwe fouten sinds de vorige run, zodat er niet elke dag dezelfde mail komt."""
    if not new or not old:
        return []
    out = []
    before = {(w, q) for w, q, _ in old.get("fout", [])}
    fresh = [f"{w}: bij '{q}' komt nu '{n}' als eerste" for w, q, n in new.get("fout", []) if (w, q) not in before]
    if len(fresh) >= 3:
        out += fresh[:15]
    for store, o in (old.get("winkels") or {}).items():
        n = (new.get("winkels") or {}).get(store)
        if n and o["goed"] >= 40 and n["goed"] < o["goed"] - 10:
            out.append(f"{store}: van de {new.get('woorden')} gewone boodschappen vindt de app er nog {n['goed']} (eerst {o['goed']})")
    return out


def send(subject, lines):
    run = os.environ.get("RUN_URL", "")
    body = "Hallo,\n\nDe automatische controle van Spaarmand zag het volgende:\n\n" + \
        "\n".join(f"• {x}" for x in lines) + \
        (f"\n\nBekijk de run: {run}" if run else "") + \
        "\n\nTip: plak deze mail in je gesprek met Claude, dan zoeken we samen uit wat er mis is.\n\n— Spaarmand controle"
    log(subject)
    log(body)
    key = os.environ.get("RESEND_API_KEY")
    if not key:
        log("(geen RESEND_API_KEY ingesteld: alleen gelogd, geen mail verstuurd)")
        return
    r = requests.post("https://api.resend.com/emails", timeout=30,
                      headers={"Authorization": f"Bearer {key}"},
                      json={"from": FROM, "to": [TO], "subject": subject, "text": body})
    log(f"mail: status {r.status_code}")


def main(argv):
    mode = argv[0] if argv else "prijzen"
    if mode == "mislukt":
        name = argv[1] if len(argv) > 1 else "een workflow"
        send(f"Spaarmand: '{name}' is mislukt", [f"De workflow '{name}' is niet goed afgerond. De website blijft gewoon werken met de vorige gegevens."])
        return
    if mode == "catalogus":
        found = problems_catalogus()
        if found:
            send("Spaarmand: let op bij het assortiment", found)
        else:
            log("Assortiment: alles in orde, geen mail nodig.")
        return
    found = problems_prices(_load(os.path.join(SITE, "status.json")), previous("status.json"))
    if maak_top100():
        found += problems_top100(_load(os.path.join(SITE, "top100.json")), previous("top100.json"))
    else:
        found.append("De controle van de gewone boodschappen kon niet draaien.")
    if found:
        send("Spaarmand: let op bij de prijzen", found)
    else:
        log("Prijzen: alles in orde, geen mail nodig.")


if __name__ == "__main__":
    main(sys.argv[1:])
