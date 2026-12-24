// Maakt het proefbestand opnieuw, bijvoorbeeld als er veel nieuwe zoekwoorden bij komen:
//   node tests/zoeken/maak.mjs <map met index.json en de prijsbestanden>
// Per testwoord bewaren we alleen de producten die de app zou kunnen kiezen, zonder foto's, links en streepjescodes.
import fs from "node:fs";
import path from "node:path";
import {HIER,WINKELS,zoeker,proefzoeker,kort,naam} from "./zoeker.mjs";

const map=process.argv[2];if(!map)throw Error("geef de map met prijzen, bijvoorbeeld site/prijzen");
const idx=JSON.parse(fs.readFileSync(path.join(map,"index.json"),"utf8")),alles={};
for(const id of WINKELS){const s=idx.stores.find(x=>x.id==id);if(!s)continue;alles[id]=[];
 for(const f of s.f||[]){const d=JSON.parse(fs.readFileSync(path.join(map,path.basename(f)),"utf8"));for(const r of Array.isArray(d)?d:d.rows)alles[id].push(r)}}
const woorden=fs.readFileSync(path.join(HIER,"woorden.txt"),"utf8").split("\n").map(x=>x.trim()).filter(x=>x&&x[0]!="#");
const groot=zoeker(alles),mee=Object.fromEntries(groot.winkels.map(id=>[id,new Map()])),keus=new Map();
for(const w of woorden){keus.set(w,groot.keuze(w).map(naam));const r=groot.search(w);
 groot.winkels.forEach((id,k)=>{for(const i of (r[k]||[]).slice(0,3)){const x=groot.R(i);mee[id].set(x[1]+"|"+x[2]+"|"+x[3],x)}})}
const klein=Object.entries(mee).map(([id,m])=>JSON.stringify(id)+":[\n"+[...m.values()].map(r=>JSON.stringify(kort(r))).join(",\n")+"]");
fs.writeFileSync(path.join(HIER,"producten.json"),"{\n"+klein.join(",\n")+"\n}\n");
// Met minder producten kan de app soms anders kiezen. Die woorden doen niet mee in de test.
const proef=proefzoeker(),uit=[],anders=[];
for(const w of woorden){const a=keus.get(w),b=proef.keuze(w).map(naam),g=a.filter((x,k)=>x==b[k]).length;
 if(g<a.length*.8){anders.push(w);continue}uit.push(w+"\n"+b.map((x,k)=>"  "+proef.winkels[k]+": "+x).join("\n"))}
fs.writeFileSync(path.join(HIER,"verwacht.txt"),uit.join("\n")+"\n");
console.log(uit.length+" woorden in de test, "+Object.values(mee).reduce((n,m)=>n+m.size,0)+" producten. Niet mee: "+anders.join(", "));
