"""Controle na een run: stuurt een mail naar info@spaarmand.nl als er iets mis lijkt.

Vergelijkt de nieuwe site/status.json met de vorige versie op de live site. Een mail gaat alleen
als er een probleem is (dus niet elke dag). Versturen gaat via Resend met de geheime sleutel
RESEND_API_KEY uit GitHub Secrets; zonder sleutel wordt alleen gelogd.

Gebruik:  python -m scraper.controle                (na de prijzenrun)
          python -m scraper.controle catalogus      (na het assortiment ophalen)
          python -m scraper.controle mislukt "naam" (als een workflow is mislukt)
"""
import base64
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


# Een getekende appel van 3 kB. Daarmee vragen we twee keer per dag of "Maak een foto" het nog doet.
PROEFFOTO = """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"""


def problems_foto(site="https://spaarmand.nl"):
    """Werkt het herkennen van een foto nog (functions/api/foto.js)? Cloudflare kan een AI-model stoppen, en dan merken wij het anders niet."""
    try:
        r = requests.post(site + "/api/foto", headers={"Origin": site}, timeout=30,
                          files={"foto": ("foto.jpg", base64.b64decode(PROEFFOTO), "image/jpeg")})
        d = r.json()
    except (requests.RequestException, ValueError):
        return ["foto maken: de server geeft geen goed antwoord. De telefoon van de gebruiker kan de foto nog wel zelf lezen."]
    log(f"Foto maken: status {r.status_code}, antwoord {json.dumps(d, ensure_ascii=False)[:200]}")
    if d.get("fout") == "op":
        return ["foto maken: de gratis AI is op voor vandaag (dat zijn ongeveer 1.000 foto's). Vanaf 01:00 werkt hij weer. Tot die tijd leest de telefoon zelf."]
    if d.get("fout") and d["fout"] != "druk":
        return [f"foto maken: de AI doet het niet ({d['fout']}). De telefoon van de gebruiker kan de foto nog wel zelf lezen."]
    return []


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
    found += problems_foto()
    if found:
        send("Spaarmand: let op bij de prijzen", found)
    else:
        log("Prijzen: alles in orde, geen mail nodig.")


if __name__ == "__main__":
    main(sys.argv[1:])
