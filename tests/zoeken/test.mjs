// Kiest de app nog dezelfde producten als eerst?
//   node tests/zoeken/test.mjs             laat zien wat er anders is
//   node tests/zoeken/test.mjs bijwerken   keur de nieuwe keuzes goed (eerst zelf lezen!)
import fs from "node:fs";
import path from "node:path";
import {HIER,proefzoeker,naam} from "./zoeker.mjs";

const bestand=path.join(HIER,"verwacht.txt"),was=new Map();let w="";
for(const r of fs.readFileSync(bestand,"utf8").split("\n")){if(!r)continue;if(r.startsWith("  "))was.get(w).push(r.slice(2));else was.set(w=r,[])}
const z=proefzoeker(),uit=[];let anders=0;
for(const [q,oud] of was){const nu=z.keuze(q).map((k,i)=>z.winkels[i]+": "+naam(k));uit.push(q+"\n"+nu.map(x=>"  "+x).join("\n"));
 const d=nu.map((x,i)=>x==oud[i]?"":`    ${oud[i]}  ->  ${x.slice(x.indexOf(": ")+2)}`).filter(Boolean);if(d.length){anders+=d.length;console.log(q+"\n"+d.join("\n"))}}
if(process.argv[2]=="bijwerken"){fs.writeFileSync(bestand,uit.join("\n")+"\n");console.log("bijgewerkt: "+anders+" keuzes anders")}
else{console.log(was.size+" zoekwoorden, "+anders+" keuzes anders dan verwacht");process.exit(anders?1:0)}
