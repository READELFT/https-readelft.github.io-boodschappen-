// Maakt supermarktprijzen.html: wat kosten gewone boodschappen vandaag, per winkel?
// Een gewone pagina zonder app, zodat zoekmachines hem kunnen lezen en hij ook zonder JavaScript werkt.
// De producten kiest dezelfde zoekcode als de app, dus de pagina en de app zeggen altijd hetzelfde.
// Gebruik: node scraper/pagina.mjs [map van de site]   (in de map moeten index.html en prijzen/ staan)
import fs from "node:fs";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {SITE as HIER,zoeker,leesPrijzen} from "./zoeker.mjs";

const WINKELS=["ah","aldi","dekamarkt","dirk","hoogvliet","jumbo","lidl","plus","poiesz","spar","vomar"];
const KLEUR={ah:"#0079ad",aldi:"#00968f",dekamarkt:"#f39200",dirk:"#d6001c",hoogvliet:"#7a3db8",jumbo:"#e6b400",lidl:"#0050aa",plus:"#5a9e3a",poiesz:"#b5651d",spar:"#00843d",vomar:"#e5007d"};
// [kopje, [[zoekwoord, naam op de pagina, hoeveelheid, m = ml, g = gram, s = stuks, hoe we de hoeveelheid schrijven]]]
const GROEPEN=[
 ["Zuivel en eieren",[["halfvolle melk","Halfvolle melk",1000,"m","1 liter"],["karnemelk","Karnemelk",1000,"m","1 liter"],["yoghurt","Yoghurt",1000,"m","1 liter"],["kwark","Kwark",1000,"g","1 kilo"],["vla","Vla",1000,"m","1 liter"],
  ["roomboter","Roomboter",250,"g","250 gram"],["margarine","Margarine",500,"g","500 gram"],["jonge kaas","Jonge kaas",400,"g","400 gram"],["eieren","Eieren",6,"s","6 stuks"]]],
 ["Brood en beleg",[["volkoren brood","Volkorenbrood",1,"s","1 heel brood"],["wit brood","Wit brood",1,"s","1 heel brood"],["crackers","Crackers",250,"g","250 gram"],["pindakaas","Pindakaas",600,"g","600 gram"],["hagelslag","Hagelslag",600,"g","600 gram"],["jam","Jam",450,"g","450 gram"]]],
 ["Groente en fruit",[["aardappelen","Aardappelen",3000,"g","3 kilo"],["uien","Uien",1000,"g","1 kilo"],["wortels","Wortels",1000,"g","1 kilo"],["komkommer","Komkommer",1,"s","1 stuk"],["tomaten","Tomaten",500,"g","500 gram"],["broccoli","Broccoli",500,"g","500 gram"],
  ["paprika","Paprika",1,"s","1 stuk"],["appels","Appels",1000,"g","1 kilo"],["bananen","Bananen",1000,"g","1 kilo"],["sinaasappels","Sinaasappels",2000,"g","2 kilo"]]],
 ["Vlees en vis",[["kipfilet","Kipfilet",500,"g","500 gram"],["gehakt","Gehakt",500,"g","500 gram"],["rookworst","Rookworst",225,"g","225 gram"],["vissticks","Vissticks",450,"g","450 gram"],["tonijn","Tonijn in blik",160,"g","160 gram"]]],
 ["Voorraadkast",[["rijst","Rijst",1000,"g","1 kilo"],["macaroni","Macaroni",500,"g","500 gram"],["spaghetti","Spaghetti",500,"g","500 gram"],["pastasaus","Pastasaus",500,"g","500 gram"],["bloem","Tarwebloem",1000,"g","1 kilo"],["suiker","Suiker",1000,"g","1 kilo"],
  ["zonnebloemolie","Zonnebloemolie",1000,"m","1 liter"],["bruine bonen","Bruine bonen",400,"g","400 gram"],["tomatenblokjes","Tomatenblokjes",400,"g","400 gram"],["tomatensoep","Tomatensoep",800,"m","800 ml"]]],
 ["Drinken en snacks",[["koffie","Koffie",500,"g","500 gram"],["cola","Cola",1500,"m","1,5 liter"],["appelsap","Appelsap",1000,"m","1 liter"],["chips","Chips",250,"g","250 gram"]]],
 ["Huishouden en verzorging",[["toiletpapier","Toiletpapier",8,"s","8 rollen"],["afwasmiddel","Afwasmiddel",500,"m","500 ml"],["tandpasta","Tandpasta",125,"m","125 ml"],["shampoo","Shampoo",500,"m","500 ml"]]]];
const MIN_WINKELS=5,MIN_PRODUCTEN=25;

const E=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const eur=v=>"€ "+v.toFixed(2).replace(".",",");
const med=l=>{const s=[...l].sort((a,b)=>a-b),n=s.length;return n%2?s[n>>1]:(s[n/2-1]+s[n/2])/2};
const en=l=>l.length<2?l.join(""):l.slice(0,-1).join(", ")+" en "+l.at(-1);
const maatT=z=>String(z||"").replace(/^per /i,"");

// Per boodschap de winkels, van goedkoop naar duur, omgerekend naar dezelfde hoeveelheid
export function bereken(api,namen){
 const uit=[];
 for(const [kop,lijst] of GROEPEN){const items=[];
  for(const [woord,naam,M,dim,hoeveel] of lijst){const z=api.search(woord),rijen=[];
   api.winkels.forEach((id,k)=>{
    // de eerste keuze van de app; is die prijs mogelijk oud (merkje 1 of 2), dan staat de winkel er niet bij
    const i=(z[k]||[])[0];if(i===undefined||z.mis.has(i)||z.bij?.has(i)||[1,2].includes(api.R(i)[13]))return;
    const r=api.R(i),actie=r[8]&&r[8][0]=="f"&&+r[8].slice(1)<r[2]?+r[8].slice(1):0,p=actie||r[2];let v=z.hv(i);
    if(dim=="s"){if(M==1)v=1;else if(z.dim!="s")v=0}else if(z.dim=="s")v=0;if(!v)return;
    rijen.push({id,winkel:namen[id],naam:r[1],maat:maatT(r[3]),prijs:p,per:p/v*M,anders:Math.abs(v/M-1)>.06,ong:r[13]==3,actie:actie?"aanbieding":r[9]||""})});
   if(rijen.length<MIN_WINKELS)continue;
   // Ver boven de rest: dan is het een ander soort product. Heel goedkoop mag wel (een grote zak aardappelen), behalve als we de prijs niet zelf hebben gelezen.
   const m=med(rijen.map(x=>x.per)),goed=rijen.filter(x=>x.per<1.8*m&&x.per>(x.ong?.55:.25)*m).sort((a,b)=>a.per-b.per||a.winkel.localeCompare(b.winkel));
   if(goed.length>=MIN_WINKELS)items.push({woord,naam,hoeveel,rijen:goed})}
  if(items.length)uit.push({kop,items})}
 return uit}

export function maak(groepen,datum,alleNamen){
 const alle=groepen.flatMap(g=>g.items),d=new Date(datum+"T12:00:00Z"),dag=new Intl.DateTimeFormat("nl-NL",{weekday:"long",day:"numeric",month:"long",year:"numeric",timeZone:"Europe/Amsterdam"}).format(d);
 const winst=new Map();for(const x of alle)for(const r of x.rijen)if(r.per<=x.rijen[0].per+.005){const w=winst.get(r.winkel)||[0,0];w[0]++;w[1]+=r.ong;winst.set(r.winkel,w)}
 const vaak=[...winst].map(([w,[n,o]])=>[w,n,o]).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])),nW=new Set(alle.flatMap(x=>x.rijen.map(r=>r.winkel))).size,geschat=alle.some(x=>x.rijen.some(r=>r.ong));
 const beste=x=>x.rijen.filter(r=>r.per<=x.rijen[0].per+.005);
 const link=w=>"./#zoek="+encodeURIComponent(w);
 const blok=x=>{const b=beste(x),id=x.woord.replace(/ /g,"-");
  return`<details id="${id}"><summary><span class="n">${E(x.naam)} <small>${E(x.hoeveel)}</small></span><span class="p">${b.every(r=>r.ong)?"± ":""}${eur(b[0].per)}</span><span class="w">${E(b.length>3?b.slice(0,3).map(r=>r.winkel).join(", ")+" en meer":en(b.map(r=>r.winkel)))}</span></summary>
<ul>${x.rijen.map(r=>`<li><span class="s"><i style="background:${KLEUR[r.id]}"></i>${E(r.winkel)}</span><b>${r.ong?"± ":""}${eur(r.per)}</b><span class="m">${E(r.naam)}${r.maat&&!r.naam.toLowerCase().replace(/\s/g,"").includes(r.maat.toLowerCase().replace(/\s/g,""))?" · "+E(r.maat):""}${r.anders?` · ${eur(r.prijs)} per ${/^1 kg \(ca/.test(r.maat)?"kilo":"verpakking"}`:""}${r.actie?` · ${E(r.actie)}`:""}</span></li>`).join("")}</ul>
<p><a href="${link(x.woord)}">Bekijk ${E(x.naam.toLowerCase())} in de app</a></p></details>`};
 const zeker=vaak.map(([w,n,o])=>[w,n-o]).filter(x=>x[1]).sort((a,b)=>b[1]-a[1]).slice(0,3),half=vaak.filter(([w,n,o])=>o>n/2&&zeker[0]&&n>=zeker[0][1]),
  wie=zeker.length?`had ${en(zeker.map(([w,n])=>`${E(w)} er ${n}`))} voor de laagste prijs. Kosten twee winkels evenveel, dan tellen ze allebei.${half.map(([w,n])=>` ${E(w)} had er ${n}, maar die prijzen weten we ongeveer.`).join("")}`:"verschilt het per product.",titel=`Supermarktprijzen van vandaag: ${alle.length} gewone boodschappen vergeleken`;
 return`<!DOCTYPE html>
<html lang="nl">
<head>
<meta charset="utf-8">
<link rel="canonical" href="https://spaarmand.nl/supermarktprijzen">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${titel} – Spaarmand</title>
<meta name="description" content="Wat kosten melk, brood, eieren en andere gewone boodschappen vandaag? Vergelijk de prijzen van ${nW} supermarkten. Elke dag bijgewerkt, gratis en zonder reclame.">
<meta name="theme-color" content="#1f5fbf">
<meta property="og:title" content="${titel}">
<meta property="og:description" content="De prijzen van ${nW} supermarkten naast elkaar. Elke dag bijgewerkt.">
<meta property="og:image" content="https://spaarmand.nl/delen.png">
<meta property="og:url" content="https://spaarmand.nl/supermarktprijzen">
<meta property="og:locale" content="nl_NL">
<script type="application/ld+json">${JSON.stringify({"@context":"https://schema.org","@type":"WebPage",name:titel,url:"https://spaarmand.nl/supermarktprijzen",inLanguage:"nl",dateModified:datum,isPartOf:{"@type":"WebSite",name:"Spaarmand",url:"https://spaarmand.nl/"}})}</script>
<link rel="icon" type="image/svg+xml" href="icon.svg">
<link rel="apple-touch-icon" href="icon-180.png">
<link rel="stylesheet" href="letters/letters.css">
<style>
:root{color-scheme:light dark;--bg:#fff;--ink:#16243a;--mut:#4f5d72;--card:#f1f5fb;--line:#d5deeb;--pri:#1f5fbf;--acc:#c2410c;--good:#127a3f;--goodbg:#e8f6ee;font-size:18px}
@media (prefers-color-scheme:dark){:root{--bg:#0e1624;--ink:#eef3fa;--mut:#a9b6c8;--card:#172236;--line:#2a3a55;--pri:#7db1f5;--acc:#ff9a5c;--good:#4fd18b;--goodbg:#10301f}}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:1rem/1.5 "Instrument Sans",system-ui,sans-serif}
h1,h2{font-family:"Sofia Sans Condensed",sans-serif;font-weight:800;line-height:1.05;margin:0}
a{color:var(--pri)}:focus-visible{outline:4px solid var(--acc);outline-offset:2px;border-radius:6px}
.wr{max-width:760px;margin:0 auto;padding:0 clamp(14px,4vw,28px)}
header{background:#1f5fbf;color:#fff;padding:1rem 0 1.6rem}
header .t{display:flex;justify-content:space-between;align-items:center;gap:1rem;margin-bottom:1.2rem}
.logo{display:flex;align-items:center;gap:.5rem;color:#fff;text-decoration:none;font:800 1.3rem/1 "Sofia Sans Condensed",sans-serif}
.logo img{border-radius:9px}
.app{color:#fff;font-weight:700;text-decoration:none;border:2px solid #fff;border-radius:12px;padding:.55rem .9rem}
h1{font-size:clamp(1.9rem,7vw,2.9rem)}header p{margin:.7rem 0 0}
h2{font-size:1.6rem;margin:2.2rem 0 .7rem}
details{border:1.5px solid var(--line);border-radius:14px;margin:.5rem 0;background:var(--card)}
summary{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:.1rem .8rem;padding:.75rem .9rem;cursor:pointer;list-style:none;min-height:3rem}
summary::-webkit-details-marker{display:none}
.n{font-weight:700}.n small{font-weight:500;color:var(--mut);white-space:nowrap}
.p{font:800 1.35rem/1.1 "Sofia Sans Condensed",sans-serif;text-align:right}
.w{grid-column:1/-1;color:var(--good);font-weight:600;font-size:.92rem}.w::after{content:" · bekijk alle winkels";color:var(--mut);font-weight:500}
details[open] .w::after{content:" · sluiten"}
ul{list-style:none;margin:0;padding:0 .9rem}
li{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:0 .8rem;padding:.5rem 0;border-top:1.5px solid var(--line)}
.s{font-weight:600}.s i{display:inline-block;width:.7rem;height:.7rem;border-radius:50%;margin-right:.45rem}
.m{grid-column:1/-1;color:var(--mut);font-size:.86rem;overflow-wrap:anywhere}
details p{margin:.2rem .9rem .9rem}
table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.45rem 0;border-bottom:1.5px solid var(--line);font-weight:600}td:last-child,th:last-child{text-align:right}
th{color:var(--mut);font-size:.88rem}
.doe{display:inline-block;background:#ffd166;color:#16243a;font-weight:800;text-decoration:none;border-radius:14px;padding:.9rem 1.3rem;margin:.4rem 0}
.uit p{margin:.5rem 0}footer{margin:2.5rem 0;color:var(--mut);font-size:.92rem;border-top:1.5px solid var(--line);padding-top:1.2rem}
</style>
</head>
<body>
<header><div class="wr"><div class="t"><a class="logo" href="./"><img src="icon.svg" width="36" height="36" alt="">Spaarmand</a><a class="app" href="./">Open de app</a></div>
<h1>Wat kosten gewone boodschappen vandaag?</h1>
<p>${dag[0].toUpperCase()+dag.slice(1)}. ${alle.length} boodschappen bij ${nW} supermarkten. Elke dag nieuw.</p></div></header>
<main class="wr">
<p>Per boodschap zie je de laagste prijs en de winkel die daarbij hoort. Tik erop en je ziet alle winkels. We rekenen alles om naar dezelfde hoeveelheid, zodat je eerlijk vergelijkt.</p>
<p><a class="doe" href="./">Reken je eigen lijstje uit</a></p>
${groepen.map(g=>`<h2>${E(g.kop)}</h2>\n${g.items.map(blok).join("\n")}`).join("\n")}
<h2 id="goedkoopste-supermarkt">Welke supermarkt is het goedkoopst?</h2>
<p>Geen enkele winkel is overal het goedkoopst. Het hangt af van wat je koopt. Van deze ${alle.length} boodschappen ${wie}</p>
<table><thead><tr><th scope="col">Winkel</th><th scope="col">Hoe vaak het goedkoopst</th></tr></thead><tbody>${vaak.map(([w,n,o])=>`<tr><td>${E(w)}</td><td>${n} keer${o?` <small>(${o} met ±)</small>`:""}</td></tr>`).join("")}</tbody></table>
<p>Voor jouw eigen boodschappen kan het anders zijn. <a href="./">Zet ze op een lijstje</a>, dan rekenen we het voor je uit.</p>
<div class="uit"><h2>Zo rekenen we</h2>
<p>Per winkel nemen we het goedkoopste gewone product. Dat is meestal het huismerk. Is de verpakking groter of kleiner, dan rekenen we de prijs om. De prijs per verpakking staat er dan bij.</p>
<p>De prijzen komen van de websites van de winkels en worden twee keer per dag bijgewerkt. Acties als 1+1 gratis staan erbij, maar tellen niet mee in de volgorde. Een lagere actieprijs telt wel mee.</p>
${geschat?`<p><b>± betekent ongeveer.</b> Albert Heijn weert automatische bezoekers en Lidl zet maar een deel van zijn prijzen op internet. Bij Lidl gebruiken we open data. Bij Albert Heijn nemen we de prijs van hetzelfde soort product bij Jumbo of Plus, want die drie vragen meestal evenveel. Weten we een prijs niet goed genoeg, dan staat de winkel er niet bij.</p>`:""}
<p>Ook Aldi zet niet al zijn boodschappen op internet. Daarom staat Aldi er niet altijd bij.</p>
<p>In de winkel kan een prijs anders zijn. De prijs aan de kassa geldt. Winkels betalen ons niet en kunnen geen plek kopen.</p></div>
<footer>Klopt er iets niet? Mail <a href="mailto:info@spaarmand.nl">info@spaarmand.nl</a>.<br><a href="./">Spaarmand</a> · <a href="hulpverleners">Voor hulpverleners</a> · <a href="winkels">Voor winkels</a> · <a href="privacy">Privacy</a></footer>
</main>
</body>
</html>
`}

function main(){
 const site=process.argv[2]||HIER,{idx,prijzen}=leesPrijzen(path.join(site,"prijzen"),WINKELS),api=zoeker(prijzen,path.join(site,"index.html"));
 const namen=Object.fromEntries(idx.stores.map(s=>[s.id,s.n])),g=bereken(api,namen),n=g.reduce((a,x)=>a+x.items.length,0);
 if(n<MIN_PRODUCTEN)throw Error(`maar ${n} boodschappen gevonden, de pagina blijft zoals hij was`);
 fs.writeFileSync(path.join(site,"supermarktprijzen.html"),maak(g,idx.date));
 // zoekmachines zien aan de datum dat er iets nieuws is
 const s=path.join(site,"sitemap.xml");
 if(fs.existsSync(s))fs.writeFileSync(s,fs.readFileSync(s,"utf8").replace(/(<loc>https:\/\/spaarmand\.nl\/(?:supermarktprijzen)?<\/loc>)(?:<lastmod>[^<]*<\/lastmod>)?/g,`$1<lastmod>${idx.date}</lastmod>`));
 console.log(`supermarktprijzen.html: ${n} boodschappen`)}
if(import.meta.url==pathToFileURL(process.argv[1]||"").href)main();
