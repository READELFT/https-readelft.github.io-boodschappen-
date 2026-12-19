# Boodschappenvergelijker

Een eenvoudige app die laat zien in welke supermarkt je boodschappen het goedkoopst zijn, **met de aanbiedingen van deze week**.
Elke ochtend haalt GitHub automatisch de nieuwste prijzen en aanbiedingen op en zet de app online.

## Zo zet je het online (eenmalig, ongeveer 10 minuten)

1. **Maak een gratis account** op <https://github.com> (als je dat nog niet hebt).
2. **Maak een nieuwe repository:** klik rechtsboven op **+** → **New repository**. Geef hem een naam, bijvoorbeeld `boodschappen`, kies **Public** en klik **Create repository**.
3. **Zet de bestanden erin:** klik op **uploading an existing file** en sleep alle bestanden en mappen uit deze zip erin (dus `scraper`, `site`, `tests`, `.github`, `README.md`, `requirements.txt`). Klik **Commit changes**.
   - Let op: de map `.github` is soms verborgen op je computer. Zie je hem niet? Maak dan in GitHub met **Add file → Create new file** een bestand met de naam `.github/workflows/prijzen.yml` en plak daar de inhoud van dat bestand in.
4. **Zet de website aan:** maak een gratis account bij Cloudflare. Zet bij GitHub onder **Settings → Secrets and variables → Actions** twee geheimen: `CLOUDFLARE_API_TOKEN` (een API-token met het recht *Cloudflare Pages: Edit*) en `CLOUDFLARE_ACCOUNT_ID`.
5. **Eerste keer starten:** ga naar **Actions** → **Prijzen en aanbiedingen bijwerken** → **Run workflow**. Dit duurt 15 tot 30 minuten.
6. Klaar! Je app staat op `https://spaarmand.pages.dev/` en, als je je domein koppelt, op `https://spaarmand.nl/`. Daarna wordt hij twee keer per dag vanzelf bijgewerkt.

Tip: open de link op je telefoon en kies **Zet op beginscherm**. Dan werkt hij als een gewone app.

## Waar komen de prijzen vandaan?

| Wat | Bron |
|---|---|
| Gewone prijzen (AH, Jumbo, Lidl, Plus, Dirk, Hoogvliet, DekaMarkt, Spar, Vomar, Poiesz) | Open data van [Checkjebon.nl](https://www.checkjebon.nl) (MIT-licentie) |
| Aanbiedingen Albert Heijn | Via Apify (gratis tegoed, elke maandag ~1.200 bonusproducten). Zet je Apify-sleutel als geheim `APIFY_TOKEN` in GitHub. |
| Aanbiedingen Jumbo | jumbo.com/producten/alle-aanbiedingen |
| Aanbiedingen Dirk | dirk.nl/aanbiedingen |
| Aanbiedingen Plus, Hoogvliet, DekaMarkt, Aldi | hun aanbiedingenpagina, gelezen met een echte browser |
| Lidl, Spar | Geen: hun acties staan alleen in de folder of per winkel. Zelf invullen kan in de app. |
| Kruidvat, Trekpleister | Productpagina's via hun sitemap (drogisterij-boodschappen), één keer per week |
| Action | Weekactie + categorieën eten, verzorging, schoonmaak, huisdieren |
| Ekoplaza, Gall & Gall, Amazing Oriental | Hun aanbiedingenpagina |
| Nettorama, Boni, Boon's Markt, DA, Etos, HEMA | Alleen de folder (link in de app) |

In `site/status.json` zie je na elke run hoeveel aanbiedingen er per winkel zijn gevonden, of waarom een winkel is overgeslagen.

## Netjes scrapen

- Alleen openbare pagina's die iedereen in de browser kan zien. Geen inlog, geen verborgen app-koppelingen.
- `robots.txt` van elke winkel wordt gecontroleerd en gevolgd.
- Rustig tempo: standaard 1,5 seconde tussen verzoeken (`SCRAPER_DELAY`).
- Weigert een winkel ons (status 401/403/429), dan stopt de scraper voor die winkel en probeert hij het niet op een andere manier.
- Lees de gebruiksvoorwaarden van de supermarkten voordat je de app openbaar deelt. Voor eigen gebruik is dit doorgaans geen probleem, maar dit is geen juridisch advies.

## Als het niet werkt

Supermarkten veranderen soms hun website. Dan vindt de scraper voor die winkel 0 aanbiedingen. De app blijft gewoon werken met de normale prijzen.
De code per winkel staat in `scraper/stores.py`. Op je eigen computer testen:

```
pip install -r requirements.txt
python -m playwright install chromium
python -m scraper.run jumbo      # alleen Jumbo
```

Het resultaat komt in `site/prices.json`. Open daarna `site/index.html` via een kleine webserver: `python -m http.server -d site`.


---
© Spaarmand. Alle rechten voorbehouden. Niets uit dit project mag zonder toestemming worden gekopieerd of hergebruikt.
