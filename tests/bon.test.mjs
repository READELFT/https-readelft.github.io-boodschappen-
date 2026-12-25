// Leest het antwoord van de AI over een kassabon goed uit (functions/api/bon.js)
import { lees } from "../functions/api/bon.js";
let fout = 0;
const gelijk = (naam, a, b) => { const ok = JSON.stringify(a) == JSON.stringify(b); console.log(ok ? "goed " : "FOUT ", naam, ok ? "" : JSON.stringify(a)); if (!ok) fout++; };
const ah = lees("SHOP|ALBERT HEIJN\nDATE|24-12-2026\nITEM|KIPFILET|2|5,00\nITEM|MELK|1|1.29\nDEPOSIT|+STATIEGELD|0,15\nDISCOUNT|BONUS KIPFILET|-1.25\nDISCOUNT|BONUS MELK|0.30\nDISCOUNT|UW VOORDEEL|1.55\nTOTAL|TOTAAL|4.89");
gelijk("statiegeld met naam ervoor", ah.statiegeld, .15);
gelijk("uw voordeel telt niet dubbel", ah.korting, [["BONUS KIPFILET", 1.25], ["BONUS MELK", .3]]);
gelijk("totaal met naam ervoor", ah.totaal, 4.89);
gelijk("datum", ah.datum, "2026-12-24");
gelijk("alleen een voordeelregel blijft staan", lees("DISCOUNT|VOORDEEL|1.00").korting, [["VOORDEEL", 1]]);
const j = lees("ITEM|STATIEGELD|1|0.15\nITEM|RETOUR EMBALLAGE|1|-1.50\nITEM|2E HALVE PRIJS|1|-1.05\nITEM|COLA|1|?\nDEPOSIT|0.25");
gelijk("statiegeld tussen de producten", j.statiegeld, -1.1);
gelijk("korting tussen de producten", j.korting, [["2E HALVE PRIJS", 1.05]]);
gelijk("onleesbaar bedrag wordt nul, niet verzonnen", j.regels, [["COLA", 1, 0]]);
gelijk("geen bon", lees("GEEN").regels, []);
if (fout) process.exit(1);
console.log("Alles goed");
