// De zoekcode van de app, zonder browser. Die halen we uit site/index.html, zodat er maar één versie van is.
// Wordt gebruikt door top100.mjs (dagelijkse controle), pagina.mjs (de pagina met prijzen van vandaag) en de tests.
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import {fileURLToPath} from "node:url";

export const SITE=path.join(path.dirname(fileURLToPath(import.meta.url)),"..","site");

// prijzen = {winkel: [rijen]}, een rij is hetzelfde als in site/prijzen/*.json
export function zoeker(prijzen,app=path.join(SITE,"index.html")){
 const h=fs.readFileSync(app,"utf8"),regel=(b,anders)=>{const i=h.indexOf("\n"+b);if(i<0){if(anders)return anders;throw Error("niet gevonden in index.html: "+b)}return h.slice(i,h.indexOf("\n",i+1))};
 const i=h.indexOf("\nconst SYN="),j=h.indexOf("return res}",i);if(i<0||j<0)throw Error("zoekcode niet gevonden in index.html");
 const src=[regel("const STOP="),regel("const norm="),regel("const qwords="),regel("const HB="),regel("const EXTRA=","const EXTRA=/(?!)/;"),regel("const zoekT="),regel("const NEP="),regel("const merkW="),
  "let D={rows:[],mk:new Set(),grp:new Map()},T=[],stores=[];const cache=new Map(),R=i=>D.rows[i];",regel("const oud1=","const oud1=i=>0;"),h.slice(i,j+11),`
 globalThis.api={search,goed,norm,R,laad(st,lijst){stores=st;for(const [s,rows] of lijst)for(const r of rows){if(NEP(r))continue;r[0]=s;D.rows.push(r);if(r[15]){D.mk.add(merkW(r[1]));if(!D.grp.has(r[15]))D.grp.set(r[15],[]);D.grp.get(r[15]).push(D.rows.length-1)}T.push(zoekT(r[1],r[14]))}}}`].join("\n");
 const c=vm.createContext({console});vm.runInContext(src,c);const a=c.api,st=Object.keys(prijzen).map(id=>({id,n:id}));
 a.laad(st,st.map((s,k)=>[k,prijzen[s.id]]));
 // Wat kiest de app per winkel? "~" = lijkt erop, "-" = niets gevonden
 return{...a,winkels:st.map(s=>s.id),keuze(q){const r=a.search(q);return st.map((s,k)=>{const i=(r[k]||[]).find(i=>!r.mis.has(i));return i===undefined?null:{i,lijkt:!!r.bij?.has(i),rij:a.R(i)}})}}}

// Alle rijen per winkel uit een map met index.json en de prijsbestanden
export function leesPrijzen(map,ids){const idx=JSON.parse(fs.readFileSync(path.join(map,"index.json"),"utf8")),uit={};
 for(const id of ids){const s=idx.stores.find(x=>x.id==id);if(!s)continue;uit[id]=[];
  for(const f of s.f||[]){const d=JSON.parse(fs.readFileSync(path.join(map,path.basename(f)),"utf8"));for(const r of Array.isArray(d)?d:d.rows)uit[id].push(r)}}
 return{idx,prijzen:uit}}
