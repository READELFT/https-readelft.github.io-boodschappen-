"""Vertelt zoekmachines dat er iets nieuws op de site staat, via IndexNow (Bing en andere zoekmachines). Gratis en zonder account.

De sleutel is geen geheim: hij staat gewoon op de site (site/<sleutel>.txt). Zo zien de zoekmachines dat het bericht echt van spaarmand.nl komt.
Google doet hier niet aan mee. Die leest site/sitemap.xml, en daar kun je de site zelf aanmelden: https://search.google.com/search-console

Gebruik:  python3 scraper/vindbaar.py              (alle pagina's uit de sitemap)
          python3 scraper/vindbaar.py prijzen      (alleen de pagina's die elke dag veranderen)
"""
import glob
import json
import os
import re
import sys
import urllib.error
import urllib.request

SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site")
ADRES = "https://api.indexnow.org/indexnow"


def bericht(site=SITE, alleen_prijzen=False):
    """Wat we sturen: de sleutel en de adressen uit de sitemap."""
    sleutels = [os.path.basename(f)[:-4] for f in glob.glob(os.path.join(site, "*.txt")) if re.fullmatch(r"[0-9a-f]{32}\.txt", os.path.basename(f))]
    if not sleutels:
        raise ValueError("geen sleutelbestand gevonden in de map site")
    with open(os.path.join(site, "sitemap.xml"), encoding="utf-8") as f:
        urls = re.findall(r"<loc>([^<]+)</loc>[^\n]*?<changefreq>(\w+)</changefreq>", f.read())
    urls = [u for u, hoe_vaak in urls if hoe_vaak == "daily" or not alleen_prijzen]
    host = urls[0].split("/")[2]
    return {"host": host, "key": sleutels[0], "keyLocation": f"https://{host}/{sleutels[0]}.txt", "urlList": urls}


def main(argv):
    b = bericht(alleen_prijzen="prijzen" in argv)
    req = urllib.request.Request(ADRES, json.dumps(b).encode(), {"Content-Type": "application/json; charset=utf-8", "User-Agent": "Spaarmand"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            print(f"{len(b['urlList'])} adressen doorgegeven aan de zoekmachines (antwoord {r.status})")
    except (urllib.error.URLError, OSError) as e:   # alleen voor de vindbaarheid: de site werkt gewoon door
        print(f"doorgeven aan de zoekmachines lukte niet: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
