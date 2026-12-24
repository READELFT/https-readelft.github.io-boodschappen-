// Dagelijkse controle van de meest gekochte boodschappen.
// Zoekt met dezelfde zoekcode als de app (die wordt uit site/index.html gehaald) en kijkt per winkel
// of het eerste product echt het goede product is en of de prijs niet raar is.
// Gebruik: node scraper/top100.mjs [map van de site]   -> schrijft top100.json in die map
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import {fileURLToPath} from "node:url";

const SITE=process.argv[2]||path.join(path.dirname(fileURLToPath(import.meta.url)),"..","site");
const SUPERS=["ah","jumbo","plus","dirk","lidl","hoogvliet","dekamarkt","vomar","spar","poiesz"];

// [wat iemand typt, wat er in de naam moet staan, wat er niet in mag staan]
const L=[
["melk",/melk|milk/,/choco|koffie|karne|soja|haver|amandel|kokos|poeder|hagelslag|reep|biscuit|koek/],["halfvolle melk",/halfvol/,/yog|kwark|choco|vla|koffie|karne/],["volle melk",/volle|melk vol\b/,/yog|kwark|choco|vla|halfvol|karne/],
["karnemelk",/karnemelk/,/pannenkoek|mix/],["yoghurt",/yog/,/drink|dressing|saus|reep|ijs|muesli|snoep/],["kwark",/kwark/,/taart|bol|dressing/],["vla",/vla\b/,/ovenvlaai|vlaai|taart/],["slagroom",/slagroom/,/ijs|taart|soes|gebak|koffie/],
["boter",/boter/,/koek|pinda|ham|babbel|kruiden|choco|croissant|poffert/],["margarine",/margarine|halvarine|bakken|becel|blue band/,/koek/],["kaas",/kaas|gouda|goudse|belegen|\bjong\b|jonge/,/pinda|chips|flips|worst|cracker|salade|saus|smeer|stengel|koek|broodje|fondue/],["geraspte kaas",/rasp/,/broodje|pizza/],["jonge kaas",/jong/,/geit|cracker/],
["eieren",/ei\b|eieren/,/choco|paas|kleur|surprise|salade|mie/],["brood",/brood|heel|half|^hoogvliet (?:wit|bruin|volkoren)/,/koopmans|mix|meel|kruim|knoflook|smeer|worst|beleg|trommel|zak/],["volkoren brood",/volkoren/,/knack|pita|mix|meel|crack|biscuit|ontbijt/],["wit brood",/wit|brood/,/mix|meel|bruin|volkoren|turks|pita|libanees|koopmans/],["wraps",/wrap|tortilla/,/saus|kruiden|broodje|chips/],["beschuit",/beschuit/,/muis/],["crackers",/crack/,/kat|hond/],["croissants",/croissant/,/ham/],
["kipfilet",/kipfilet/,/salade|broodje|soep|gerookt|saus|kat|hond|maaltijd/],["halal kipfilet",/kipfilet|kip/,/kat|hond/],["kip",/kip/,/bouillon|soep|nugget|saus|kat\b|katten|hond|salade|kauw|smaak|chips|ragout|kruiden|noodles/],["gehakt",/gehakt/,/kruiden|vega|plantaardig|mix|saus|gebraden|broodje/],["rundergehakt",/rund/,/kruiden|kat|hond/],["spek",/spek/,/koek|kat|hond|zwoerd|snoep/],["ham",/ham/,/hamburger|shampoo|salade|broodje|croissant|chips|pizza|soep|kat|hond/],["rookworst",/rookworst/,/soep|stamp|maaltijd/],["zalm",/zalm/,/kat|hond|salade|pate|snack|soep|adult|brok/],["tonijn",/tonijn/,/delicups|creations|pets|gourmet|kat|hond|salade|pizza/],["vissticks",/vis ?stick/,/kat/],
["appels",/appel|elstar|jonagold/,/sap|moes|aardappel|sinaas|taart|stroop|muesli|snoep|azijn|thee|flap|yog|drink/],["bananen",/banan|banaan/,/chips|snoep|yog|drink|ijs|smoothie|brood/],["peren",/peer|peren|conference/,/thee|mnd|knijp|stroop|suiker|sap(?!p)|blik|siroop|schil/],["druiven",/druiven/,/sap|suiker|pit olie|wijn/],["sinaasappels",/sinaasappel/,/sunniez|olvarit|poeder|brood|knijp|marmel|rooibos|doos|gummi|yog|sap(?!p)|drank|thee|jam|kwark|smaak/],["mandarijnen",/mandarijn/,/blik|siroop|sap/],["citroenen",/citroen/,/toilet|appel|marmel|sap|thee|reiniger|afwas|koek|limonade|yog|snoep/],["mango",/mango/,/sap|chutney|yog|drink|ijs|smoothie|thee|snoep/],["aardbeien",/aardbei/,/jam|yog|ijs|drink|thee|snoep/],["avocado",/avocado/,/olie|dip|guacamole|shampoo/],
["aardappelen",/aardappel/,/salade|puree|chips|kruiden|gebakken|zetmeel/],["tomaten",/tomat/,/soep|saus|ketchup|puree|blok|gezeefd|gepeld|sap|chips/],["komkommer",/komkommer/,/salade|zuur|augurk|masker/],["paprika",/paprika/,/croky|lay|pringles|salvos|zoutje|chips|poeder|saus|kruiden|spread|smaak|reep/],["uien",/ui(en)?\b/,/ring|soep|gebakken|zilver|poeder/],["knoflook",/knoflook/,/saus|brood|boter|poeder|worst|chips|dip/],["wortels",/wortel|peen/,/erwt|wrap|sticks|kitchen|sap|taart|soep/],["broccoli",/broccoli/,/soep|puree/],["sla",/sla\b/,/olie|saus|dressing|mengbak/],["champignons",/champignon/,/soep|saus|ragout|blik/],["courgette",/courgette/,/soep/],["spinazie",/spinazie/,/pizza|quiche/],["prei",/prei/,/soep|spekjes/],["bloemkool",/bloemkool/,/pizza|soep/],["citroen",/citroen/,/toilet|appel|marmel|thee|reiniger|afwas|koek|limonade|yog|snoep|sap/],
["rijst",/rijst|rice/,/wafel|azijn|papier|melk|pap\b|cracker|drink|pudding/],["spaghetti",/spaghetti/,/saus|mix|kruiden|blik/],["macaroni",/macaroni/,/saus|mix|kruiden|maaltijd/],["pasta",/pasta|penne|fusilli|spaghetti|macaroni/,/amande|knorr|saus|tand|choco|salade|tomaten|notenpasta/],["pastasaus",/saus/,/soja|ketjap/],["couscous",/couscous/,/salade|kruiden/],["bloem",/bloem|meel/,/was|servet|geur|laken|verfris|reiniger|kool|zonnebloem|bloemen|boeket|vaas/],["suiker",/suiker/,/zonder|geen|minder|0|vrij|drop|poffert|pinda|vanille|peren/],["zout",/zout/,/spies|choco|reep|karamel|amandel|doperw|houmous|augurk|minder|alternatief|zoutjes|zoutarm|drop|stengel|pinda|chips|tablet|vaatwas|water/],["olijfolie",/olijfolie/,/tonijn|sardine|zalm|shampoo|spread|smeer/],["zonnebloemolie",/zonnebloemolie/,/tonijn|sardine/],["mayonaise",/mayo/,/salade/],["ketchup",/ketchup/,/chips/],["pindakaas",/pindakaas/,/reep|koek|vogel/],["hagelslag",/hagel/,/ijs/],["jam",/jam|confiture/,/donut|koek/],["honing",/honing/,/thee|shampoo|mosterd|drop|koek|cruesli|noten/],["muesli",/muesli/,/reep|bol|yog/],["havermout",/haver/,/reep|koek|drink|brood/],["cornflakes",/corn ?flakes/,/reep/],
["bruine bonen",/bruine bonen|bonen bruine/,/soep/],["kikkererwten",/kikkererwt/,/chips|salade/],["linzen",/linzen/,/chips|soep|contact/],["mais",/mais/,/chips|olie|wafel|zetmeel|cracker/],["soep",/soep/,/groente\b|stengel|ballen|kip\b/],["bouillonblokjes",/bouillon/,/xx/],
["koffie",/koffie|crema|aroma|snelfilter/,/apparaat|machine|bonen|filter ?(nummer|zak)|koffiefilter|melk|creamer|ijs|wafel|mousse|koek|snoep|likeur|beker/],["koffiepads",/pads/,/houder/],["thee",/thee|tea/,/ijsthee|ice|licht|glas|doek|worst|koek/],["cola",/cola/,/choco|snoep/],["appelsap",/appelsap|appel/,/sinaas/],["sinaasappelsap",/sinaasappel/,/xx/],["water",/water/,/melon|coco|doekjes|tonic|touch|gedemin|accu|strijk|smaak|ijs|meloen|verf|zout|kers|ontkalk|mond|micell/],["bier",/bier|pils|lager/,/worst|glas|gember/],["limonade",/limonade|siroop/,/xx/],
["chips",/chips/,/choco|hout|bananen/],["koekjes",/koek/,/organix|maizena|pannen|rijst|ontbijt|hond|kat/],["chocola",/choco|reep (?:melk|puur)/,/melk\b.*liter|vla|drink|ijs|pasta|croissant/],["ijs",/ijs/,/thee|bergsla|crushed|blok|wafel|koffie/],["pizza",/pizza/,/saus|deeg|kruiden|snack|kaas\b.*rasp/],["friet",/friet|frites/,/saus|kruiden|vet/],
["toiletpapier",/toiletpapier|wc papier/,/vochtig|houder/],["keukenpapier",/keuken(papier|rol)/,/houder/],["wasmiddel",/wasmiddel|was/,/vaatwas|afwas/],["afwasmiddel",/afwas/,/vaatwas|borstel|teil/],["shampoo",/shampoo/,/hond|kat|tapijt|baby/],["tandpasta",/tandpasta/,/borstel|houder/],["luiers",/luier/,/emmer|zak|creme/]];

function zoeker(){
 const h=fs.readFileSync(path.join(SITE,"index.html"),"utf8");
 const regel=(b,anders)=>{const i=h.indexOf("\n"+b);if(i<0){if(anders)return anders;throw Error("niet gevonden in index.html: "+b)}return h.slice(i,h.indexOf("\n",i+1))};
 const i=h.indexOf("\nconst SYN="),j=h.indexOf("return res}",i);if(i<0||j<0)throw Error("zoekcode niet gevonden in index.html");
 const src=[regel("const STOP="),regel("const norm="),regel("const qwords="),regel("const HB="),regel("const EXTRA=","const EXTRA=/(?!)/;"),regel("const zoekT="),regel("const NEP="),regel("const merkW="),"let D={rows:[],mk:new Set(),grp:new Map()},T=[],stores=[];const R=i=>D.rows[i];const cache=new Map();",regel("const oud1=","const oud1=i=>0;"),
  h.slice(i,j+11),`
 globalThis.api={search,norm,laad(st,lijst){stores=st;for(const [s,rows] of lijst)for(const r of rows){if(NEP(r))continue;r[0]=s;D.rows.push(r);if(r[15]){D.mk.add(merkW(r[1]));if(!D.grp.has(r[15]))D.grp.set(r[15],[]);D.grp.get(r[15]).push(D.rows.length-1)}T.push(zoekT(r[1],r[14]))}},R};`].join("\n");
 const c=vm.createContext({});vm.runInContext(src,c);return c.api}

function main(){
 const api=zoeker(),idx=JSON.parse(fs.readFileSync(path.join(SITE,"prijzen","index.json"),"utf8"));
 const st=idx.stores.filter(s=>SUPERS.includes(s.id)),data=[];
 st.forEach((s,k)=>{for(const f of s.f||[]){const d=JSON.parse(fs.readFileSync(path.join(SITE,"prijzen",path.basename(f)),"utf8"));data.push([k,Array.isArray(d)?d:d.rows])}});
 api.laad(st,data);
 const n=st.map((_,k)=>data.filter(x=>x[0]==k).reduce((a,x)=>a+x[1].length,0));
 const uit={},fout=[],mist=[],prijs=[];st.forEach((s,k)=>{if(n[k]>=1000)uit[s.id]={goed:0,fout:0,niets:0}});
 for(const [w,moet,niet] of L){const res=api.search(w),ok=[];
  st.forEach((s,k)=>{const u=uit[s.id];if(!u)return;const i=res[k].find(j=>!res.mis.has(j));if(i===undefined){u.niets++;mist.push(s.id+"|"+w);return}
   const r=api.R(i),t=api.norm(r[1]);if(!moet.test(t)||niet.test(t)){u.fout++;fout.push([s.id,w,r[1]])}else{u.goed++;if(r[6])ok.push([s.id,r])}});
  for(const e of new Set(ok.map(x=>x[1][7]))){const g=ok.filter(x=>x[1][7]==e);if(g.length<4)continue;const m=g.map(x=>x[1][6]).sort((a,b)=>a-b)[g.length>>1];
   for(const [id,r] of g)if(r[6]>m*6||r[6]<m/6)prijs.push([id,w,r[1],r[2],r[3]||""])}}
 const out={datum:idx.date,woorden:L.length,winkels:uit,fout,prijs,niets:mist};
 fs.writeFileSync(path.join(SITE,"top100.json"),JSON.stringify(out));
 for(const [id,u] of Object.entries(uit))console.log(`${id}: ${u.goed} goed, ${u.fout} verkeerd, ${u.niets} niet gevonden`);
 if(process.env.ALLES)for(const x of [...fout,...prijs.map(p=>["PRIJS",...p])])console.log("  "+x.join(" | "))}
main();
