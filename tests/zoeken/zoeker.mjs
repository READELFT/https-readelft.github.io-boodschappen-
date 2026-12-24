// Haalt de zoekcode uit site/index.html, zodat we die zonder browser kunnen testen.
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import {fileURLToPath} from "node:url";

export const HIER=path.dirname(fileURLToPath(import.meta.url));
export const APP=path.join(HIER,"..","..","site","index.html");
export const WINKELS=["ah","jumbo","plus","dirk","lidl","aldi","hoogvliet","dekamarkt","vomar","spar","poiesz"];

// prijzen = {winkel: [rijen]}, een rij is hetzelfde als in site/prijzen/*.json
export function zoeker(prijzen,app=APP){
 const h=fs.readFileSync(app,"utf8"),regel=(b,anders)=>{const i=h.indexOf("\n"+b);if(i<0){if(anders)return anders;throw Error("niet gevonden in index.html: "+b)}return h.slice(i,h.indexOf("\n",i+1))};
 const i=h.indexOf("\nconst SYN="),j=h.indexOf("return res}",i);if(i<0||j<0)throw Error("zoekcode niet gevonden in index.html");
 const src=[regel("const STOP="),regel("const norm="),regel("const qwords="),regel("const HB="),regel("const EXTRA=","const EXTRA=/(?!)/;"),regel("const zoekT="),regel("const NEP="),regel("const merkW="),
  "let D={rows:[],mk:new Set(),grp:new Map()},T=[],stores=[];const cache=new Map(),R=i=>D.rows[i];",regel("const oud1=","const oud1=i=>0;"),h.slice(i,j+11),`
 globalThis.api={search,goed,norm,R,laad(st,lijst){stores=st;for(const [s,rows] of lijst)for(const r of rows){if(NEP(r))continue;r[0]=s;D.rows.push(r);if(r[15]){D.mk.add(merkW(r[1]));if(!D.grp.has(r[15]))D.grp.set(r[15],[]);D.grp.get(r[15]).push(D.rows.length-1)}T.push(zoekT(r[1],r[14]))}}}`].join("\n");
 const c=vm.createContext({console});vm.runInContext(src,c);const a=c.api,st=Object.keys(prijzen).map(id=>({id,n:id}));
 a.laad(st,st.map((s,k)=>[k,prijzen[s.id]]));
 // Wat kiest de app per winkel? "~" = lijkt erop, "-" = niets gevonden
 return{...a,winkels:st.map(s=>s.id),keuze(q){const r=a.search(q);return st.map((s,k)=>{const i=(r[k]||[]).find(i=>!r.mis.has(i));return i===undefined?null:{i,lijkt:!!r.bij?.has(i),rij:a.R(i)}})}}}

// In producten.json staat per product: naam, prijs, maat, prijs per kilo of liter, eenheid, actiecode, actietekst, versheid, afdeling, groep
export const kort=r=>{const u=[r[1],r[2],r[3]||"",r[6]||0,r[7]||"",r[8]||0,r[9]||"",r[13]||0,r[14]||"",r[15]||0];while(!u[u.length-1])u.pop();return u};
export const vol=r=>["",r[0],r[1],r[2]||"","",0,r[3]||0,r[4]||"",r[5]||0,r[6]||"","","","",r[7]||0,r[8]||"",r[9]||0];
export const proefzoeker=()=>{const d=JSON.parse(fs.readFileSync(path.join(HIER,"producten.json"),"utf8"));return zoeker(Object.fromEntries(Object.entries(d).map(([id,l])=>[id,l.map(vol)])))};
export const naam=k=>k?(k.lijkt?"~":"")+k.rij[1]+" "+k.rij[2]:"-";
