// De zoekcode van de app (zie scraper/zoeker.mjs) met de proefprijzen uit producten.json.
import fs from "node:fs";
import path from "node:path";
import {fileURLToPath} from "node:url";
import {zoeker} from "../../scraper/zoeker.mjs";
export {zoeker,leesPrijzen} from "../../scraper/zoeker.mjs";

export const HIER=path.dirname(fileURLToPath(import.meta.url));
export const WINKELS=["ah","jumbo","plus","dirk","lidl","aldi","hoogvliet","dekamarkt","vomar","spar","poiesz"];

// In producten.json staat per product: naam, prijs, maat, prijs per kilo of liter, eenheid, actiecode, actietekst, versheid, afdeling, groep
export const kort=r=>{const u=[r[1],r[2],r[3]||"",r[6]||0,r[7]||"",r[8]||0,r[9]||"",r[13]||0,r[14]||"",r[15]||0];while(!u[u.length-1])u.pop();return u};
export const vol=r=>["",r[0],r[1],r[2]||"","",0,r[3]||0,r[4]||"",r[5]||0,r[6]||"","","","",r[7]||0,r[8]||"",r[9]||0];
export const proefzoeker=()=>{const d=JSON.parse(fs.readFileSync(path.join(HIER,"producten.json"),"utf8"));return zoeker(Object.fromEntries(Object.entries(d).map(([id,l])=>[id,l.map(vol)])))};
export const naam=k=>k?(k.lijkt?"~":"")+k.rij[1]+" "+k.rij[2]:"-";
