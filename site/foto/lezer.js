// Leest de tekst op een foto van een verpakking, helemaal op het toestel zelf. De foto gaat nergens heen.
// Alles in deze map wordt pas geladen als iemand geen foto naar de AI wil sturen, of als de AI voor vandaag op is (samen 5 MB, daarna staat het op het toestel).
// Met PP-OCRv6 tiny (PaddleOCR, Apache 2.0: vind.bin en lees.bin) en onnxruntime-web 1.31.1 (Microsoft, MIT: ort.js en motor.bin). De .bin-bestanden zijn ingepakt met gzip. De licenties staan in licenties.txt.
// A = wat we van de app nodig hebben (woorden, producten en winkels)
window.maakLezer=A=>{const{norm,R,nrG,inhR,winkelsG,on,wtel,STOPW,VULW,VERT,SYN}=A;
const M=[.485,.456,.406],S=[.229,.224,.225],O={lim:704,drempel:.2,vak:.4,ruim:1.4,min:.5,max:60},GROOT={"motor.bin":3798999,"vind.bin":822876,"lees.bin":568508},dict=Array.from("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz£©®°²³´·¼½¾ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖ×ØÙÚÛÜÝÞßàáâãäåæçèéêëìíîïðñòóôõöøùúûüýþÿĀāĂăĄąĆćĈĉĊċČčĎďĐđĒēĔĕĖėĘęĚěĜĝĞğĠġĢģĤĥĦħĨĩĪīĬĭĮįİıĲĳĴĵĶķĸĹĺĻļĽľĿŀŁłŃńŅņŇňŉŊŋŌōŎŏŐőŒœŔŕŖŗŘřŚśŜŝŞşŠšŢţŤťŦŧŨũŪūŬŭŮůŰűŲųŴŵŶŷŸŹźŻżŽžſƒ–—‘’“”•…€™");let ort,det,rec,bezig=null;
// Eén keer ophalen, daarna uit de opslag van de browser
async function haal(b,naam,stap){const u=b+naam+"?v=1";let r=null,c=null;try{c=await caches.open("lezer-1");r=await c.match(u)}catch(e){}
 if(!r){r=await fetch(u);if(!r.ok)throw Error("laden");const lezer=r.body?.getReader?.(),d=[];if(lezer){for(;;){const{done,value}=await lezer.read();if(done)break;d.push(value);stap(value.length)}}else{const x=new Uint8Array(await r.arrayBuffer());d.push(x);stap(x.length)}
  const bl=new Blob(d);if(bl.size!=GROOT[naam])throw Error("half geladen");try{await c?.put(u,new Response(bl))}catch(e){}r=new Response(bl)}else stap(GROOT[naam]);
 return new Response(r.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer()}
const laad=(b,zeg=()=>{})=>bezig=bezig||(async()=>{let n=0;const tot=Object.values(GROOT).reduce((a,x)=>a+x,0),stap=k=>{n+=k;zeg(Math.min(99,Math.floor(n/tot*100)))};
 const[m,d,r]=await Promise.all([haal(b,"motor.bin",stap),haal(b,"vind.bin",stap),haal(b,"lees.bin",stap)]);
 ort=await import(new URL(b+"ort.js",document.baseURI).href);ort.env.wasm.numThreads=1;ort.env.wasm.proxy=false;ort.env.wasm.wasmBinary=m;ort.env.logLevel="error";
 const x={executionProviders:["wasm"],graphOptimizationLevel:"all"};det=await ort.InferenceSession.create(d,x);rec=await ort.InferenceSession.create(r,x)})().catch(e=>{bezig=null;throw e});
const doek=(w,h)=>{const c=typeof OffscreenCanvas!="undefined"?new OffscreenCanvas(w,h):Object.assign(document.createElement("canvas"),{width:w,height:h});const x=c.getContext("2d",{willReadFrequently:true});x.imageSmoothingEnabled=true;x.imageSmoothingQuality="high";return[c,x]};
const planken=(x,w,h,m,s,f,off,rij)=>{const d=x.getImageData(0,0,w,h).data,n=f.length/3/(rij?.n||1),W=rij?rij.W:w;for(let y=0,j=0;y<h;y++)for(let k=0;k<w;k++,j+=4){const i=off+y*W+k;f[i]=(d[j+2]/255-m[0])/s[0];f[i+n]=(d[j+1]/255-m[1])/s[1];f[i+2*n]=(d[j]/255-m[2])/s[2]}};
// omhullende en kleinste rechthoek (roterende schuifmaat)
function hull(p){p.sort((a,b)=>a[0]-b[0]||a[1]-b[1]);const k=(o,a,b)=>(a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0]),h=[];for(const q of p){while(h.length>1&&k(h[h.length-2],h[h.length-1],q)<=0)h.pop();h.push(q)}const n=h.length+1;for(let i=p.length-2;i>=0;i--){const q=p[i];while(h.length>=n&&k(h[h.length-2],h[h.length-1],q)<=0)h.pop();h.push(q)}h.pop();return h}
function rechthoek(p){const h=hull(p);let b=null;if(h.length<3){const a=h[0],c=h[h.length-1],l=Math.hypot(c[0]-a[0],c[1]-a[1])||1;return{cx:(a[0]+c[0])/2,cy:(a[1]+c[1])/2,ux:(c[0]-a[0])/l||1,uy:(c[1]-a[1])/l,w:l,h:1}}
 for(let i=0;i<h.length;i++){const a=h[i],c=h[(i+1)%h.length],l=Math.hypot(c[0]-a[0],c[1]-a[1]);if(!l)continue;const ux=(c[0]-a[0])/l,uy=(c[1]-a[1])/l;let u0=1e9,u1=-1e9,v0=1e9,v1=-1e9;for(const q of h){const u=q[0]*ux+q[1]*uy,v=-q[0]*uy+q[1]*ux;if(u<u0)u0=u;if(u>u1)u1=u;if(v<v0)v0=v;if(v>v1)v1=v}
  const o=(u1-u0)*(v1-v0);if(!b||o<b.o)b={o,ux,uy,u0,u1,v0,v1}}
 const{ux,uy,u0,u1,v0,v1}=b,u=(u0+u1)/2,v=(v0+v1)/2;return{cx:u*ux-v*uy,cy:u*uy+v*ux,ux,uy,w:u1-u0,h:v1-v0}}
function vakken(p,W,H,o){const uit=[],mark=new Uint8Array(W*H),st=new Int32Array(W*H);
 for(let s=0;s<W*H;s++){if(mark[s]||p[s]<=o.drempel)continue;let n=0,k=0;st[n++]=s;mark[s]=1;const rand=[];let min=W,max=0;
  while(k<n){const q=st[k++],x=q%W,y=(q-x)/W;let r=0;for(let dy=-1;dy<2;dy++)for(let dx=-1;dx<2;dx++){if(!dx&&!dy)continue;const a=x+dx,b=y+dy;if(a<0||b<0||a>=W||b>=H){r=1;continue}const t=b*W+a;if(p[t]>o.drempel){if(!mark[t]){mark[t]=1;st[n++]=t}}else r=1}if(r)rand.push([x,y])}
  if(n<12)continue;const r=rechthoek(rand);r.w+=1;r.h+=1;if(Math.min(r.w,r.h)<3)continue;
  // hoe zeker: gemiddelde binnen de rechthoek
  let a=0,b=0;const hx=Math.abs(r.ux)*r.w/2+Math.abs(r.uy)*r.h/2,hy=Math.abs(r.uy)*r.w/2+Math.abs(r.ux)*r.h/2;for(let y=Math.max(0,Math.floor(r.cy-hy));y<=Math.min(H-1,r.cy+hy);y++)for(let x=Math.max(0,Math.floor(r.cx-hx));x<=Math.min(W-1,r.cx+hx);x++){const dx=x-r.cx,dy=y-r.cy;if(Math.abs(dx*r.ux+dy*r.uy)<=r.w/2&&Math.abs(-dx*r.uy+dy*r.ux)<=r.h/2){a+=p[y*W+x];b++}}
  if(!b||a/b<o.vak)continue;const d=r.w*r.h*o.ruim/(2*(r.w+r.h));r.w+=2*d;r.h+=2*d;r.s=a/b;uit.push(r)}
 return uit}
async function lees(bron,opt={}){const o={...O,...opt},bw=bron.width||bron.videoWidth,bh=bron.height||bron.videoHeight,t0=performance.now();
 const s=Math.min(o.op?9:1,o.lim/Math.max(bw,bh)),W=Math.max(32,Math.round(bw*s/32)*32),H=Math.max(32,Math.round(bh*s/32)*32),[c,x]=doek(W,H);x.drawImage(bron,0,0,W,H);
 const f=new Float32Array(3*W*H);planken(x,W,H,M,S,f,0);const u=await det.run({[det.inputNames[0]]:new ort.Tensor("float32",f,[1,3,H,W])}),p=u[det.outputNames[0]].data;const t1=performance.now();
 let v=vakken(p,W,H,o);const sx=bw/W,sy=bh/H;
 v=v.map(r=>{ // terug naar de foto; de lange kant langs de regel
  let{ux,uy,w,h}=r;if(Math.abs(ux)<Math.abs(uy)){[ux,uy]=[-uy,ux];[w,h]=[h,w]}if(ux<0){ux=-ux;uy=-uy}
  const k=(sx+sy)/2;return{cx:r.cx*sx,cy:r.cy*sy,ux,uy,w:w*k,h:h*k,s:r.s}}).filter(r=>r.w>4&&r.h>4).sort((a,b)=>Math.min(b.w,b.h)*Math.max(b.w,b.h)-Math.min(a.w,a.h)*Math.max(a.w,a.h)).slice(0,o.max);
 const taken=[];v.forEach((r,i)=>{if(r.h/r.w>=1.5){taken.push({i,ux:-r.uy,uy:r.ux,w:r.h,h:r.w},{i,ux:r.uy,uy:-r.ux,w:r.h,h:r.w})}else taken.push({i,ux:r.ux,uy:r.uy,w:r.w,h:r.h})});
 for(const t of taken)t.W=Math.min(o.breed||1600,Math.max(16,Math.round(48*t.w/t.h)));taken.sort((a,b)=>a.W-b.W);
 for(let i=0;i<taken.length;){await new Promise(r=>setTimeout(r));const g=[taken[i++]];while(i<taken.length&&g.length<8&&taken[i].W<=Math.max(320,g[0].W*1.35))g.push(taken[i++]);
  const BW=Math.ceil(Math.max(o.minw??320,...g.map(t=>t.W))/8)*8,n=g.length,F=new Float32Array(n*3*48*BW);
  g.forEach((t,k)=>{const[c,x]=doek(t.W,48),r=v[t.i],q=48/t.h;x.setTransform(q*t.ux,-q*t.uy,q*t.uy,q*t.ux,0,0);const px=r.cx-t.ux*t.w/2+t.uy*t.h/2,py=r.cy-t.uy*t.w/2-t.ux*t.h/2;x.transform(1,0,0,1,-px,-py);x.drawImage(bron,0,0);
   const d=x.getImageData(0,0,t.W,48).data,P=48*BW;for(let y=0,j=0;y<48;y++)for(let a=0;a<t.W;a++,j+=4){const z=k*3*P+y*BW+a;F[z]=d[j+2]/127.5-1;F[z+P]=d[j+1]/127.5-1;F[z+2*P]=d[j]/127.5-1}});
  const y=(await rec.run({[rec.inputNames[0]]:new ort.Tensor("float32",F,[n,3,48,BW])}))[rec.outputNames[0]],[,T,C]=y.dims,q=y.data;
  g.forEach((t,k)=>{let vorig=0,s="",z=0,m=0;for(let a=0;a<T;a++){let b=0,h=-1;const o0=(k*T+a)*C;for(let j=0;j<C;j++)if(q[o0+j]>h){h=q[o0+j];b=j}if(b&&b!=vorig){s+=b<=dict.length?dict[b-1]:" ";z+=h;m++}vorig=b}t.t=s.trim();t.c=m?z/m:0;const r=v[t.i];if(t.t&&t.c>=(o.min)&&(!r.t||t.c>r.c)){r.t=t.t;r.c=t.c;r.hoog=t.h;r.breed=t.w}})}
 const R=v.filter(r=>r.t).map(r=>({t:r.t,c:+r.c.toFixed(3),h:+(r.hoog/Math.max(bw,bh)).toFixed(4),x:+(r.cx/bw).toFixed(3),y:+(r.cy/bh).toFixed(3),w:+(r.breed/Math.max(bw,bh)).toFixed(3)}));
 return{r:R,n:v.length,W,H,det:Math.round(t1-t0),ms:Math.round(performance.now()-t0)}}
// ---- Van gelezen tekst naar een product ----
// letters die een lezer door elkaar haalt, krijgen dezelfde vorm
const vormF=w=>w.replace(/0/g,"o").replace(/[1ljı!|]/g,"i").replace(/5/g,"s").replace(/8/g,"b").replace(/rn/g,"m").replace(/vv/g,"w").replace(/q/g,"g").replace(/ii/g,"u");
function lev(a,b,max){const n=a.length,m=b.length;if(Math.abs(n-m)>max)return 9;let p=new Uint8Array(m+1),c=new Uint8Array(m+1);for(let j=0;j<=m;j++)p[j]=j;for(let i=1;i<=n;i++){c[0]=i;let k=i;const x=a.charCodeAt(i-1);for(let j=1;j<=m;j++){let v=p[j-1]+(x==b.charCodeAt(j-1)?0:1);if(p[j]+1<v)v=p[j]+1;if(c[j-1]+1<v)v=c[j-1]+1;c[j]=v;if(v<k)k=v}if(k>max)return 9;[p,c]=[c,p]}return p[m]}
let wvC=null;const lijktC=new Map();
function woordV(){const T=A.T(),D=A.D();if(wvC&&wvC.D==D&&wvC.N==T.length)return wvC;const m=new Map(),rij=new Map();
 T.forEach((t,i)=>{const w=t.split(" ").filter(Boolean),z=new Set();w.forEach((x,k)=>{if(x.length>1||/[a-z]/.test(x))z.add(x);if(k&&w[k-1].length>1&&x.length>1&&!/^\d/.test(x)&&!/^\d/.test(w[k-1]))z.add(w[k-1]+"+"+x)});for(const x of z){let l=rij.get(x);if(!l)rij.set(x,l=[]);l.push(i)}});
 const lijst=[...rij.keys()].map(k=>({k,v:vormF(k.replace("+","")),n:rij.get(k).length})),gram=new Map();lijst.forEach((o,i)=>{const s="^"+o.v+"$",g=new Set();for(let j=0;j+2<s.length;j++)g.add(s.slice(j,j+3));o.g=g.size;for(const x of g){let l=gram.get(x);if(!l)gram.set(x,l=[]);l.push(i)}});
 lijktC.clear();return wvC={D,N:T.length,rij,lijst,gram}}
// welke woorden uit onze productnamen kunnen dit zijn? -> [[woord,hoe goed]]
function lijktOp(w){const{lijst,gram}=woordV();if(lijktC.has(w))return lijktC.get(w);const v=vormF(w),L=v.length,uit=[];
 if(L<3){for(const o of lijst)if(o.v==v)uit.push([o.k,1]);lijktC.set(w,uit);return uit}
 const s="^"+v+"$",tel=new Map();let n=0;for(let j=0;j+2<s.length;j++){n++;for(const i of gram.get(s.slice(j,j+3))||[])tel.set(i,(tel.get(i)||0)+1)}
 const max=L<5?(L<4?0:1):L<8?1:L<12?2:3;
 for(const[i,t]of tel){const o=lijst[i],l=o.v.length;if(t<Math.max(1,(Math.min(n,o.g)-3*max)*.5))continue;
  if(o.v==v){uit.push([o.k,o.k.replace("+","")==w?1:.95]);continue}
  const d=Math.abs(l-L)<=max?lev(v,o.v,max):9;if(d<9){uit.push([o.k,1-d/Math.max(4,Math.min(l,L))*1.1]);continue}
  // een langer of korter woord: "aardbeien" en "aardbei", "volkorenbrood" en "volkoren"
  if(l>3&&L>3){if(v.startsWith(o.v)||o.v.startsWith(v))uit.push([o.k,Math.min(l,L)/Math.max(l,L)*.9]);else if(l>4&&L>4&&(v.endsWith(o.v)||o.v.endsWith(v)))uit.push([o.k,Math.min(l,L)/Math.max(l,L)*.8]);else if(l>5&&v.includes(o.v))uit.push([o.k,l/L*.8])}}
 const r=uit.filter(x=>x[1]>.45).sort((a,b)=>b[1]-a[1]).slice(0,60);lijktC.set(w,r);return r}
function zoek(regels,opt={}){if(!regels.length)return[];const T=A.T(),D=A.D(),N=T.length,{df}=wtel(),{rij}=woordV(),idf=n=>Math.log((N+1)/(n+1)),hm=Math.max(.02,...regels.map(r=>r.h)),W=[];
 const schoon=t=>norm(String(t).replace(/(\d+)(?:[.,]\d+)?\s*%/g," $1procent ")).split(" ").filter(Boolean);
 for(const r of regels){const g=r.c*(.3+.7*Math.min(1,r.h/hm*1.3)),w=schoon(r.t);w.forEach((x,k)=>{if(x.length>1)W.push({w:x,g});if(k&&w[k-1].length>1&&x.length>1)W.push({w:w[k-1]+x,g,p:1})})}
 // ook twee regels onder elkaar: "Ritter" / "Sport"
 const hit=new Map(),zet=(k,v,g)=>{const o=hit.get(k);if(!o)hit.set(k,{v,g});else{if(v>o.v)o.v=v;if(g>o.g)o.g=g}};
 for(const x of W){for(const[k,v]of lijktOp(x.w)){if(k.includes("+")){for(const y of k.split("+"))zet(y,v*(x.p?1:.97),x.g)}else zet(k,v,x.g)}
  for(const y of[...(VERT[x.w]||[]),...(SYN[x.w]||[])])if(!x.p)for(const[k,v]of lijktOp(y))if(v>.9&&!k.includes("+"))zet(k,v*.92,x.g)}
 const maten=[];for(const m of regels.map(r=>r.t).join(" | ").toLowerCase().matchAll(/(?:(\d+)\s*(?:x|×|\*)\s*)?(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g|ml|cl|dl|liter|ltr|l)(?=e?(?![a-z]))/g)){const e=m[3],v=parseFloat(m[2].replace(",","."))*(/^k/.test(e)?1000:/^g/.test(e)||/^ml/.test(e)?1:/^c/.test(e)?10:/^d/.test(e)?100:1000)*(+m[1]||1);if(v>=5)maten.push(v)}
 const pun=new Map();let groot=0;for(const[k,o]of hit){const l=rij.get(k);if(!l||STOPW.has(k)||VULW.has(k)||/^\d/.test(k)&&!/procent/.test(k))continue;const w=idf(l.length)*o.v;for(const i of l)pun.set(i,(pun.get(i)||0)+w*(.4+.6*o.g))}
 // de grootste woorden van de foto die wij kennen: die horen in de naam te staan
 const kern=[];const gezien=new Set();for(const x of W){if(x.p||gezien.has(x.w)||STOPW.has(x.w)||VULW.has(x.w)||/^\d/.test(x.w)&&!/procent/.test(x.w))continue;gezien.add(x.w);const l=[...lijktOp(x.w).filter(y=>y[1]>.7),...(VERT[x.w]||[]).filter(y=>rij.has(y)).map(y=>[y,.9])];if(!l.length)continue;const m=new Map();for(const[k,v]of l)for(const y of k.split("+"))m.set(y,Math.max(m.get(y)||0,v));kern.push({g:x.g*x.g*Math.min(...l.slice(0,3).map(y=>idf(rij.get(y[0]).length))),m})}
 const kd=[...pun].sort((a,b)=>b[1]-a[1]).slice(0,opt.kand||1500),uit=new Map(),kt=kern.reduce((a,x)=>a+x.g,0)||1;
 for(const[i]of kd){if(!on(D.rows[i][0]))continue;const ts=T[i].trim().split(" ").filter(t=>t.length>1&&!STOPW.has(t)&&!VULW.has(t)&&!(/^\d/.test(t)&&!/procent/.test(t)));if(!ts.length)continue;let a=0,b=0;ts.forEach((t,k)=>{const g=idf(df(t))*(k?1:1.15),h=hit.get(t);b+=g;if(h)a+=g*h.v*(.55+.45*h.g)});
  const rc=a/b;let p=0;for(const x of kern){let h=0;for(const t of ts){const v=x.m.get(t);if(v>h)h=v}p+=x.g*h}p/=kt;
  const m=inhR(i),f=!maten.length||!m?1:maten.some(x=>Math.abs(x-m)<=.03*m)?1.12:.93;
  const s=(.6*rc+.4*p)*f,g=nrG(i)||R(i)[0]+T[i],o=uit.get(g);if(!o||s>o.s)uit.set(g,{i,g:nrG(i),s,rc,p,f})}
 return[...uit.values()].sort((x,y)=>y.s-x.s||(y.g?winkelsG(y.g).length:1)-(x.g?winkelsG(x.g).length:1)).slice(0,opt.n||10)}
return{laad,lees,zoek}};
