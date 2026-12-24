// Maakt supermarktprijzen.html: wat kosten gewone boodschappen vandaag, per winkel?
// Een gewone pagina zonder app, zodat zoekmachines hem kunnen lezen en hij ook zonder JavaScript werkt.
// Dezelfde pagina komt er ook in het Engels, Turks, Arabisch, Pools en Oekraïens: spaarmand.nl/en, /tr, /ar, /pl en /uk.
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

// ---- De teksten in zes talen. n = hoeveel boodschappen, w = hoeveel winkels, d = de dag ----
const TAAL={
nl:{pad:"supermarktprijzen",naam:"Nederlands",loc:"nl-NL",maat:x=>x,meer:"en meer",alle:"bekijk alle winkels",sluit:"sluiten",per:"per verpakking",perK:"per kilo",
 titel:n=>`Supermarktprijzen van vandaag: ${n} gewone boodschappen vergeleken`,desc:w=>`Wat kosten melk, brood, eieren en andere gewone boodschappen vandaag? Vergelijk de prijzen van ${w} supermarkten. Elke dag bijgewerkt, gratis en zonder reclame.`,
 og:w=>`De prijzen van ${w} supermarkten naast elkaar. Elke dag bijgewerkt.`,h1:"Wat kosten gewone boodschappen vandaag?",sub:(d,n,w)=>`${d}. ${n} boodschappen bij ${w} supermarkten. Elke dag nieuw.`,
 intro:"Per boodschap zie je de laagste prijs en de winkel die daarbij hoort. Tik erop en je ziet alle winkels. We rekenen alles om naar dezelfde hoeveelheid, zodat je eerlijk vergelijkt.",
 doe:"Reken je eigen lijstje uit",app:"Open de app",bekijk:x=>`Bekijk ${x} in de app`,welk:"Welke supermarkt is het goedkoopst?",kopW:"Winkel",kopN:"Hoe vaak het goedkoopst",keer:n=>`${n} keer`,met:o=>`(${o} met ±)`,
 eigen:["Voor jouw eigen boodschappen kan het anders zijn.","Zet ze op een lijstje",", dan rekenen we het voor je uit."],hoe:"Zo rekenen we",
 p:["Per winkel nemen we het goedkoopste gewone product. Dat is meestal het huismerk. Is de verpakking groter of kleiner, dan rekenen we de prijs om. De prijs per verpakking staat er dan bij.",
  "De prijzen komen van de websites van de winkels en worden twee keer per dag bijgewerkt. Acties als 1+1 gratis staan erbij, maar tellen niet mee in de volgorde. Een lagere actieprijs telt wel mee."],
 ong:["± betekent ongeveer.","Albert Heijn weert automatische bezoekers en Lidl zet maar een deel van zijn prijzen op internet. Bij Lidl gebruiken we open data. Bij Albert Heijn nemen we de prijs van hetzelfde soort product bij Jumbo of Plus, want die drie vragen meestal evenveel. Weten we een prijs niet goed genoeg, dan staat de winkel er niet bij."],
 aldi:"Ook Aldi zet niet al zijn boodschappen op internet. Daarom staat Aldi er niet altijd bij.",kassa:"In de winkel kan een prijs anders zijn. De prijs aan de kassa geldt. Winkels betalen ons niet en kunnen geen plek kopen.",fout:"Klopt er iets niet? Mail"},
en:{pad:"en",naam:"English",loc:"en-GB",meer:"and more",alle:"see all shops",sluit:"close",per:"per pack",perK:"per kilo",maat:x=>x.replace("1 heel brood","1 whole loaf").replace("1 stuk","1 piece").replace("stuks","pieces").replace("rollen","rolls").replace("gram","g").replace("kilo","kg").replace("1 liter","1 litre").replace("1,5 liter","1.5 litres").replace(",","."),
 koppen:["Dairy and eggs","Bread and spreads","Vegetables and fruit","Meat and fish","Store cupboard","Drinks and snacks","Household and personal care"],
 titel:n=>`Supermarket prices in the Netherlands today: ${n} everyday groceries compared`,desc:w=>`What do milk, bread, eggs and other everyday groceries cost in the Netherlands today? Compare the prices of ${w} Dutch supermarkets. Updated every day, free and without ads.`,
 og:w=>`The prices of ${w} Dutch supermarkets side by side. Updated every day.`,h1:"What do everyday groceries cost today?",sub:(d,n,w)=>`${d}. ${n} groceries at ${w} supermarkets in the Netherlands. New every day.`,
 intro:"For each product you see the lowest price and the shop that has it. Tap it to see all shops. We convert everything to the same amount, so you compare fairly. The names of the products are in Dutch, just like in the shop.",
 doe:"Add up your own list",app:"Open the app",bekijk:x=>`See ${x} in the app`,welk:"Which supermarket is the cheapest?",hangt:n=>`No shop is the cheapest for everything. It depends on what you buy. Here you see how often each shop had the lowest price for these ${n} groceries. If two shops cost the same, both count.`,kopW:"Shop",kopN:"How often the cheapest",keer:n=>`${n} ×`,met:o=>`(${o} with ±)`,
 eigen:["For your own groceries it can be different.","Put them on a list"," and we work it out for you."],hoe:"How we calculate",
 p:["Per shop we take the cheapest ordinary product. That is usually the store brand. If the pack is bigger or smaller, we convert the price. The price per pack is then shown too.",
  "The prices come from the websites of the shops and are updated twice a day. Offers like 1+1 free are shown, but do not change the order. A lower sale price does count."],
 ong:["± means about.","Albert Heijn keeps out automatic visitors and Lidl puts only some of its prices on the internet. For Lidl we use open data. For Albert Heijn we take the price of the same kind of product at Jumbo or Plus, because those three usually charge the same. If we do not know a price well enough, the shop is not listed."],
 aldi:"Aldi does not put all its groceries on the internet either. That is why Aldi is not always listed.",kassa:"In the shop a price can be different. The price at the till counts. Shops do not pay us and cannot buy a place.",fout:"Is something wrong? Mail"},
tr:{pad:"tr",naam:"Türkçe",loc:"tr",meer:"ve diğerleri",alle:"tüm marketleri gör",sluit:"kapat",per:"/ paket",perK:"/ kilo",maat:x=>x.replace("1 heel brood","1 bütün ekmek").replace(/stuks?/,"adet").replace("rollen","rulo").replace("gram","g").replace("kilo","kg").replace("liter","litre"),
 koppen:["Süt ürünleri ve yumurta","Ekmek ve kahvaltılık","Sebze ve meyve","Et ve balık","Kiler","İçecek ve atıştırmalık","Ev ve kişisel bakım"],
 titel:n=>`Hollanda'da bugünkü market fiyatları: ${n} günlük ürün karşılaştırıldı`,desc:w=>`Süt, ekmek, yumurta ve diğer günlük ürünler bugün Hollanda'da ne kadar? ${w} marketin fiyatlarını karşılaştır. Her gün güncellenir, ücretsiz ve reklamsız.`,
 og:w=>`Hollanda'daki ${w} marketin fiyatları yan yana. Her gün güncellenir.`,h1:"Günlük ürünler bugün ne kadar?",sub:(d,n,w)=>`${d}. Hollanda'daki ${w} markette ${n} ürün. Her gün yeni.`,
 intro:"Her ürün için en düşük fiyatı ve o marketi görürsün. Tüm marketleri görmek için dokun. Adil karşılaştırman için her şeyi aynı miktara çeviririz. Ürün adları, marketteki gibi Hollandacadır.",
 doe:"Kendi listeni hesapla",app:"Uygulamayı aç",bekijk:x=>`Uygulamada gör: ${x}`,welk:"Hangi market en ucuz?",hangt:n=>`Hiçbir market her üründe en ucuz değil. Ne aldığına bağlı. Burada, bu ${n} üründe her marketin kaç kez en düşük fiyatı verdiğini görürsün. İki marketin fiyatı aynıysa ikisi de sayılır.`,kopW:"Market",kopN:"Kaç kez en ucuz",keer:n=>`${n} kez`,met:o=>`(${o} tanesi ±)`,
 eigen:["Senin alışverişin için farklı olabilir.","Ürünlerini listeye ekle",", biz senin için hesaplayalım."],hoe:"Nasıl hesaplıyoruz",
 p:["Her markette en ucuz normal ürünü alırız. Bu genelde marketin kendi markasıdır. Paket daha büyük veya daha küçükse fiyatı çeviririz. O zaman paket fiyatı da yanında yazar.",
  "Fiyatlar marketlerin internet sitelerinden gelir ve günde iki kez güncellenir. 1+1 gibi kampanyalar gösterilir ama sıralamayı değiştirmez. Daha düşük indirimli fiyat sayılır."],
 ong:["± yaklaşık demektir.","Albert Heijn otomatik ziyaretçileri engeller, Lidl ise fiyatlarının yalnızca bir kısmını internete koyar. Lidl için açık veri kullanırız. Albert Heijn için Jumbo veya Plus'taki aynı tür ürünün fiyatını alırız, çünkü bu üçünün fiyatı genelde aynıdır. Bir fiyatı yeterince iyi bilmiyorsak o market listede yer almaz."],
 aldi:"Aldi de tüm ürünlerini internete koymaz. Bu yüzden Aldi her zaman listede değildir.",kassa:"Markette fiyat farklı olabilir. Kasadaki fiyat geçerlidir. Marketler bize para ödemez ve yer satın alamaz.",fout:"Yanlış bir şey mi var? Yaz:"},
ar:{pad:"ar",naam:"العربية",loc:"ar-u-nu-latn",dir:"rtl",meer:"وغيرها",alle:"عرض كل المتاجر",sluit:"إغلاق",per:"للعبوة",perK:"للكيلو",maat:x=>x.replace("1 heel brood","رغيف كامل").replace("1 stuk","قطعة واحدة").replace("stuks","قطع").replace("rollen","لفات").replace("gram","غرام").replace("kilo","كيلو").replace("liter","لتر").replace("ml","مل"),
 koppen:["الألبان والبيض","الخبز وما يوضع عليه","الخضار والفواكه","اللحوم والأسماك","المؤونة","المشروبات والوجبات الخفيفة","المنزل والعناية الشخصية"],
 titel:n=>`أسعار السوبرماركت في هولندا اليوم: مقارنة ${n} منتجًا يوميًا`,desc:w=>`كم سعر الحليب والخبز والبيض والمنتجات اليومية الأخرى في هولندا اليوم؟ قارن أسعار ${w} من المتاجر الهولندية. تُحدَّث كل يوم، مجانًا وبدون إعلانات.`,
 og:w=>`أسعار ${w} من المتاجر الهولندية جنبًا إلى جنب. تُحدَّث كل يوم.`,h1:"كم سعر المشتريات اليومية اليوم؟",sub:(d,n,w)=>`${d}. ${n} منتجًا في ${w} من المتاجر في هولندا. جديد كل يوم.`,
 intro:"لكل منتج ترى أقل سعر والمتجر الذي يبيعه. اضغط عليه لترى كل المتاجر. نحوّل كل شيء إلى الكمية نفسها لكي تكون المقارنة عادلة. أسماء المنتجات بالهولندية، كما في المتجر.",
 doe:"احسب قائمتك",app:"افتح التطبيق",bekijk:x=>`عرض ${x} في التطبيق`,welk:"أي سوبرماركت هو الأرخص؟",hangt:n=>`لا يوجد متجر هو الأرخص في كل شيء. الأمر يعتمد على ما تشتريه. هنا ترى كم مرة كان لكل متجر أقل سعر بين هذه المنتجات (${n}). إذا تساوى السعر في متجرين، نحتسب الاثنين.`,kopW:"المتجر",kopN:"كم مرة كان الأرخص",keer:n=>`${n} ×`,met:o=>`(${o} مع ±)`,
 eigen:["قد يختلف الأمر في مشترياتك أنت.","ضعها في قائمة"," ونحن نحسبها لك."],hoe:"كيف نحسب",
 p:["نأخذ من كل متجر أرخص منتج عادي. غالبًا يكون من ماركة المتجر نفسه. إذا كانت العبوة أكبر أو أصغر، نحوّل السعر، ويظهر سعر العبوة بجانبه.",
  "تأتي الأسعار من مواقع المتاجر وتُحدَّث مرتين في اليوم. العروض مثل 1+1 مجانًا تظهر، لكنها لا تغيّر الترتيب. أما السعر المخفّض فيُحتسب."],
 ong:["± تعني تقريبًا.","يمنع Albert Heijn الزوار الآليين، ويضع Lidl جزءًا فقط من أسعاره على الإنترنت. في Lidl نستخدم بيانات مفتوحة. وفي Albert Heijn نأخذ سعر المنتج من النوع نفسه في Jumbo أو Plus، لأن الأسعار في هذه المتاجر الثلاثة متساوية عادةً. إذا لم نعرف السعر جيدًا، فلا يظهر المتجر في القائمة."],
 aldi:"لا يضع Aldi أيضًا كل منتجاته على الإنترنت. لذلك لا يظهر دائمًا في القائمة.",kassa:"قد يختلف السعر في المتجر. السعر عند الصندوق هو المعتمد. المتاجر لا تدفع لنا ولا يمكنها شراء مكان.",fout:"هل هناك خطأ؟ راسلنا:"},
pl:{pad:"pl",naam:"Polski",loc:"pl",meer:"i inne",alle:"zobacz wszystkie sklepy",sluit:"zamknij",per:"za opakowanie",perK:"za kilogram",maat:x=>x.replace("1 heel brood","1 cały chleb").replace("1 stuk","1 sztuka").replace("stuks","sztuk").replace("rollen","rolek").replace("gram","g").replace("kilo","kg").replace("1 liter","1 litr").replace("liter","litra"),
 koppen:["Nabiał i jajka","Pieczywo i dodatki","Warzywa i owoce","Mięso i ryby","Spiżarnia","Napoje i przekąski","Dom i higiena"],
 titel:n=>`Ceny w supermarketach w Holandii dzisiaj: porównanie ${n} zwykłych produktów`,desc:w=>`Ile kosztują dziś w Holandii mleko, chleb, jajka i inne codzienne zakupy? Porównaj ceny w ${w} holenderskich supermarketach. Codziennie nowe ceny, za darmo i bez reklam.`,
 og:w=>`Ceny w ${w} holenderskich supermarketach obok siebie. Codziennie aktualizowane.`,h1:"Ile kosztują dziś codzienne zakupy?",sub:(d,n,w)=>`${d}. Porównanie ${n} produktów w ${w} supermarketach w Holandii. Codziennie nowe ceny.`,
 intro:"Przy każdym produkcie widzisz najniższą cenę i sklep, który ją ma. Dotknij, aby zobaczyć wszystkie sklepy. Przeliczamy wszystko na tę samą ilość, żeby porównanie było uczciwe. Nazwy produktów są po niderlandzku, tak jak w sklepie.",
 doe:"Policz swoją listę",app:"Otwórz aplikację",bekijk:x=>`Zobacz w aplikacji: ${x}`,welk:"Który supermarket jest najtańszy?",hangt:n=>`Żaden sklep nie jest najtańszy we wszystkim. To zależy od tego, co kupujesz. Tu widzisz, ile razy każdy sklep miał najniższą cenę dla tych ${n} produktów. Jeśli w dwóch sklepach cena jest taka sama, liczymy oba.`,kopW:"Sklep",kopN:"Ile razy najtańszy",keer:n=>`${n} ×`,met:o=>`(${o} z ±)`,
 eigen:["Dla Twoich zakupów może być inaczej.","Wpisz je na listę",", a my policzymy to za Ciebie."],hoe:"Jak liczymy",
 p:["W każdym sklepie bierzemy najtańszy zwykły produkt. Najczęściej jest to marka własna sklepu. Jeśli opakowanie jest większe lub mniejsze, przeliczamy cenę. Wtedy obok podajemy też cenę za opakowanie.",
  "Ceny pochodzą ze stron internetowych sklepów i są aktualizowane dwa razy dziennie. Promocje typu 1+1 gratis pokazujemy, ale nie zmieniają one kolejności. Niższa cena promocyjna się liczy."],
 ong:["± oznacza około.","Albert Heijn blokuje automatycznych gości, a Lidl podaje w internecie tylko część swoich cen. Dla Lidla używamy otwartych danych. Dla Albert Heijn bierzemy cenę tego samego rodzaju produktu w Jumbo lub Plus, bo te trzy sklepy mają zwykle takie same ceny. Jeśli nie znamy ceny wystarczająco dobrze, sklepu nie ma na liście."],
 aldi:"Aldi też nie podaje w internecie wszystkich produktów. Dlatego nie zawsze jest na liście.",kassa:"W sklepie cena może być inna. Liczy się cena przy kasie. Sklepy nam nie płacą i nie mogą kupić miejsca.",fout:"Coś się nie zgadza? Napisz:"},
uk:{pad:"uk",naam:"Українська",loc:"uk",meer:"та інші",alle:"показати всі магазини",sluit:"закрити",per:"за упаковку",perK:"за кілограм",maat:x=>x.replace("1 heel brood","1 цілий хліб").replace("1 stuk","1 штука").replace("stuks","штук").replace("rollen","рулонів").replace("gram","г").replace("kilo","кг").replace("1 liter","1 літр").replace("liter","літра").replace("ml","мл"),
 koppen:["Молочне та яйця","Хліб і намазки","Овочі та фрукти","М’ясо та риба","Бакалія","Напої та снеки","Дім і гігієна"],
 titel:n=>`Ціни в супермаркетах Нідерландів сьогодні: порівняння ${n} звичайних товарів`,desc:w=>`Скільки сьогодні в Нідерландах коштують молоко, хліб, яйця та інші щоденні продукти? Порівняй ціни ${w} нідерландських супермаркетів. Щодня нові ціни, безкоштовно й без реклами.`,
 og:w=>`Ціни ${w} нідерландських супермаркетів поруч. Оновлюється щодня.`,h1:"Скільки сьогодні коштують щоденні покупки?",sub:(d,n,w)=>`${d}. Порівняння ${n} товарів у ${w} супермаркетах Нідерландів. Щодня нові ціни.`,
 intro:"Для кожного товару ти бачиш найнижчу ціну й магазин, де вона є. Торкнися, щоб побачити всі магазини. Ми перераховуємо все на однакову кількість, щоб порівняння було чесним. Назви товарів нідерландською, як у магазині.",
 doe:"Порахуй свій список",app:"Відкрити застосунок",bekijk:x=>`Дивитися в застосунку: ${x}`,welk:"Який супермаркет найдешевший?",hangt:n=>`Жоден магазин не є найдешевшим у всьому. Це залежить від того, що ти купуєш. Тут видно, скільки разів кожен магазин мав найнижчу ціну на ці товари (усього ${n}). Якщо у двох магазинах ціна однакова, рахуємо обидва.`,kopW:"Магазин",kopN:"Скільки разів найдешевший",keer:n=>`${n} ×`,met:o=>`(${o} з ±)`,
 eigen:["Для твоїх покупок може бути інакше.","Додай їх до списку",", і ми порахуємо за тебе."],hoe:"Як ми рахуємо",
 p:["У кожному магазині ми беремо найдешевший звичайний товар. Найчастіше це власна марка магазину. Якщо упаковка більша чи менша, ми перераховуємо ціну. Тоді поруч стоїть і ціна за упаковку.",
  "Ціни беремо із сайтів магазинів і оновлюємо двічі на день. Акції на кшталт 1+1 безкоштовно ми показуємо, але порядок вони не змінюють. Нижча акційна ціна враховується."],
 ong:["± означає приблизно.","Albert Heijn не пускає автоматичних відвідувачів, а Lidl публікує в інтернеті лише частину цін. Для Lidl ми використовуємо відкриті дані. Для Albert Heijn беремо ціну такого самого товару в Jumbo або Plus, бо в цих трьох магазинах ціни зазвичай однакові. Якщо ми не знаємо ціну достатньо добре, магазину в списку немає."],
 aldi:"Aldi теж публікує в інтернеті не всі товари. Тому він не завжди є в списку.",kassa:"У магазині ціна може бути іншою. Діє ціна на касі. Магазини нам не платять і не можуть купити місце.",fout:"Щось не так? Напиши:"}};
const TALEN=Object.keys(TAAL),ADRES=t=>"https://spaarmand.nl/"+TAAL[t].pad;

// Namen die hier anders zijn dan in het woordenboek van de app (dat is om te zoeken, dit is om te lezen)
const ANDERS={"jonge kaas":["young Dutch cheese","genç Hollanda peyniri","جبنة هولندية خفيفة","młody ser","молодий сир"],kwark:["","","جبن قريش (كوارك)"],margarine:["","","مارجرين"],macaroni:["","dirsek makarna"],vissticks:["","balık parmak"],tomatenblokjes:["","","","krojone pomidory","нарізані помідори"]};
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

// woorden = het woordenboek van de app (boodschappen.txt): Nederlands -> [Engels, Turks, Arabisch, Pools, Oekraïens]
export function maak(groepen,datum,taal="nl",woorden=null){
 const L=TAAL[taal],nl=taal=="nl",alle=groepen.flatMap(g=>g.items),d=new Date(datum+"T12:00:00Z"),dag=new Intl.DateTimeFormat(L.loc,{weekday:"long",day:"numeric",month:"long",year:"numeric",timeZone:"Europe/Amsterdam"}).format(d);
 const groot=x=>x[0].toLocaleUpperCase(taal)+x.slice(1),naam=x=>nl?x.naam:groot((k=>ANDERS[x.woord]?.[k]||woorden.get(x.woord)?.[k]||x.naam)(TALEN.indexOf(taal)-1));
 const winst=new Map();for(const x of alle)for(const r of x.rijen)if(r.per<=x.rijen[0].per+.005){const w=winst.get(r.winkel)||[0,0];w[0]++;w[1]+=r.ong;winst.set(r.winkel,w)}
 const vaak=[...winst].map(([w,[n,o]])=>[w,n,o]).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])),nW=new Set(alle.flatMap(x=>x.rijen.map(r=>r.winkel))).size,geschat=alle.some(x=>x.rijen.some(r=>r.ong));
 const beste=x=>x.rijen.filter(r=>r.per<=x.rijen[0].per+.005),app="./"+(nl?"":"?taal="+taal),lijst=l=>nl?en(l):l.join(", ");
 const blok=x=>{const b=beste(x),id=x.woord.replace(/ /g,"-");
  return`<details id="${id}"><summary><span class="n">${E(naam(x))} <small>${E(L.maat(x.hoeveel))}</small></span><span class="p">${b.every(r=>r.ong)?"± ":""}${eur(b[0].per)}</span><span class="w">${E(b.length>3?b.slice(0,3).map(r=>r.winkel).join(", ")+" "+L.meer:lijst(b.map(r=>r.winkel)))}</span></summary>
<ul>${x.rijen.map(r=>`<li><span class="s"><i style="background:${KLEUR[r.id]}"></i>${E(r.winkel)}</span><b dir="ltr">${r.ong?"± ":""}${eur(r.per)}</b><span class="m">${nl?"":'<bdi lang="nl">'}${E(r.naam)}${r.maat&&!r.naam.toLowerCase().replace(/\s/g,"").includes(r.maat.toLowerCase().replace(/\s/g,""))?" · "+E(r.maat):""}${nl?"":"</bdi>"}${r.anders?` · <bdi dir="ltr">${eur(r.prijs)}</bdi> ${/^1 kg \(ca/.test(r.maat)?L.perK:L.per}`:""}${r.actie?` · ${nl?E(r.actie):`<bdi lang="nl">${E(r.actie)}</bdi>`}`:""}</span></li>`).join("")}</ul>
<p><a href="${app}#zoek=${encodeURIComponent(x.woord)}">${E(L.bekijk(nl?x.naam.toLowerCase():naam(x)))}</a></p></details>`};
 const zeker=vaak.map(([w,n,o])=>[w,n-o]).filter(x=>x[1]).sort((a,b)=>b[1]-a[1]).slice(0,3),half=vaak.filter(([w,n,o])=>o>n/2&&zeker[0]&&n>=zeker[0][1]),
  wie=nl?`Geen enkele winkel is overal het goedkoopst. Het hangt af van wat je koopt. Van deze ${alle.length} boodschappen `+(zeker.length?`had ${en(zeker.map(([w,n])=>`${E(w)} er ${n}`))} voor de laagste prijs. Kosten twee winkels evenveel, dan tellen ze allebei.${half.map(([w,n])=>` ${E(w)} had er ${n}, maar die prijzen weten we ongeveer.`).join("")}`:"verschilt het per product."):L.hangt(alle.length),titel=L.titel(alle.length);
 return`<!DOCTYPE html>
<html lang="${taal}"${L.dir?` dir="${L.dir}"`:""}>
<head>
<meta charset="utf-8">
<link rel="canonical" href="${ADRES(taal)}">
${TALEN.map(t=>`<link rel="alternate" hreflang="${t}" href="${ADRES(t)}">`).join("\n")}
<link rel="alternate" hreflang="x-default" href="${ADRES("en")}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${titel} – Spaarmand</title>
<meta name="description" content="${E(L.desc(nW))}">
<meta name="theme-color" content="#1f5fbf">
<meta property="og:title" content="${E(titel)}">
<meta property="og:description" content="${E(L.og(nW))}">
<meta property="og:image" content="https://spaarmand.nl/delen.png">
<meta property="og:url" content="${ADRES(taal)}">
<meta property="og:locale" content="${{nl:"nl_NL",en:"en_GB",tr:"tr_TR",ar:"ar_AR",pl:"pl_PL",uk:"uk_UA"}[taal]}">
<script type="application/ld+json">${JSON.stringify({"@context":"https://schema.org","@type":"WebPage",name:titel,url:ADRES(taal),inLanguage:taal,dateModified:datum,isPartOf:{"@type":"WebSite",name:"Spaarmand",url:"https://spaarmand.nl/"}})}</script>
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
.p{font:800 1.35rem/1.1 "Sofia Sans Condensed",sans-serif;text-align:end;direction:ltr}
.w{grid-column:1/-1;color:var(--good);font-weight:600;font-size:.92rem}.w::after{content:" · ${L.alle}";color:var(--mut);font-weight:500}
details[open] .w::after{content:" · ${L.sluit}"}
ul{list-style:none;margin:0;padding:0 .9rem}
li{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:0 .8rem;padding:.5rem 0;border-top:1.5px solid var(--line)}
.s{font-weight:600}.s i{display:inline-block;width:.7rem;height:.7rem;border-radius:50%;margin-inline-end:.45rem}
.m{grid-column:1/-1;color:var(--mut);font-size:.86rem;overflow-wrap:anywhere}
details p{margin:.2rem .9rem .9rem}
table{border-collapse:collapse;width:100%}td,th{text-align:start;padding:.45rem 0;border-bottom:1.5px solid var(--line);font-weight:600}td:last-child,th:last-child{text-align:end}
th{color:var(--mut);font-size:.88rem}
.doe{display:inline-block;background:#ffd166;color:#16243a;font-weight:800;text-decoration:none;border-radius:14px;padding:.9rem 1.3rem;margin:.4rem 0}
.tl{margin:1rem 0 0;font-size:.95rem}header .tl a{color:#fff;display:inline-block;padding:.35rem .1rem;margin-inline-end:.8rem}header .tl b{display:inline-block;padding:.35rem .1rem;margin-inline-end:.8rem}
.uit p{margin:.5rem 0}footer{margin:2.5rem 0;color:var(--mut);font-size:.92rem;border-top:1.5px solid var(--line);padding-top:1.2rem}
</style>
</head>
<body>
<header><div class="wr"><div class="t"><a class="logo" href="${app}"><img src="icon.svg" width="36" height="36" alt="">Spaarmand</a><a class="app" href="${app}">${L.app}</a></div>
<h1>${L.h1}</h1>
<p>${L.sub(groot(dag),alle.length,nW)}</p>
<nav class="tl" aria-label="${nl?"Andere talen":"Languages"}">${TALEN.map(t=>t==taal?`<b>${TAAL[t].naam}</b>`:`<a href="${TAAL[t].pad}" lang="${t}" hreflang="${t}">${TAAL[t].naam}</a>`).join(" ")}</nav></div></header>
<main class="wr">
<p>${L.intro}</p>
<p><a class="doe" href="${app}">${L.doe}</a></p>
${groepen.map(g=>`<h2>${E(nl?g.kop:L.koppen[GROEPEN.findIndex(x=>x[0]==g.kop)])}</h2>\n${g.items.map(blok).join("\n")}`).join("\n")}
<h2 id="goedkoopste-supermarkt">${L.welk}</h2>
<p>${wie}</p>
<table><thead><tr><th scope="col">${L.kopW}</th><th scope="col">${L.kopN}</th></tr></thead><tbody>${vaak.map(([w,n,o])=>`<tr><td>${E(w)}</td><td>${L.keer(n)}${o?` <small>${L.met(o)}</small>`:""}</td></tr>`).join("")}</tbody></table>
<p>${L.eigen[0]} <a href="${app}">${L.eigen[1]}</a>${L.eigen[2]}</p>
<div class="uit"><h2>${L.hoe}</h2>
${L.p.map(x=>`<p>${x}</p>`).join("\n")}
${geschat?`<p><b>${L.ong[0]}</b> ${L.ong[1]}</p>`:""}
<p>${L.aldi}</p>
<p>${L.kassa}</p></div>
<footer>${L.fout} <a href="mailto:info@spaarmand.nl">info@spaarmand.nl</a>.<br><a href="${app}">Spaarmand</a>${nl?' · <a href="hulpverleners">Voor hulpverleners</a> · <a href="winkels">Voor winkels</a> · <a href="privacy">Privacy</a>':""}</footer>
</main>
</body>
</html>
`}

function main(){
 const site=process.argv[2]||HIER,{idx,prijzen}=leesPrijzen(path.join(site,"prijzen"),WINKELS),api=zoeker(prijzen,path.join(site,"index.html"));
 const namen=Object.fromEntries(idx.stores.map(s=>[s.id,s.n])),g=bereken(api,namen),n=g.reduce((a,x)=>a+x.items.length,0);
 if(n<MIN_PRODUCTEN)throw Error(`maar ${n} boodschappen gevonden, de pagina blijft zoals hij was`);
 const woorden=new Map();for(const l of fs.readFileSync(path.join(site,"boodschappen.txt"),"utf8").split("\n")){const d=l.split("|");if(l[0]!="#"&&d.length==6)for(const x of d[0].split(","))woorden.set(x.trim().toLowerCase(),d.slice(1).map(y=>y.split(",")[0].trim()))}
 for(const t of TALEN)fs.writeFileSync(path.join(site,TAAL[t].pad+".html"),maak(g,idx.date,t,woorden));
 // zoekmachines zien aan de datum dat er iets nieuws is
 const s=path.join(site,"sitemap.xml"),paden=["",...TALEN.map(t=>TAAL[t].pad)].join("|");
 if(fs.existsSync(s))fs.writeFileSync(s,fs.readFileSync(s,"utf8").replace(RegExp(`(<loc>https://spaarmand\\.nl/(?:${paden})</loc>)(?:<lastmod>[^<]*</lastmod>)?`,"g"),`$1<lastmod>${idx.date}</lastmod>`));
 console.log(`supermarktprijzen.html: ${n} boodschappen, in ${TALEN.length} talen`)}
if(import.meta.url==pathToFileURL(process.argv[1]||"").href)main();
