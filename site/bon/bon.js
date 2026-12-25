// Bonnetjes lezen, helemaal op het eigen apparaat. De foto wordt nergens naartoe gestuurd en niet bewaard.
// Leesprogramma: Tesseract.js (Apache 2.0-licentie), staat in deze map.
(()=>{
const DIR=typeof document!="undefined"&&document.currentScript?document.currentScript.src.replace(/[^/]*$/,""):"";
const WINKELS=[["ah",/albert\s?hei[jy]?n|ah to go|\bah\s(?:xl|\d{4})|bonus\s?box/i],["jumbo",/jumbo/i],["lidl",/l[il1]d[l1i]/i],["aldi",/\baldi/i],["plus",/\bplus\s(?!punt|kaart|app)|plus\.nl|plus retail/i],["dirk",/\bdirk/i],["dekamarkt",/deka\s?markt/i],["hoogvliet",/hoogvliet/i],["vomar",/vomar/i],["spar",/\bspar\b/i],["poiesz",/poiesz/i],["ekoplaza",/ekoplaza/i],["kruidvat",/kruidvat/i],["trekpleister",/trekpleister/i],["gall",/gall\s?&?\s?gall/i]];
const NAMEN={ah:"Albert Heijn",jumbo:"Jumbo",lidl:"Lidl",aldi:"Aldi",plus:"Plus",dirk:"Dirk",dekamarkt:"DekaMarkt",hoogvliet:"Hoogvliet",vomar:"Vomar",spar:"Spar",poiesz:"Poiesz",ekoplaza:"Ekoplaza",kruidvat:"Kruidvat",trekpleister:"Trekpleister",gall:"Gall & Gall"};
const cijfer=s=>s.replace(/[OoQD]/g,"0").replace(/[lI|!]/g,"1").replace(/[S]/g,"5").replace(/[B]/g,"8").replace(/[Z]/g,"2");
const C="[\\dOoQDlI|!SBZ]";
const bedragRE=voor=>new RegExp("([-–—]\\s?)?€?\\s?"+voor+"("+C+"{1,3})\\s?[.,]\\s?("+C+"{2})(?![\\dA-Za-z]*[.,]?\\d)(\\s?[-–—])?","g");
// iPhones met iOS 16.3 of ouder kennen de eerste schrijfwijze niet; de tweede is iets minder precies
const BEDRAG=(()=>{try{return bedragRE("(?<![\\dA-Za-z.,])")}catch(e){return bedragRE("\\b")}})();
const r2=x=>Math.round(x*100)/100;
function bedragen(l){const uit=[];for(const m of l.matchAll(BEDRAG)){if(!/\d/.test(m[2]+m[3]))continue;uit.push({v:r2((m[1]||m[4]?-1:1)*(+cijfer(m[2])+ +cijfer(m[3])/100)),i:m.index,e:m.index+m[0].length})}return uit}

// Cijfers die op een vage bon op elkaar lijken
const DUBBEL={0:"869",1:"7",2:"7",3:"8",5:"6",6:"058",7:"12",8:"0369",9:"08"};
const lijkt=v=>{const n=Math.abs(v).toFixed(2),u=[];for(let i=0;i<n.length;i++)for(const d of DUBBEL[n[i]]||"")u.push(+(n.slice(0,i)+d+n.slice(i+1))*(v<0?-1:1));return u};
// Klopt de optelling net niet? Kijk of één of twee zulke cijfers het verklaren, en alleen als er maar één antwoord is.
function herstel(b){const doel=r2(b.totaal-b.som);if(!b.zeker||!b.regels.length||b.regels.length>60)return false;const K=[];b.regels.forEach((x,i)=>{for(const v of lijkt(x.t))K.push([i,v,r2(v-x.t)])});if(b.korting)for(const v of lijkt(b.korting))K.push([-1,v,r2(v-b.korting)]);
 let een=K.filter(k=>Math.abs(k[2]-doel)<.005).map(k=>[k]);if(!een.length)for(let i=0;i<K.length;i++)for(let j=i+1;j<K.length;j++)if(K[i][0]!=K[j][0]&&Math.abs(K[i][2]+K[j][2]-doel)<.005)een.push([K[i],K[j]]);
 if(een.length!=1)return false;for(const[i,v]of een[0]){if(i<0)b.korting=v;else{const x=b.regels[i];x.t=v;x.p=x.kg?x.p:r2(v/x.q)}}b.som=b.totaal;return true}

// Bij welk product hoort een korting? "BONUS KIPFILET -1,37" hoort bij de kipfilet, ook als hij onderaan de bon staat.
const woorden=n=>n.toLowerCase().normalize("NFD").replace(/[^a-z ]+/g," ").split(" ").filter(x=>x.length>2&&!/^(korting|bonus|actie|voordeel|gratis|prijs|halve|hamster\w*|stuks?|voor|euro?|uw|jouw|per|met|van|lidl|plus|box|bbox)$/.test(x));
function kortingBij(l,regels){const a=woorden(l);if(!a.length)return null;let best=null,m=0,gelijk=0;for(const x of regels){const w=woorden(x.n),n=a.filter(y=>w.some(z=>z==y||y.length>3&&z.startsWith(y)||z.length>3&&y.startsWith(z))).length/a.length;if(n>m){m=n;best=x;gelijk=0}else if(n==m&&n&&x.n!=best.n)gelijk=1}return m>=.5&&!gelijk?best:null}
// Twee foto's van dezelfde lange bon: de regels die op beide foto's staan, tellen we één keer.
function lijktOp(a,b){if(a==b)return 1;const n=a.length,m=b.length;if(!n||!m)return 0;let v=Array.from({length:m+1},(_,i)=>i);for(let i=1;i<=n;i++){const u=[i];for(let j=1;j<=m;j++)u[j]=Math.min(v[j]+1,u[j-1]+1,v[j-1]+(a[i-1]==b[j-1]?0:1));v=u}return 1-v[m]/Math.max(n,m)}
function plak(t1,t2){const R=t=>t.split("\n").map(x=>x.trim()).filter(x=>x.length>1),A=R(t1),B=R(t2),N=x=>x.toLowerCase().replace(/[^a-z0-9]/g,"");const a=A.map(N),b=B.map(N);
 // Aan de rand van een foto is een regel vaak half te zien: die mag overgeslagen worden
 for(let n=Math.min(40,a.length,b.length);n>1;n--)for(let ea=0;ea<3;ea++)for(let sb=0;sb<3;sb++){const s=a.length-ea-n;if(s<0||sb+n>b.length)continue;let som=0,min=1;for(let i=0;i<n;i++){const v=lijktOp(a[s+i],b[sb+i]);som+=v;if(v<min)min=v;if(v<.4)break}if(min>=.4&&som/n>=.75)return{t:[...A.slice(0,s+n),...B.slice(sb+n)].join("\n"),n}}
 return{t:[...A,...B].join("\n"),n:0}}

// Van losse tekst naar winkel, producten, korting en totaal
function ontleed(tekst){
 const regels=tekst.split("\n").map(x=>x.replace(/[“”"'`´~_=*#<>{}\[\]\\]/g," ").replace(/\s+/g," ").trim().replace(/^(?:[^\d\s]\s)+(?=[\p{L}\d])/u,"").replace(/\s[^\d\sB€-]$/,"")).filter(x=>x.length>1);
 const b={winkel:"",naam:"",datum:"",regels:[],korting:0,statiegeld:0,totaal:0,betaald:0,klopt:false};
 let klaar=false,wacht="",kop=0,onder=0;const keer={};
 regels.forEach((l,k)=>{if(!b.winkel&&k<14)for(const[id,re]of WINKELS)if(re.test(l)){b.winkel=id;b.naam=NAMEN[id];break}});
 if(!b.winkel){const alles=regels.join(" ");for(const[id,re]of WINKELS)if(re.test(alles)){b.winkel=id;b.naam=NAMEN[id];break}}
 for(const l of regels){const m=l.match(/(?:^|\D)(\d{1,2})\s?[-\/.]\s?(\d{1,2})\s?[-\/.]\s?(20\d{2}|\d{2})(?!\d)/);if(m&&+m[1]>0&&+m[1]<32&&+m[2]>0&&+m[2]<13){const j=m[3].length==2?"20"+m[3]:m[3];if(j>="2024"&&j<="2099"){b.datum=`${j}-${m[2].padStart(2,"0")}-${m[1].padStart(2,"0")}`;break}}}
 for(const l of regels){const am=bedragen(l),laag=l.toLowerCase().replace(/([a-z])0/g,"$1o").replace(/0(?=[a-z])/g,"o").replace(/([a-z])1/g,"$1l").replace(/1(?=[a-z])/g,"l");
  const tot=/\bt[o0]t[a4]{1,2}[l1i|]?\b|\btotaal|te\s?betalen|\btotal\b/.test(laag),sub=/sub\s?-?t|subt/.test(laag);
  if(am.length&&am.at(-1).v>0&&!/btw|excl|korting|voordeel|sub/.test(laag)&&(tot||/betaald|maestro|v\s?pay|visa|mastercard|debit|contant|\bpin|\beur\b/.test(laag))){const v=am.at(-1).v;keer[v]=(keer[v]||0)+1}
  if(/auth\.?\s*[a-z]?\s*code|akkoord|kaarthouder|kaartnr|kaart:|contactl|periode:|merchant/.test(laag)){wacht="";continue}
  if(/pinnen|pin\s?betaling|betaald|bankpas|maestro|v\s?pay|visa|mastercard|debit|contant|\bpin\b/.test(laag)){if(am.length&&am.at(-1).v>0&&!b.betaald)b.betaald=am.at(-1).v;if(b.regels.length&&am.length)klaar=true;continue}
  if(sub){onder=1;continue}
  if(tot&&!/korting|voordeel|btw|bonus|artikel|aantal|excl|netto|bruto|bespaard|punten|zegel/.test(laag)){if(am.length&&!b.totaal&&b.regels.length){b.totaal=Math.abs(am.at(-1).v);klaar=true}continue}
  if(klaar)continue;
  if(/btw|uw voordeel|jouw voordeel|je voordeel|waarvan|totale? (?:korting|voordeel|bonus)|totaal|bespaard|bonuskaart|kaartnummer|klantenkaart|airmiles|air miles|wisselgeld|terminal|transactie|kassa\b|bediend|filiaal|telefoon|\btel\b|www|\.nl\b|omschrijving|\bprijs\b.*\bbedrag|openingstijd|postcode|kvk/.test(laag)){wacht="";continue}
  // "2 x 1,05" of "0,512 kg x 2,99" op een eigen regel, of achter de naam
  const kg=l.match(/(\d{1,2}[.,]\s?\d{2,3})\s?k[g9]/i);
  const aantal=l.match(new RegExp("(?:^|\\s)(\\d{1,2})\\s?(?:st\\.?|stuks?)?\\s?[xX×*]{1,3}\\s?€?\\s?("+C+"{1,3}\\s?[.,]\\s?"+C+"{2})"))||null;
  const andersom=!aantal&&l.match(new RegExp("("+C+"{1,3}\\s?[.,]\\s?"+C+"{2})\\s?(?:EUR)?\\s?[xX×]{1,3}\\s?(\\d{1,2})(?!\\d|[.,])"));
  const q=aantal?+aantal[1]:andersom?+andersom[2]:0,p=aantal?bedragen(" "+aantal[2])[0]?.v:andersom?bedragen(" "+andersom[1])[0]?.v:0;
  let naam=l.slice(0,am.length?am[0].i:undefined);
  if(aantal)naam=l.slice(0,aantal.index);if(kg){const na=l.slice(kg.index+kg[0].length,am.at(-1)?.i).replace(/[\d.,€xX×*]+|\beur\b|\/?\s?kg\b|per/gi," ").trim();naam=kg.index<3&&(na.match(/\p{L}/gu)||[]).length>=3?na:l.slice(0,Math.min(naam.length,kg.index))}
  naam=naam.replace(/^\s*(\d{1,2})\s?[xX×]?\s+(?=\S*[A-Za-z])/,"").replace(/[^\p{L}\d%&.+\-\/ ]/gu," ").replace(/\s+/g," ").replace(/^[\s.\-\/+]+|[\s.\-\/+]+$/g,"").trim();
  const voor=l.match(/^\s*(\d{1,2})\s?[xX×]?\s+(?=\S*[A-Za-z])/),letters=(naam.match(/\p{L}/gu)||[]).length,echt=letters>=3,laatste=b.regels.at(-1);
  if(!am.length){wacht=echt?naam:"";continue}
  const w=am.at(-1).v;if(Math.abs(w)>400){continue}
  if(/korting|bonus|actie|voordeel|gratis|prijsverlag|lidl plus|hamster|halve prijs|\bbbox|\bafpr/.test(laag)||(w<0&&!/statieg|emball|retour/.test(laag))){const k=Math.abs(w);if(k>.004){b.korting=r2(b.korting-k);const v=kortingBij(l,b.regels)||(!onder&&laatste);if(v&&r2((v.kb||0)+k)<=v.t+.001)v.kb=r2((v.kb||0)+k)}if(laatste)laatste.k=1;wacht="";continue}
  if(/statieg|emball|\+?stg\b|retour/.test(laag)){b.statiegeld=r2(b.statiegeld+w);wacht="";continue}
  if((aantal||andersom||kg)&&!echt){ // regel met alleen een aantal: hoort bij de naam erboven
   const t=am.length>1||kg?w:r2(q*p);
   if(wacht){b.regels.push({n:wacht,q:q||1,p:q?p:t,t,kg:!!kg});wacht="";continue}
   if(laatste){if(q&&Math.abs(q*p-laatste.t)<.011){laatste.q=q;laatste.p=p}else if(q>1&&lijkt(laatste.t).includes(r2(q*p))){laatste.q=q;laatste.p=p;laatste.t=r2(q*p)}else if(kg&&Math.abs(w-laatste.t)<.011||kg)laatste.kg=true}
   continue}
  if(!echt){if(wacht&&am.length==1){b.regels.push({n:wacht,q:1,p:w,t:w});wacht=""}continue}
  wacht="";
  const e={n:naam,q:1,p:w,t:w};if(kg)e.kg=true;
  if(q&&p){e.q=q;e.p=p;e.t=am.length>1?w:r2(q*p)}
  else if(am.length>1){const u=am.at(-2).v,n=Math.round(w/u);if(u>0&&n>=1&&n<60&&Math.abs(n*u-w)<.011){e.q=n;e.p=u}else if(u>0)e.kg=true}
  else if(voor&&+voor[1]>1&&+voor[1]<25&&Math.abs(Math.round(w/+voor[1]*100)*+voor[1]-w*100)<.6){e.q=+voor[1];e.p=r2(w/e.q)}
  b.regels.push(e)}
 const som=r2(b.regels.reduce((a,x)=>a+x.t,0)+b.korting+b.statiegeld);b.som=som;
 // Het bedrag dat het vaakst bij "totaal", "betaald" of "EUR" staat, is het totaal. Zo kiezen we niet het bedrag zonder btw.
 const top=Object.entries(keer).sort((x,y)=>y[1]-x[1]);if(top[0]?.[1]>1&&top[0][1]>(top[1]?.[1]||0)&&Math.abs((b.totaal||0)-som)>.05)b.totaal=+top[0][0];
 if(!b.totaal)b.totaal=b.betaald||0;
 if(b.totaal&&b.betaald&&Math.abs(b.totaal-som)>.02&&Math.abs(b.betaald-som)<=.02)b.totaal=b.betaald;
 b.klopt=!!b.totaal&&b.regels.length>0&&Math.abs(som-b.totaal)<=.05;   // contant wordt afgerond op 5 cent
 b.zeker=!!b.totaal;if(!b.klopt&&herstel(b))b.klopt=true;if(!b.totaal&&som>0)b.totaal=som;
 return b}
const punten=b=>(b.klopt?1000:0)+(b.zeker?50:0)+(b.winkel?20:0)+Math.min(b.regels.length,60)-(b.zeker?Math.min(40,Math.abs(b.som-b.totaal)):0);

// ---- Foto voorbereiden ----
async function beeld(file){
 if(typeof createImageBitmap=="function")try{return await createImageBitmap(file,{imageOrientation:"from-image"})}catch(e){}
 const u=URL.createObjectURL(file);try{const i=new Image();i.src=u;await i.decode();return i}finally{setTimeout(()=>URL.revokeObjectURL(u),2000)}}
const doek=(w,h)=>{const c=document.createElement("canvas");c.width=Math.max(1,Math.round(w));c.height=Math.max(1,Math.round(h));return c};
const grijs=c=>{const d=c.getContext("2d",{willReadFrequently:true}).getImageData(0,0,c.width,c.height).data,g=new Uint8Array(c.width*c.height);for(let i=0,j=0;i<g.length;i++,j+=4)g[i]=(d[j]*77+d[j+1]*150+d[j+2]*29)>>8;return g};
// Waar ligt de bon? Zoekt het lichte vlak in de foto.
function uitsnede(img,W,H,soepel){if(soepel==2)return[0,0,W,H];const f=300/Math.max(W,H),c=doek(W*f,H*f),w=c.width,h=c.height;const cx=c.getContext("2d",{willReadFrequently:true});cx.drawImage(img,0,0,w,h);const px=cx.getImageData(0,0,w,h).data,g=new Uint8Array(w*h);for(let i=0,j=0;i<g.length;i++,j+=4)g[i]=Math.min(px[j],px[j+1],px[j+2]);const hist=new Array(256).fill(0);for(const v of g)hist[v]++;
 let som=0;hist.forEach((n,i)=>som+=n*i);let wb=0,sb=0,best=0,gr=128;for(let i=0;i<256;i++){wb+=hist[i];if(!wb||wb==g.length)continue;sb+=i*hist[i];const v=wb*(g.length-wb)*(sb/wb-(som-sb)/(g.length-wb))**2;if(v>best){best=v;gr=i}}
 if(soepel)gr*=.72;
 const kol=new Float32Array(w),rij=new Float32Array(h);for(let y=0;y<h;y++)for(let x=0;x<w;x++)if(g[y*w+x]>gr){kol[x]++;rij[y]++}
 const stuk=(a,n)=>{let A=0,B=0,a0=-1,gat=0;const m=Math.max(...a)*.35;for(let i=0;i<=a.length;i++){if(i<a.length&&a[i]>m){if(a0<0)a0=i;gat=0}else if(a0>=0&&(++gat>n||i==a.length)){if(i-gat-a0>B-A){A=a0;B=i-gat}a0=-1;gat=0}}return[A,B+1]};
 const[x0,x1]=stuk(kol,8),[y0,y1]=stuk(rij,14),deel=(x1-x0)*(y1-y0)/(w*h);
 if(deel<.08||deel>.93)return[0,0,W,H];const mx=w*.02,my=h*.015,X=Math.max(0,x0-mx)/f,Y=Math.max(0,y0-my)/f;return[X,Y,Math.min(W-X,(x1-x0+2*mx)/f),Math.min(H-Y,(y1-y0+2*my)/f)]}
// Schaduw en vouwen weghalen: vergelijk elke punt met de omgeving
function schoon(c,hard){const w=c.width,h=c.height,g=grijs(c),I=new Float64Array((w+1)*(h+1));for(let y=0;y<h;y++){let r=0;for(let x=0;x<w;x++){r+=g[y*w+x];I[(y+1)*(w+1)+x+1]=I[y*(w+1)+x+1]+r}}
 const s=Math.max(12,Math.round(w/36)),x=c.getContext("2d"),o=x.createImageData(w,h);for(let y=0;y<h;y++){const a=Math.max(0,y-s),b=Math.min(h,y+s+1);for(let i=0;i<w;i++){const l=Math.max(0,i-s),r=Math.min(w,i+s+1),m=(I[b*(w+1)+r]-I[a*(w+1)+r]-I[b*(w+1)+l]+I[a*(w+1)+l])/((b-a)*(r-l));let v=g[y*w+i]/Math.max(1,m);v=hard?(v<.8?0:255):Math.max(0,Math.min(255,(v-.45)/.5*255));const j=(y*w+i)*4;o.data[j]=o.data[j+1]=o.data[j+2]=v;o.data[j+3]=255}}x.putImageData(o,0,0);return c}
// Staat de bon scheef? Bij de juiste hoek zijn de regels het scherpst gescheiden.
function hoek(c){const f=420/c.width,k=doek(420,c.height*f);k.getContext("2d").drawImage(c,0,0,k.width,k.height);const g=grijs(k),w=k.width,h=k.height,P=[];for(let y=0;y<h;y+=1)for(let x=0;x<w;x+=2)if(g[y*w+x]<130)P.push(x-w/2,y-h/2);
 const meet=a=>{const s=Math.sin(a*Math.PI/180),q=Math.cos(a*Math.PI/180),b=new Float32Array(h*2+8);for(let i=0;i<P.length;i+=2)b[Math.round(P[i+1]*q-P[i]*s+h)]++;let v=0;for(let i=1;i<b.length;i++)v+=(b[i]-b[i-1])**2;return v};
 let best=0,m=meet(0)*1.03;for(let a=-12;a<=12;a+=.5){const v=meet(a);if(v>m){m=v;best=a}}return best}
function maak(img,draai,hard,breed,soepel){const W=img.width||img.naturalWidth,H=img.height||img.naturalHeight,[x,y,w,h]=uitsnede(img,W,H,soepel);
 const f=Math.min(breed/w,5200/h,3),b=doek(w*f,h*f),t=b.getContext("2d");t.imageSmoothingQuality="high";t.drawImage(img,x,y,w,h,0,0,b.width,b.height);schoon(b,hard);
 const a=draai===undefined?hoek(b):draai;if(!a)return{c:b,a};
 const u=doek(b.width,b.height),k=u.getContext("2d");k.fillStyle="#fff";k.fillRect(0,0,u.width,u.height);k.translate(u.width/2,u.height/2);k.rotate(-a*Math.PI/180);k.drawImage(b,-b.width/2,-b.height/2);return{c:u,a}}

// ---- Lezen ----
let werker=null,meld=()=>{};
const simd=()=>{try{return WebAssembly.validate(new Uint8Array([0,97,115,109,1,0,0,0,1,5,1,96,0,1,123,3,2,1,0,10,10,1,8,0,65,0,253,15,253,98,11]))}catch(e){return false}};
function laad(){if(werker)return werker;return werker=(async()=>{
 if(!window.Tesseract)await new Promise((ok,nee)=>{const s=document.createElement("script");s.src=DIR+"tesseract.min.js";s.onload=ok;s.onerror=()=>nee(Error("laden"));document.head.appendChild(s)});
 const w=await Tesseract.createWorker("nld",1,{workerPath:DIR+"worker.min.js",corePath:DIR+(simd()?"tesseract-core-simd-lstm.wasm.js":"tesseract-core-lstm.wasm.js"),langPath:DIR.replace(/\/$/,""),workerBlobURL:false,logger:m=>meld(m)});
 await w.setParameters({tessedit_pageseg_mode:"6",preserve_interword_spaces:"1",user_defined_dpi:"300"});return w})().catch(e=>{werker=null;throw e})}
async function lees(file,voortgang){
 let ronde=0;meld=m=>{if(!voortgang)return;if(m.status=="recognizing text")voortgang("lezen",Math.min(.98,(ronde+m.progress)/4));else voortgang("laden",m.progress||0)};
 const img=await beeld(file),w=await laad();let best=null,hk;
 for(const[hard,breed,psm,soepel]of [[false,1300,"6",0],[false,1300,"6",1],[true,1500,"4",0],[false,1500,"4",2]]){
  const{c,a}=maak(img,hk,hard,breed,soepel);if(hk===undefined&&soepel)hk=a;await w.setParameters({tessedit_pageseg_mode:psm});
  const{data}=await w.recognize(c);const b=ontleed(data.text);b.tekst=data.text;c.width=c.height=1;
  if(!best||punten(b)>punten(best))best=b;ronde++;if(best.klopt)break}
 img.close?.();return best}
// soort 0 = zoals hij is, 1 = grijs met meer contrast, 2 = iets kleiner en scheef, 3 en 4 = groter en in twee stukken. Zo leest de AI drie keer echt opnieuw.
// Voor de AI: knip de bon uit de foto en maak hem kleiner. Een lange bon gaat in twee stukken die elkaar overlappen, anders zijn de letters te klein.
async function snij(file,delen=2,max=9e5,soort=0){const img=await beeld(file),W=img.width||img.naturalWidth,H=img.height||img.naturalHeight,[x,y,w,h]=uitsnede(img,W,H,0),n=delen>2||delen>1&&h/w>1.7?2:1,uit=[];
 for(let i=0;i<n;i++){const hh=n>1?h*.56:h,yy=y+(i?h-hh:0);let f=Math.min(1,(soort==2?1240:1540)/Math.max(w,hh)),k=.82,d;if(Math.max(w,hh)<(soort>2?1300:900))f=Math.min(2,(soort>2?1540:1200)/Math.max(w,hh));for(let t=0;t<6;t++){const c=doek(w*f,hh*f),g=c.getContext("2d");g.imageSmoothingQuality="high";if(soort==2){g.fillStyle="#fff";g.fillRect(0,0,c.width,c.height);g.translate(c.width/2,c.height/2);g.rotate(.017);g.translate(-c.width/2,-c.height/2)}g.drawImage(img,x,yy,w,hh,0,0,c.width,c.height);if(soort==1||soort==4){const q=g.getImageData(0,0,c.width,c.height),a=q.data;for(let j=0;j<a.length;j+=4){let v=.3*a[j]+.59*a[j+1]+.11*a[j+2];v=(v-128)*1.35+140;a[j]=a[j+1]=a[j+2]=v<0?0:v>255?255:v}g.putImageData(q,0,0)}d=c.toDataURL("image/jpeg",k);if(d.length<max)break;k-=.1;f*=.9}uit.push(d)}img.close?.();return uit}
async function stop(){const w=werker;werker=null;try{(await w)?.terminate()}catch(e){}}
const api={snij,kortingBij,lees,ontleed,plak,stop,NAMEN};
if(typeof window!="undefined")window.Bon=api;if(typeof module!="undefined")module.exports=api;
})();
