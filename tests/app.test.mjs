// Harde controles op de app. Gaat hier iets mis, dan mag de app niet online.
//   node tests/app.test.mjs
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import {fileURLToPath} from "node:url";

const SITE=path.join(path.dirname(fileURLToPath(import.meta.url)),"..","site"),lees=f=>fs.readFileSync(path.join(SITE,f),"utf8"),fout=[];
const zeg=(ok,tekst)=>{console.log((ok?"goed  ":"FOUT  ")+tekst);if(!ok)fout.push(tekst)};
const html=lees("index.html");

// 1. Elk stukje JavaScript moet te lezen zijn
const stukken=[...html.matchAll(/<script(?![^>]*\bsrc=)(?![^>]*json)[^>]*>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
for(const [n,js] of [...stukken.map((x,k)=>["index.html, deel "+(k+1),x]),...["sw.js","scan-lezer.js","bon/bon.js","foto/lezer.js"].filter(f=>fs.existsSync(path.join(SITE,f))).map(f=>[f,lees(f)])]){
 if(/^\s*(?:import|export)\b/m.test(js))continue;
 try{new vm.Script(js);zeg(true,"code klopt: "+n)}catch(e){zeg(false,`code klopt niet: ${n}: ${e.message}`)}}

// 2. Oudere telefoons (iPhone met iOS 16.3 en ouder): een "lookbehind" in een zoekpatroon laat de hele app niet starten
for(const f of ["index.html","sw.js","scan-lezer.js","bon/bon.js","foto/lezer.js","winkels.html","hulpverleners.html","privacy.html"]){if(!fs.existsSync(path.join(SITE,f)))continue;
 const t=lees(f);zeg(!/\(\?<[!=]/.test(t.replace(/try\{[^{}]*\}catch/g,"")),"geen lookbehind in "+f);   // in een try mag het, dan is er een reserve
 if(f.endsWith(".html"))zeg(!/light-dark\(/.test(t),"geen light-dark() in "+f)}

// 3. Vertalingen: elke regel heeft zes talen, geen lege
const talen=[...html.matchAll(/^\["(?:[^"\\]|\\.)+",.*\],?$/gm)].map(m=>{try{return JSON.parse(m[0].replace(/,$/,""))}catch{return null}}).filter(x=>x&&x.length>3&&x.every(y=>typeof y=="string"));
const scheef=talen.filter(x=>x.length!=6||x.some(y=>!y.trim()));zeg(talen.length>300,talen.length+" vertaalde teksten gevonden");zeg(!scheef.length,"elke tekst staat in zes talen"+(scheef.length?": "+scheef.slice(0,3).map(x=>x[0]).join(" | "):""));
const woorden=lees("boodschappen.txt").split("\n").filter(x=>x.trim()&&x[0]!="#"),kort=woorden.filter(x=>x.split("|").length!=6);zeg(woorden.length>300&&!kort.length,`woordenboek: ${woorden.length} regels met zes talen`+(kort.length?", fout: "+kort[0]:""));

// 4. Bestanden waar de app naar verwijst bestaan ook echt
const verw=new Set([...html.matchAll(/(?:src|href)="((?!https?:|data:|mailto:|#|\$)[^"$?#]+)/g)].map(m=>m[1]).filter(x=>/\.\w{2,12}$/.test(x)));
// Pagina's zonder .html erachter: zo heten ze op de site (met .html stuurt Cloudflare je door)
const GEMAAKT=["supermarktprijzen","en","tr","ar","pl","uk"];   // maakt scraper/pagina.mjs bij het publiceren (zie tests/pagina.test.mjs)
for(const f of verw)zeg(fs.existsSync(path.join(SITE,f)),"bestaat: "+f);
for(const p of ["index.html","winkels.html","hulpverleners.html","privacy.html"])for(const [,f] of lees(p).matchAll(/href="([a-z][a-z-]+)(?:#[^"]*)?"/g))if(!GEMAAKT.includes(f))zeg(fs.existsSync(path.join(SITE,f+".html")),`bestaat: ${f} (link in ${p})`);
const bron=["winkels","hulpverleners","privacy"].filter(f=>!lees(f+".html").includes(`rel="canonical" href="https://spaarmand.nl/${f}"`));zeg(!bron.length,"elke pagina noemt zijn eigen adres"+(bron.length?", fout: "+bron:""));

// 5. Nooit geheime sleutels in een openbaar bestand
const geheim=/\b(?:sb_secret_\w+|service_role|re_[A-Za-z0-9]{20,}|apify_api_\w+|gh[pous]_[A-Za-z0-9]{30,})\b/;
for(const f of fs.readdirSync(SITE).filter(f=>/\.(?:html|js|txt|json|webmanifest)$/.test(f)))if(geheim.test(lees(f)))zeg(false,"geheime sleutel in "+f);
zeg(true,"geen geheime sleutels gevonden");

console.log(fout.length?`\n${fout.length} fout(en)`:"\nAlles goed");process.exit(fout.length?1:0);
