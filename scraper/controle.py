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
import sys

import requests

from .common import log, previous

SITE = os.path.join(os.path.dirname(__file__), "..", "site")
TO = os.environ.get("CONTROLE_AAN", "info@spaarmand.nl")
FROM = os.environ.get("CONTROLE_VAN", "Spaarmand controle <noreply@spaarmand.nl>")
BAD_WORDS = ("fout", "overgeslagen", "gestopt", "gaf status", "niet toe")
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
    return out


def problems_catalogus():
    out = []
    for path in sorted(glob.glob(os.path.join(SITE, "catalogus", "*.json"))):
        store = os.path.basename(path)[:-5]
        d = _load(path) or {}
        note = str(d.get("note", ""))
        n = len(d.get("items") or {})
        old = previous(f"catalogus/{store}.json") or {}
        before = len(old.get("items") or {})
        if "gestopt" in note:
            out.append(f"{store}: {note}")
        elif n == 0 and before:   # al eerder leeg (zoals Ekoplaza)? dan niet elke nacht opnieuw mailen
            out.append(f"{store}: geen producten gevonden ({note})")
        elif before >= 100 and n < before * 0.6:
            out.append(f"{store}: aantal producten gedaald van {before} naar {n}")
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
    if found:
        send("Spaarmand: let op bij de prijzen", found)
    else:
        log("Prijzen: alles in orde, geen mail nodig.")


if __name__ == "__main__":
    main(sys.argv[1:])
