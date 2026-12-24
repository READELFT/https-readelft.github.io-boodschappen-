// Kan de pagina met de prijzen van vandaag gemaakt worden, en staat er geen onzin op?
//   node tests/pagina.test.mjs
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";

const HIER=path.dirname(fileURLToPath(import.meta.url)),WORTEL=path.join(HIER,".."),map=fs.mkdtempSync(path.join(os.tmpdir(),"spaarmand-"));
let fout=0;const goed=(ok,wat)=>{console.log((ok?"goed  ":"FOUT  ")+wat);if(!ok)fout++};

// een kleine site met de proefprijzen van de zoektest
const {vol}=await import("./zoeken/zoeker.mjs"),d=JSON.parse(fs.readFileSync(path.join(HIER,"zoeken","producten.json"),"utf8"));
fs.mkdirSync(path.join(map,"prijzen"));for(const f of ["index.html","sitemap.xml","boodschappen.txt"])fs.copyFileSync(path.join(WORTEL,"site",f),path.join(map,f));
fs.writeFileSync(path.join(map,"prijzen","index.json"),JSON.stringify({date:"2026-12-24",stores:Object.keys(d).map(id=>({id,n:id[0].toUpperCase()+id.slice(1),u:"",f:[`prijzen/${id}-1.json`]}))}));
for(const [id,l] of Object.entries(d))fs.writeFileSync(path.join(map,"prijzen",id+"-1.json"),JSON.stringify(l.map(r=>[0,...vol(r).slice(1)])));

console.log(execFileSync("node",[path.join(WORTEL,"scraper","pagina.mjs"),map],{encoding:"utf8"}).trim());
const h=fs.readFileSync(path.join(map,"supermarktprijzen.html"),"utf8"),tekst=h.replace(/<(script|style)[\s\S]*?<\/\1>/g," ").replace(/<[^>]+>/g," ").replace(/\s+/g," ");
const n=(h.match(/<details /g)||[]).length,ids=[...h.matchAll(/ id="([^"]+)"/g)].map(m=>m[1]);
goed(n>=25,`genoeg boodschappen (${n})`);
goed(!/undefined|NaN|\[object|null/.test(tekst),"geen lege of kapotte teksten");
goed(!/€ 0,00/.test(tekst),"geen prijs van nul");
goed(new Set(ids).size==ids.length,"elk blok heeft een eigen naam");
goed(/24 december 2026/.test(tekst),"de datum staat erbij");
goed([..."details summary ul li main table p a".split(" ")].every(t=>(h.match(new RegExp(`<${t}[ >]`,"g"))||[]).length==(h.match(new RegExp(`</${t}>`,"g"))||[]).length),"alle blokken zijn netjes gesloten");
let op=0;for(const m of h.matchAll(/<details [\s\S]*?<\/details>/g)){const p=[...m[0].matchAll(/<li>[\s\S]*?€ ([\d.]+,\d\d)/g)].map(x=>+x[1].replace(",","."));if(p.length<5||p.some((x,i)=>i&&x<p[i-1]))op++}
goed(!op,"bij elke boodschap minstens vijf winkels, van goedkoop naar duur");
goed(/<loc>https:\/\/spaarmand\.nl\/supermarktprijzen<\/loc><lastmod>2026-12-24</.test(fs.readFileSync(path.join(map,"sitemap.xml"),"utf8")),"de datum staat in de sitemap");
// Dezelfde pagina in vijf andere talen: evenveel boodschappen, dezelfde prijzen, en geen Nederlands behalve de namen van de producten
const prijs=x=>[...x.matchAll(/€ [\d.]+,\d\d/g)].map(m=>m[0]).join();
for(const t of ["en","tr","ar","pl","uk"]){const x=fs.readFileSync(path.join(map,t+".html"),"utf8"),zicht=x.replace(/<(script|style)[\s\S]*?<\/\1>/g," ").replace(/<bdi lang="nl">[\s\S]*?<\/bdi>/g," ").replace(/<nav[\s\S]*?<\/nav>/," ").replace(/<[^>]+>/g," ");
 goed((x.match(/<details /g)||[]).length==n&&prijs(x)==prijs(h)&&!/undefined|NaN|\[object|null/.test(zicht),`${t}: dezelfde boodschappen en prijzen`);
 const over=zicht.match(/\b(?:de|het|een|van|voor|met|bij|winkels?|prijzen|boodschappen|stuks?|liter|kilo|rollen|verpakking|Bekijk|goedkoopst|brood|melk|kaas)\b/g)||[],fouten=over.filter(w=>!(w=="kilo"&&/en|tr/.test(t))&&!(w=="de"&&t=="tr"));goed(!fouten.length,`${t}: geen Nederlands`+(fouten.length?", maar wel: "+[...new Set(fouten)]:""));
 goed(x.includes(`<html lang="${t}"`)&&x.includes(`rel="canonical" href="https://spaarmand.nl/${t}"`)&&(x.match(/rel="alternate" hreflang=/g)||[]).length==7,`${t}: zoekmachines weten welke taal dit is`)}
fs.rmSync(map,{recursive:true});
if(fout){console.log(fout+" fout");process.exit(1)}console.log("Alles goed");
