# Spaarmand

De code achter [spaarmand.nl](https://spaarmand.nl): zie meteen in welke supermarkt je boodschappen het goedkoopst zijn. Gratis, zonder reclame en in zes talen.

## Hoe het werkt

1. **Prijzen ophalen.** Twee keer per dag haalt GitHub de prijzen op van de websites van de winkels en uit openbare bronnen (gepland om 06:17 en 16:17). Elke nacht wordt het hele assortiment nagelopen (gepland om 01:07). GitHub begint vaak een half uur tot een uur later. In de zomer is alles een uur later.
2. **Controleren.** Rare prijzen, dubbele producten en oude prijzen worden eruit gehaald of krijgen een teken. Per winkel wordt een steekproef vergeleken met de echte website.
3. **Online zetten.** De app en de prijzen gaan als losse bestanden naar Cloudflare Pages. Er is geen eigen server.
4. **Vergelijken.** Zoeken en rekenen gebeurt op de telefoon van de bezoeker. Het boodschappenlijstje blijft daar ook staan.

## Wat staat waar

| Map | Wat zit erin |
| --- | --- |
| `site/` | De website. `index.html` is de hele app: scherm, zoeken, vergelijken en vertalingen. |
| `site/boodschappen.txt` | Woordenboek: gewone boodschappen in zes talen. |
| `site/bon/`, `site/foto/`, `site/scan-lezer.js` | Kassabon lezen, product herkennen op een foto en streepjescodes scannen. |
| `site/sw.js` | Zorgt dat de app ook zonder internet werkt. |
| `site/_headers` | Regels voor veiligheid en voor hoelang een bestand bewaard mag blijven. |
| `functions/` | Kleine onderdelen die bij Cloudflare draaien, zoals foto's herkennen. |
| `scraper/` | Haalt prijzen op, controleert ze en zoekt hetzelfde product bij andere winkels. |
| `scraper/huismerk.py` | Schat de prijs van het huismerk van Albert Heijn met hetzelfde product bij Jumbo en Plus. |
| `scraper/verschil.py` | Zet per winkel klaar wat er sinds een paar dagen veranderd is. Een telefoon hoeft dan niet elke dag alle prijzen te downloaden. |
| `scraper/pagina.mjs` | Maakt [spaarmand.nl/supermarktprijzen](https://spaarmand.nl/supermarktprijzen): gewone boodschappen en wat ze vandaag kosten. Ook in het Engels, Turks, Arabisch, Pools en Oekraïens (`/en`, `/tr`, `/ar`, `/pl`, `/uk`). |
| `scraper/vindbaar.py` | Vertelt zoekmachines als Bing dat er iets nieuws op de site staat. |
| `tests/` | Automatische controles. |
| `.github/workflows/` | Wat GitHub vanzelf doet en wanneer. |

## Wat gaat vanzelf

| Naam bij "Actions" | Wanneer | Wat |
| --- | --- | --- |
| Prijzen en aanbiedingen bijwerken | 06:17 en 16:17 | Prijzen ophalen, controleren en online zetten |
| Volledig assortiment ophalen | 01:07 | Alle producten per winkel |
| App snel publiceren | als er iets in `site/` of `functions/` verandert | De nieuwe app online zetten, met de prijzen die er al staan |
| Controle van de code | bij elke wijziging | De tests hieronder |

Alles kan ook met de hand: open **Actions**, kies de naam en tik op **Run workflow**.

## Zelf testen

```bash
node tests/app.test.mjs          # is de code heel, werkt hij op oude telefoons, zijn alle vertalingen er?
node tests/zoeken/test.mjs       # kiest de app nog de goede producten?
node tests/pagina.test.mjs       # klopt de pagina met de prijzen van vandaag?
python -m pytest                 # leest de prijzenophaler de winkels nog goed, en kloppen de schattingen?
```

De zoektest vergelijkt met `tests/zoeken/verwacht.txt`. Verandert een keuze met opzet, lees de verschillen dan na en keur ze goed met `node tests/zoeken/test.mjs bijwerken`.

## Afspraken

- **Winkels bepalen zelf wat mag.** Weert een winkel automatische bezoekers (`robots.txt` of een weigering), dan slaan we die winkel over. We omzeilen niets.
- **Eerlijk vergelijken.** Een oude prijs telt niet mee. Een geschatte prijs krijgt "ongeveer". Een product dat er alleen op lijkt, krijgt "lijkt erop".
- **Geen betaalde plekken.** Winkels kunnen niet hoger in de lijst komen.
- **Geen geheime sleutels in de code.** Die staan alleen bij *Settings > Secrets and variables > Actions*.

## Rechten

© 2026 Spaarmand. Alle rechten voorbehouden. Niets uit dit project mag zonder schriftelijke toestemming worden gekopieerd, gewijzigd of hergebruikt.

Vragen? Mail naar info@spaarmand.nl.
