"""Herkent precies hetzelfde product bij verschillende winkels: zelfde merk, zelfde soort, zelfde inhoud.

    Dirk   "Unox Knaks mager"             400 g   \\
    Jumbo  "Unox Magere Knaks 400 g"      400 g    }  krijgen hetzelfde groepsnummer
    Spar   "Unox magere knaks"            400 Gram /
    Plus   "Unox Magere party knaks 34st" 400 g       'party' is een ander product: niet koppelen

Zo werkt het:
1. merk       alleen producten met een echt merk doen mee. "AH halfvolle melk" of "komkommer" is nergens anders precies hetzelfde.
2. inhoud     '6 x 330 ml', '1,98 l' en '6-pack 33 cl' zijn gelijk; een fles van 1 liter en 4 x 250 ml niet.
3. woorden    in één schrijfwijze: 'magere' = 'mager', 'pils' = 'pilsener', 'champignon saus' = 'champignonsaus'.
4. vulwoorden ('voordeelpak', 'original', 'maaltijdmix') mogen aan één kant ontbreken. Verkoopt één winkel het product mét en
              zónder dat woord, dan maakt het woord daar dus wel verschil en koppelen we niets.
5. prijs      ligt een prijs heel ver van de rest, dan is het waarschijnlijk toch iets anders.

Bij twijfel koppelen we niet: liever een koppeling te weinig dan een verkeerde. Hebben twee producten een barcode, dan beslist die.
"""
import collections
import hashlib
import math
import re
import unicodedata

# ---------------- merken ----------------
# Merken van één woord vinden we vanzelf: een woord dat bij meer winkels vooraan staat en bijna nooit ergens anders.
# Hieronder staan merken van meer woorden, en merken die ook een gewoon woord zijn.
MERKEN = """1 de beste|7 up|a trade|a vogel|a. vogel|aa drink|aardappel anders|active o2|after eight|air wick|almondy|anta flu|apple bandit|arm hammer|babybel|bakker joop|bar le duc|baktat|beautiful immunity|ben jerrys|best for|beurre trefle|bio today|
blue band|blue wonder|boerderij chips|bros|brugge|cafe intencion|cafe nova|cafe royal|captain morgan|care plus|caribbean gold|casa del|casa italiana|casa mayor|casa modena|chicken tonight|choco sweet|clean wash|club mate|coca cola|coco rico|
color reus|completa|cote dor|crispy melba|crystal clear|daily chef|de cecco|de friesche|de heer|de kleine keuken|de klok|de kuyper|de ruijter|de vegetarische slager|de vergulde hand|del monte|den eelder|disney|dolce gusto|douwe egberts|dr beckmann|
dr oetker|dr pepper|dr. beckman|dr. beckmann|dr. oetker|dr. pepper|duo penotti|dutch bakery|earth wheat|eat me|echte boter|echte enkhuizer|eko mak|ellas kitchen|elvive|euro patisserie|fairtrade original|ferrero nutella|fever tree|filipinos|fire up|fish tales|
five elephants|fraiche dor|fresca doro|fresh easy|fruity juice|funny candy|fuze tea|garden gourmet|go tan|gold dry|good boy|good good|gouden carolus|gourmet gold|gourmet mon petit|gourmet natures|gourmet perle|gourmet revelations|gran espanoso|
gran pavesi|grand italia|grand marnier|grand sud|grey goose|gulden draak|gum soft|happy earth|head shoulders|heksenkaas|hertog jan|holland foodz|holland hopjes|holland jersey|home made|hot coldrex|i am|i heart|imperial|jack daniels|jack links|
jan|java food|jean wouters|john altman|john frieda|john west|johnnie walker|jos poell|jules destrooper|kanis gunnink|karmeliet|karvan cevitam|king|kitkat|kit kat|koh thai|l or|l oreal|la baleine|la bonne|la chinata|la chouffe|la colombara|la lorraine|
la molisana|la morena|la trappe|la vache qui rit|label 5|le petit|le rustique|lekker bekkie|lemon plus|licor 43|lion|look o look|loving blends|m ms|mama|marques|martini|mee chun|mexicano|milky way|mister freed|mister kitchen|misty bluey|mogu mogu|
monkey shoulder|monte christo|moet chandon|mr proper|mr. proper|mullermilk|nature valley|natures charm|new wave|new way|njoy|no fairytales|o2 life|ocean spray|old amsterdam|old el paso|on oats|oral b|oreo|ouzo 12|palm|perfect fit|peter pan|
petit filous|petits filous|pink lady|port salut|pur natur|pure plus|pure via|purina one|rebel meat|red band|red bull|red phoenix|rio mare|rio sevilla|rolo|royal canin|royal club|royal greenland|safari|saint agur|sam mills|san daniele|san marco|
san miguel|san pellegrino|santa maria|simon levelt|simply 0|smart gum|smarties|snack a jacks|snelle jelle|so vegan|soma|sou sou|spring home|st agur|st bernardus|st. bernardus|st. florent|stella artois|sum sam|sun|sunny field|sweet baby|swirl|
the famous grouse|the good|this isnt|tiger balm|tony chocolonely|tonys chocolonely|tripel karmeliet|tropical aloe|tuc|van de boom|van delft|van der ende|van der hoog|van dijk|van dijks|van dobben|van doorn|van gils|van gilse|van melle|van nelle|
van vliet|van wijngaardens|vaseline|vegetarische slager|vergulde hand|villa maria|villa massa|vis marine|vitamin well|wc eend|weight care|whole earth|wieger ketellapper|wild romance|wild wing|witte kruis|witte reus|wybert|xxl fit|xxl nutrition|
yum yum|zaanse hoeve|zeeuws meisje|zwarte kip|zwarte reus""".replace("\n", "").split("|")
# Woorden die vaak vooraan staan, maar geen merk zijn.
GEEN_MERK = set("ambachtelijk ambachtelijke slagerskwaliteit twee three two hands brouwerij gebrouwen koolraap bosuien friethoes e. a. s. kleinste be first paper export crew formule raw mini maxi verse vers xl xxl extra los "
                "biologisch biologische bio vegan vegetarisch vegetarische glutenvrij luxe huiswijn verspakket maaltijdsalade feestelijk lokale lokaal streek witte rode groene gele blauwe zwarte bruine grote kleine halfvolle volle magere "
                "jonge oude belegen gerookte gebakken gegrilde gesneden geraspte diepvries houdbare zoete zure pittige hollandse italiaanse franse griekse spaanse turkse chocolade melk kaas brood koek thee koffie chips bier wijn "
                "rauwe gevulde gemarineerde scharrel kip rund varkens zalm tonijn boeren roomboter volkoren speltbrood tarwe meergranen appel peer banaan tomaat komkommer paprika sla ui aardappelen".split())
# Hetzelfde merk, anders geschreven.
ZELFDE_MERK = {"tonys chocolonely": "tony chocolonely", "coca": "coca cola", "dr oetker": "dr. oetker", "de vegetarische slager": "vegetarische slager", "bio today": "biotoday", "heksnkaas": "heksenkaas", "l or": "lor", "dr beckmann": "dr. beckmann",
               "dr. beckman": "dr. beckmann", "van dijks": "van dijk", "tonys": "tony chocolonely", "tony": "tony chocolonely", "saint agur": "st agur", "petits filous": "petit filous", "airwick": "air wick", "redbull": "red bull", "redband": "red band",
               "tripel karmeliet": "karmeliet", "mr. proper": "mr proper", "dr pepper": "dr. pepper", "kit kat": "kitkat", "de vergulde hand": "vergulde hand", "st. bernardus": "st bernardus", "a. vogel": "a vogel", "l oreal": "loreal", "purina one": "purina", "granditalia": "grand italia", "7 up": "7up", "ferrero nutella": "nutella"}

# ---------------- inhoud ----------------
GEWICHT = {"g": 1, "gr": 1, "grm": 1, "gram": 1, "grams": 1, "kg": 1000, "kgram": 1000, "kilo": 1000, "kilogram": 1000}
VOLUME = {"ml": 1, "milliliter": 1, "mililiter": 1, "cl": 10, "centiliter": 10, "dl": 100, "deciliter": 100, "l": 1000, "liter": 1000, "litre": 1000, "ltr": 1000, "lt": 1000}
MAAT = re.compile(r"(?<![a-z0-9.])(?:(\d+)\s*(?:x|\*|(?:stuks?|st|-?pack)\s+(?:a|van)\s)\s*)?(\d+(?:\.\d+)?)\s*(mill?iliter|centiliter|deciliter|kilogram|kgram|grams|gram|grm|gr|kilo|kg|ml|cl|dl|liter|litre|ltr|lt|g|l)s?(?![a-z0-9])")
DOOS = re.compile(r"(?<![a-z0-9.])(\d+) ?x ?(\d+) ?x ?(?=\d+(?:\.\d+)? ?(?:ml|cl|l|g|gr|gram|kg)(?![a-z0-9]))")
EXTRA = re.compile(r"(?<![a-z0-9.])(\d{1,2})\+(\d{1,2})(?: gratis)?(?= ?(?:x|st|stuks?|rol|rollen|pack)(?![a-z]))")   # '7+1 x 330 ml' zijn er acht
PACK = re.compile(r"(?<![a-z0-9.,])(\d+)\s*-?\s*(?:pack|pck|x(?=\s|$))(?![a-z0-9])")
STUKS = re.compile(r"(?<![a-z0-9.,])(?:(\d+)\s*(?:x|\*)\s*)?(\d+)\s*(?:stuks?|st|zakjes|capsules|cups|pads|rollen|rol|tabletten|tabs|wasbeurt(?:en)?|wassen|wasjes|wasb|wb|sc|plakken|plakjes|theezakjes|koffiecups|koffiepads|sachets|sticks?|eieren|porties|doekjes|vellen|repen|tampons|"
                   r"bruistabletten|paar|bolletjes|blikjes|flesjes|blikken|flessen|luiers|luierbroekjes)(?![a-z0-9])")
BABY_MERK = {"nestle", "olvarit", "ellas kitchen", "de kleine keuken", "organix", "bonbebe", "hipp", "nutrilon", "bambix"}   # '6+' is hier vanaf 6 maanden
FRIS_MERK = {"sisi", "fanta", "raak", "crystal clear", "dubbelfrisss", "hero", "rivella", "karvan cevitam", "slimpie", "taksi", "wicky", "7up", "pepsi", "coca cola", "sprite"}   # '0%' is hier nul suiker
WASBEURT = re.compile(r"(?<![a-z0-9.])(\d+) ?(?:wasbeurt(?:en)?|beurten|wassen|wasjes|wasb|wb|sc)(?![a-z])")   # 'sc' en 'wb' schrijven Plus en DekaMarkt
VEEL = re.compile(r"\b(multipack|sixpack|tray|krat|kratje|(?:\d+\s*-?\s*)?pack|duopack)\b")
TELT = {"ah", "jumbo", "dirk", "dekamarkt", "vomar"}   # deze winkels zetten er altijd bij dat het 4 x 250 ml is; bij de andere weten we het niet zeker


def kaal(t):
    t = unicodedata.normalize("NFKD", str(t or "").lower()).encode("ascii", "ignore").decode()
    t = re.sub(r"['`]", "", re.sub(r"(?<=\d),(?=\d)", ".", t)).replace("&", " ")
    return " ".join(re.sub(r"[^a-z0-9.%+*]+", " ", t).split())


def _tel_op(n):
    """'7+1 x 330ml' -> '8 x 330ml'. Een losse '2+1 gratis' zegt niets over het product en gaat weg."""
    if "+" not in n:
        return n
    n = EXTRA.sub(lambda m: str(int(m[1]) + int(m[2])), n)
    return re.sub(r"(?<![a-z0-9.])\d{1,2} ?\+ ?\d{1,2} gratis\b", " ", n)


def inhoud(naam, maat=""):
    """(soort, totaal, aantal): ('l', 1980, 6) is zes blikjes, samen 1980 ml; ('g', 400, 1); ('st', 24, 1) is 24 stuks. Aantal 1 = één verpakking of onbekend.
    Gewicht en volume tellen als hetzelfde soort ('w'), want de ene winkel schrijft yoghurt in gram en de andere in milliliter."""
    n, z, gev = _tel_op(kaal(naam)), kaal(maat), None
    n, dozen = DOOS.subn(lambda m: f"{int(m[1]) * int(m[2])} x ", n)   # '4 x 6 x 330 ml' is 24 x 330 ml, ook al staat er bij de maat maar '6 x 330 ml'
    in_naam = [m for m in MAAT.finditer(n)]
    if dozen and in_naam:
        z = ""
    for t, lijst in ((z, None), (n, in_naam)):
        for m in lijst if lijst is not None else MAAT.finditer(t):
            v = float(m[2]) * {**GEWICHT, **VOLUME}[m[3]]
            if v > 0:
                gev = (v, int(m[1]) if m[1] else 1, m[3] in VOLUME)
        if gev:
            break
    if gev:
        v, a, vol = gev
        if a == 1:   # '6-pack' of '6 x' staat soms alleen in de naam, en dan is de maat die van één stuk of van alles samen
            m = in_naam[-1] if in_naam else None
            los = float(m[2]) * {**GEWICHT, **VOLUME}[m[3]] if m else 0
            p = PACK.search(n) or PACK.search(z)
            k = int(m[1]) if m and m[1] else int(p[1]) if p else 1
            if 1 < k <= 48:
                if m and m[1] and abs(los * k - v) < .02 * v:   # '6 x 330 ml' en de maat is het totaal
                    v = los
                elif m and m[1] and abs(los - v) < .02 * v:     # '6 x 330 ml' en de maat is die van één
                    pass
                elif not (m and m[1]):                          # '4-pack' zonder x: de maat is het totaal, behalve als het één blikje lijkt
                    if not (vol and v <= 500):
                        v = v / k
                a = k
        return ("l" if vol else "g"), round(v * a, 1), a
    for t in (z, n):
        m = STUKS.search(t)
        if m and int(m[2]) > 0:
            return "st", int(m[2]) * int(m[1] or 1), 1
    return None


# Bij deze merken staat de inhoud soms in wasbeurten en soms in liters, en heet hetzelfde wasmiddel bij elke winkel anders.
WAS_MERK = set("ariel robijn dreft persil omo sunil lenor silan fleuril dash".split()) | {"witte reus", "color reus", "zwarte reus"}


# ---------------- woorden ----------------
ZINNEN = [(re.compile(a), b) for a, b in [   # vaste uitdrukkingen in één woord
    (r"(?<![\d.])0(?:\.0)? ?% ?(?:vet|fat)\b", " 0%v "), (r"(?<![\d.])(\d+(?:\.\d+)?) ?% ?(?:vet|fat)\b", r" \1% "), (r"(?<![\d.])0 ?% (?:suikers?|sugars?)(?: toegevoegd)?\b", " 0% "),
    (r"\b(\d+) ?\+? ?(?:m|mnd|mnden|maand|maanden|months?)\b ?\+?", r" \1mnd "), (r"\b(\d) ?\+? ?(?:jaar|jr)\b ?\+?", lambda m: f" {int(m[1]) * 12}mnd "),
    (r"\b(?:alcohol ?(?:vrije?|free|arme?)|zonder alcohol|non alcoholic)\b|(?<![\d.])0(?:\.\d)? ?%(?!v)|(?<![\d.])0\.0(?![\d%])", " alcoholvrij "),
    (r"\bzonder toegevoegde suikers?\b|\bgeen toegevoegde suikers?\b|\bno added sugars?\b", " ztsuiker "),
    (r"\b(?:zero|no) (?:suikers?|sugars?)\b", " zero "),
    (r"\bsuiker ?vrije?\b|\bsugar ?free\b|\bzonder suikers?\b", " suikervrij "),
    (r"\bgluten ?vrije?\b|\bgluten ?free\b|\bzonder gluten\b", " glutenvrij "),
    (r"\blactose? ?vrije?\b|\blactose ?free\b", " lactosevrij "),
    (r"(?<=[a-z])\+(?=[a-z])", " "), (r"\b(super|normaal|normal|long|large|maxi|night|nacht)\+", r" \1 plus "),   # 'men+care', en 'super+' is een andere maat dan 'super'
    (r"\btouch(?: of)? lenor(?: unstop\w*)?\b|\bunstop\w*(?: touch)?(?: of)?(?: lenor)?\b", " unstoppables "), (r"\bsens\b", " sensation "),
    (r"\boriginal taste\b", " original "), (r"\btwist ?off\b", " "), (r"\bsiz\b", " soep in zak "), (r"\blactofree\b", " lactosevrij "),
    (r"\bwater (?=koolzuur|bruisend|licht bruisend|zonder prik|niet bruisend)", " mineraalwater "),
    (r"\bcaff?eine? ?(?:vrije?|free)\b|\bdecaf(?:e|eine)?\b|\bdecafeine\b", " cafeinevrij "),
    (r"\b(?:zero|zonder|no) caff?eine?\b", " cafeinevrij "),
    (r"\bkoolzuur ?vrije?\b|\bzonder koolzuur\b|\bniet bruisend\b|\bzonder prik\b", " koolzuurvrij "),
    (r"\bkoolzuur ?houdende?\b|\bmet koolzuur\b|\bmet bubbels\b", " bruisend "),
    (r"\b(?:parfum|ongeparfumeerde?) ?vrije?\b|\bzonder parfum\b|\bongeparfumeerd\b", " parfumvrij "),
    (r"\bextra (?:vierge|vergine|virgin|verge)\b", " extravierge "),
    (r"\bparty ?pac?k\b", " partypack "), (r"\bfamily ?pac?k\b", " familiepak "), (r"\bkant (?:en )?klaar\b", " kantenklaar "), (r"\bready to drink\b", " "),
    (r"\bcup a soup\b", " cupasoup "), (r"\b(?:ice ?tea|ijs ?thee)\b", " icetea "), (r"\b(\d) ?in ?(\d)\b", r" \1in\2 "), (r"\ball in (?:1|one)\b", " allin1 "),
    (r"\bcool ?(?:can|blik)\b|\bcool$", " coolcan "), (r"\b(?:value ?pack|value)\b", " voordeelpak "), (r"\b(?:lang ?lekker|lekker lang)\b", " houdbaar "), (r"\bdeo ?(?=spray|roll|stick)", " deodorant "),
    (r"\banti ?transpirant\b|\bantiperspirant\b", " antitranspirant "), (r"\b(\w{4,}?)(?:en)?smaak\b", r" \1 "), (r"\b\d+x\d*\b", " "), (r"\bmilk chocolate\b", " melk chocolade "), (r"\bhigh ?protein\b", " eiwit "), (r"\bt ?shirt\b", " tshirt "), (r"\bpeanut butter\b", " pindakaas "), (r"\b(?:stukjes noot|pindakaas noot)\b", " pindakaas stukjes pinda "), (r"\b(?:snel ?)?filter ?(?:koffie|maling)\b|\bsnel ?filter\b", " filterkoffie "), (r"\bsterkte \d+\b", " "),
]]
WEG = set("de het een en van voor met in op per ca circa a aan the and y x el la le les i st stuk stuks pak pakje pot potje zak zakje bak bakje beker bekertje doos doosje tray tube kuip kuipje verpakking los losse nieuw nieuwe new smaak smaken "
          "soort statiegeld incl inclusief winkel houder dop schroefdop draaidop mono om te bij uit for flavour flavor flavoured geur pouch with and".split())
VERPAKKING = {"blik": "blik", "blikje": "blik", "blikjes": "blik", "blikken": "blik", "can": "blik", "cans": "blik", "fles": "fles", "flesje": "fles", "flesjes": "fles", "flessen": "fles", "petfles": "fles", "knijpfles": "fles", "topdown": "fles", "fl": "fles", "pet": "fles", "bl": "blik", "krat": "krat", "kratje": "krat"}
# het eerste woord is hoe we het schrijven
ZELFDE = {}
for _r in """pils pilsener pilsner pilsen|original originele origineel orgineel orginele originals originale|biologisch bio biologische organic|chocolade choco chocolat chocolate|friet frites fries patat|noodle noodles noedel noedels|rijst rice|bbq barbecue barbeque|
kebab kebap|roze rose|marshmallow marshmallows mallow mallows|digestive digestives digestif|nacht night|normaal normal|knackebrod knackerbrod knackebrood knackebrot|fondue fondu|marmelade marmalade|salami salame|zout zoute gezouten salted|zoet zoete sweet|
koek koeken koekje koekjes|cookie cookies|reep repen reepje bar bars|filterkoffie snelfilterkoffie snelfiltermaling snelfilter|koffiebonen koffieboon|koffiepads koffiepad pads|capsules capsule koffiecups koffiecup cups koffiecapsules wascapsules wascapsule wasmiddelcapsules wasmiddelcapsule caps pods pod|oploskoffie instantkoffie|
classic classics klassiek klassieke classico|naturel natural naturale|blokjes blokje|stukjes stukje|tortilla tortillas|wrap wraps|snoep candy snoepjes|ijs icecream|mais corn|kokos coconut|ananas pineapple|aardbei aardbeien strawberry|framboos frambozen raspberry|
kers kersen cherry|appel appels apple|banaan bananen banana|citroen lemon|limoen lime|sinaasappel sinaasappels sinaas sinas orange|perzik peach|bosvruchten bosvrucht bosfruit|vanille vanilla|caramel karamel|hazelnoot hazelnoten hazelnut|
amandel amandelen almond|pinda pindas peanut|kaas cheese|ui uien uitjes onion|knoflook garlic|tomaat tomaten tomato|champignon champignons|kip chicken kippen|rund runder rundvlees beef|varken varkens varkensvlees|zalm salmon|tonijn tuna|garnaal garnalen|
vol volle|halfvol halfvolle|mager magere|licht lichte light lite|heet hete hot|mild milde|extra xtra|groot grote|klein kleine|fijn fijne|grof grove|jong jonge|oud oude old olde|wit witte white|zwart zwarte black|groen groene green|rood rode red|bruin bruine|
donker donkere dark|puur pure|vers verse|echt echte|gerookt gerookte|gegrild gegrilde|vegetarisch vegetarische vega veggie|plantaardig plantaardige|spray deospray bodyspray|inlegkruisjes inlegkruisje inleg|douchegel douche showergel shower|houdbaar houdbare hb|vet vette fat|thee tea|natuurlijk natuurlijke|authentiek authentieke|
tandenborstel tandenborstels|bruisend sparkling|passievrucht passie passionfruit passion maracuja|kleur color colour colors|droog droogvoer|nat natvoer|yoghurt yogurt yoghourt|mayonaise mayo|peper pepper|pepermunt peppermint|munt mint|saus sauce|soep soup|boter butter|melk milk|kruiden kruid herbs|noten noot nuts|gember ginger|honing honey|suiker suikers sugar|soja soya|
frans franse french|engels engelse english|italiaans italiaanse italian|grieks griekse greek|thais thaise thai|indiaas indiase indian|chinees chinese|mexicaans mexicaanse mexican|hollands hollandse|belgisch belgische|tropisch tropische tropical|
turks turkse turkish|japans japanse japanese|koreaans koreaanse korean|mini minis|maxi maxis|muffin muffins|donut donuts|burger burgers|worst worsten|schijfjes schijfje|plakken plakjes plak|bolletjes bolletje|vruchten vrucht|bessen bes|groente groenten|
bouillon bouillons|kruiden kruidig|bitterballen bitterbal|frikandel frikandellen|kroket kroketten croquet croquetten|kruidenboter|eiwit protein proteine proteins|bodem bodems|poeder powder waspoeder|vloeibaar vloeibare vloeib vloebaar vloeiboer|active actief actieve|water wasser|parfumvrij ongeparfumeerd""".replace("\n", "").split("|"):
    for _x in _r.split():
        ZELFDE.setdefault(_x, _r.split()[0])
VAST = {"chips": "chips", "koek": "koek", "cookie": "cookie", "reep": "reep", "kaas": "kaas", "kers": "kers", "kerst": "kerst", "puree": "puree", "puur": "puur", "blokjes": "blokjes", "stukjes": "stukjes", "plakken": "plakken", "kruiden": "kruiden",
        "bessen": "bessen", "ijs": "ijs", "room": "room", "rum": "rum", "roos": "roos", "roze": "roze", "peer": "peer", "peper": "peper", "vis": "vis", "vlees": "vlees", "melk": "melk", "mais": "mais", "vers": "vers", "noten": "noten", "thais": "thais"}

# Vulwoorden: mogen aan één kant ontbreken, bij elk merk.
NEUTRAAL = """original naturel classic regular traditioneel traditionele standaard kantenklaar voordeelpak voordeelverpakking voordeel voordeelfles voordeelpot familiepak familieverpakking gezinsverpakking multipack grootverpakking uitdeelzak uitdeelzakje
uitdeelzakjes partypack pack duopack twinpack wikkel strooier echt heerlijk heerlijke lekker lekkere premium msc asc oven airfryer style stijl styl luxe gekoeld ambachtelijk ambachtelijke hollands belgisch maat tablet tabletten
natuurlijk authentiek uitdeel uitdeelpak kleinverpakking gvp vdv""".split()
# Woorden die zeggen wat voor soort product het is. Ze mogen ontbreken, maar twee verschillende soorten zijn nooit hetzelfde.
SOORT = {}
for _s, _w in {"bier": "bier pils speciaalbier abdijbier trappist trappistenbier", "wijn": "wijn", "gin": "gin", "rum": "rum", "whisky": "whisky whiskey", "vodka": "vodka wodka", "likeur": "likeur", "koek": "koek biscuit biscuits", "snoep": "snoep", "drop": "drop", "kauwgom": "kauwgom",
               "lolly": "lolly lollys", "chips": "chips", "ontbijtkoek": "ontbijtkoek", "thee": "thee", "koffie": "koffie oploskoffie", "sap": "sap vruchtensap vruchtendrank vruchtendrink fruitdrank fruitdrink", "siroop": "siroop limonadesiroop", "fris": "frisdrank", "water": "mineraalwater bronwater", "hond": "hond honden hondenvoer hondensnack hondensnacks "
               "hondenbrokken hondensnoepjes", "kat": "kat katten kattenvoer kattensnack kattensnacks kattenbrokken kattensnoepjes", "luier": "luiers luierbroekjes", "verband": "maandverband verband", "tandpasta": "tandpasta", "deodorant": "deodorant", "was": "wasmiddel",
               "pizza": "pizza", "knackebrod": "knackebrod", "toetje": "toetje toetjes dessert", "granen": "ontbijtgranen cereals", "mosterd": "mosterd", "margarine": "margarine", "tortilla": "tortilla", "gerecht":
               "wereldgerecht wereldgerechten wg maaltijdpakket pakket spaghetteria pastagerecht maaltijd", "snack": "snack snacks hapjes"}.items():
    for _x in _w.split():
        SOORT[_x] = _s
# Vulwoorden die dat alleen bij sommige merken zijn
PER_MERK = [tuple(set(re.split(r"\s*\|\s*", t.strip())) for t in regel) for regel in [
    ("mix|kruidenmix|maaltijdmix|basis|basismix|bakmix|seasoning|seasoningmix", "honig|conimex|knorr|maggi|koopmans|verstegen|silvo|euroma|calve|molensteen|wijko|lassie|hak|heinz|padifood|inproba|kikkoman|gwoon|melkan|santa maria|old el paso|"
     "dr. oetker|1 de beste|go tan|grand italia|fairtrade original|koh thai|jean baton|daily chef"),
    ("kaas|roomkaas|smeerkaas", "castello|philadelphia|leerdammer|milner|beemster|president|boursin|eru|maaslander|apetina|zuivelmeester|slankie|babybel|kiri|monchou|bettine|westland|wahid|chavroux|paturain|galbani|heksenkaas|uniekaas|vergeer|parrano|"
     "garlan|zanetti|old amsterdam|port salut|la vache qui rit|danish chef|st agur|le rustique"),
    ("chocolade|melk|melkchocolade|chocolaatjes|reep|chocoladereep|chocoladerepen|melkchocoladereep", "kitkat|bros|kinder|mars|twix|toblerone|snickers|bounty|smarties|rolo|lion|maltesers|celebrations|milka|merci|daim|verkade|milky way|m ms|after eight"),
    ("vegetarisch|plantaardig|vegan", "vivera|valess|vegetarische slager|garden gourmet|beyond|redefine|quorn|tivall|rebel meat"),
    ("thais|indiaas|chinees|mexicaans|italiaans|koreaans|japans|indonesisch|indonesische|surinaams|surinaamse|vietnamees|vietnamese|turks|grieks|frans", "knorr|conimex|maggi|honig|padifood|inproba|go tan|saitaku|fairtrade original|chicken tonight"),
    ("taart|versiering|taartdecoratie|decoratie|decoratiestrooisel", "dr. oetker"),
    ("ijs|roomijs|ijsjes|ijsje", "hertog|ben jerrys|magnum|ola|haagen|cornetto|calippo|solero|raket|clevers|oppo|ijsboerke"),
    ("tripel", "karmeliet"), ("antitranspirant", "dove|rexona|sanex"), ("sinaasappel", "fanta"), ("citroen|limoen", "sprite|7up"), ("cola", "pepsi|dr. pepper"), ("icetea|thee", "lipton|fuze tea|arizona"), ("chocolademelk", "chocomel"), ("lady", "tena"), ("viskraam", "iglo"),
    ("smaakfavoriet", "unox"), ("saus|pastasaus", "pataks|grand italia|bertolli|dolmio|barilla|mutti"), ("chocolade|reep|chocoladereep|tablet", "tony chocolonely|cote dor|lindt|ritter|claro"),
    ("allin1|3in1|4in1|5in1", "ariel|robijn|dreft|persil|omo|witte reus|sun|finish|o.b.|lenor"), ("wasmiddel|vloeibaar|complete|compleet|capsules", "|".join(WAS_MERK)), ("klein|krachtig|k|stralend|velvet|classics|collections|specials|wasstrips|advanced", "robijn"),
    ("plusje|odor|defense|geurbescherming|geurbestrijding|vlekverwijdering|vlekverwijderaar|oxi|protection|bescherming|revita", "ariel"), ("vegan", "mentos|fruittella|red band|autodrop|venco|klene|katja|look o look|van melle|skittles|smint|lonka"),
    ("plantaardig|vegan", "mayoneur|alpro|oatly|becel|bona|zeeuws meisje|flora|sense"), ("nat|droog|adult|maaltijdzakjes|brokjes|brokken|rijk", "cesar|whiskas|sheba|felix|gourmet gold|gourmet perle|perfect fit|pedigree|smuldier|purina|frolic|kitekat|iams|royal canin|bonzo"),
    ("drink|drinkyoghurt|yoghurtdrink", "optimel|vifit"), ("infusion|biologisch", "clipper"), ("tradizionali|tradizionale", "grand italia"),
    ("pasta", "grand italia|barilla|de cecco|primoro|rummo|la molisana|daily chef|duo penotti|nutella|lotus"), ("hazelnootpasta|cacao", "nutella"),
]]
# Deze woorden maken altijd verschil, ook als bijna alles van een merk zo heet.
MAAKT_UIT = """zero light licht suikervrij ztsuiker alcoholvrij cafeinevrij mager halfvol vol mini maxi xl xxl extra dubbel tripel blond puur wit bruin donker melk zout zoet ongezouten ongezoet vers diepvries houdbaar kruiden knoflook tomaat kip rund zalm mix party
gemengd radler jong oud belegen plakken blokjes stukjes geraspt barista spiced spicy strong gel vloeibaar poeder nat droog kids baby shampoo conditioner aardbei framboos kers appel peer banaan citroen limoen sinaasappel perzik mango ananas kokos bosvruchten
vanille caramel hazelnoot amandel pinda munt gember honing cranberry tropisch cassis druif watermeloen meloen abrikoos pruim rabarber menthol eucalyptus chocolade rood groen zwart""".split()
TEGENDEEL = [{"vers", "diepvries", "houdbaar"}, {"hond", "kat"}, {"nat", "droog"}]
MEER_SOORTEN = re.compile(r"\b(of|diverse|alle|varianten|variaties|soorten|assortiment|verschillende|combineren|m\.u\.v|div)\b")


def stam(x):
    """'magere' -> 'mager', 'tomaten' -> 'tomat', 'tomaat' -> 'tomat'. Grof, maar voor alle winkels gelijk."""
    if len(x) < 4 or re.search(r"\d", x):
        return x
    for _ in range(2):
        if len(x) > 4 and x.endswith("en"):
            x = x[:-2]
        elif len(x) > 4 and x.endswith("e"):
            x = x[:-1]
        elif len(x) > 4 and x.endswith("s") and x[-2] not in "su":
            x = x[:-1]
        else:
            break
        if len(x) > 2 and x[-1] == x[-2] and x[-1] not in "aeiou":
            x = x[:-1]
    x = re.sub(r"([aeou])\1", r"\1", x)
    return x[:-1] + {"v": "f", "z": "s"}[x[-1]] if x[-1] in "vz" else x


_STAM = {}


def woord(x):
    if x not in _STAM:
        y = ZELFDE.get(x, x)
        _STAM[x] = VAST.get(y) or stam(y)
    return _STAM[x]


NEUTRAAL_S = {woord(x) for x in NEUTRAAL}
SOORT_S = {woord(x): s for x, s in SOORT.items()}
MAAKT_UIT_S = {woord(x) for x in MAAKT_UIT}
TEGEN_S = [{woord(x) for x in g} for g in TEGENDEEL]
PER_MERK_S = [({woord(x) for x in w}, m) for w, m in PER_MERK]
GEUR_S = {woord(x) for x in "paradise secret tropical spa zwitsal kokos morgenfris pink bohemian blossom mystery".split()}
PLUS_S = {woord(x) for x in "active ultra zwart unstoppables".split()}
OMSCHRIJF_S = {woord(x) for x in "reep chocoladereep chocoladerepen chocolade melkchocolade tablet kruidenmix mix basis saus pastasaus roomkaas kaas ijs roomijs vegetarisch plantaardig vegan spray".split()}
TUSSEN = re.compile(r"(?:([bdfgklmnprst])?en|es|er|s|n|e)?")


def merkenlijst(namen):
    """Vindt de merken van één woord. namen = [(winkel, kale naam)]"""
    voor, winkels, elders = collections.Counter(), collections.defaultdict(set), collections.Counter()
    for w, n in namen:
        t = n.split()
        if t:
            voor[t[0]] += 1
            winkels[t[0]].add(w)
            elders.update(t[1:])
    uit = set()
    for x, w in winkels.items():
        deel = voor[x] / (voor[x] + elders[x])
        if len(x) > 1 and not x.isdigit() and x not in GEEN_MERK and ((len(w) >= 3 and deel >= .7) or (len(w) == 2 and voor[x] >= 3 and deel >= .85 and len(x) > 2)):
            uit.add(x)
    return uit


def _dubbel():
    d = collections.defaultdict(list)
    for m in MERKEN:
        d[m.split()[0]].append(m.split())
    for v in d.values():
        v.sort(key=len, reverse=True)
    return d


DUBBEL = _dubbel()
Soort = collections.namedtuple("Soort", "woorden verpakking aantal proc")   # één schrijfwijze van een product
ONBEKEND, EEN, MEER = 0, 1, -1   # aantal in de verpakking: de winkel zegt het niet, het is er één, of 'multipack' zonder getal. Anders het echte aantal.


def ontleed(winkel, naam, maat, merken):
    """-> (merk, Soort, (kind, totaal, eenheid, wasbeurten)) of None als er geen merk of inhoud is, of als het om meer soorten tegelijk gaat."""
    n = re.sub(r"^per \w+ [\d.]+\s+", "", _tel_op(kaal(naam)).strip()).replace("touch of lenor", "touch lenor")
    if MEER_SOORTEN.search(n):
        return None
    t = n.split()
    if not t:
        return None
    merk = next((" ".join(m) for m in DUBBEL.get(t[0], []) if t[:len(m)] == m), None) or (t[0] if t[0] in merken else None)
    if merk is None:
        return None
    rest = " ".join(t[len(merk.split()):])
    merk = ZELFDE_MERK.get(merk, merk)
    i = inhoud(naam, maat)
    if i is None:
        return None
    kind, totaal, aantal = i
    if aantal == 1:
        aantal = MEER if kind != "st" and VEEL.search(n) else EEN if kind == "l" and winkel in TELT else ONBEKEND
    was = 0
    if merk in BABY_MERK:
        rest = re.sub(r"(?<![a-z0-9.])(\d{1,2})\+(?! ?(?:m|mnd|mnden|maand|maanden|jaar|jr)\b)", r"\1mnd ", rest)
    if merk in WAS_MERK:
        m = WASBEURT.search(n) or WASBEURT.search(kaal(maat))
        was = int(m[1]) if m else 0
        rest = WASBEURT.sub(" ", rest) + (" plusje" if merk == "ariel" and re.search(r"(?<!\d)\+|\+(?!\d)", rest) else "")   # 'pods+' is een duurdere soort dan 'pods'
    rest = STUKS.sub(" ", PACK.sub(" ", MAAT.sub(" ", rest)))
    for r, door in ZINNEN:
        rest = r.sub(door, rest)
    ww, verp, proc = set(), "", set()
    for x in rest.split():
        if re.fullmatch(r"\d+(?:\.\d+)?(?:%v?|\+|mnd)", x):   # 48+, 40%, 100% of 6 maanden: staat er vaak niet bij, maar twee verschillende is een ander product
            proc.add(x)
            continue
        x = x.strip(".*+%")
        if not x or x in WEG:
            continue
        if x in VERPAKKING:
            verp = VERPAKKING[x]
        else:
            ww.add(woord(x))
    ww -= {woord(x) for x in merk.split()}   # 'Twix Twix mini'
    if merk in FRIS_MERK and "alcoholvrij" in ww:
        ww = ww - {"alcoholvrij"} | {"zero"}
    if merk == "robijn" and ww & GEUR_S:   # deze geuren zijn er alleen voor gekleurde was
        ww.discard(woord("kleur"))
    if merk == "ariel" and ww & PLUS_S:   # deze zijn er alleen als 'pods+', dat plusje vergeten winkels vaak
        ww.discard("plusje")
    if was and kind != "st":
        proc.add(f"{was}was")
    return merk, Soort(frozenset(ww), verp, aantal, frozenset(proc)), ("st" if kind == "st" else "w", totaal, kind, was)


# ---------------- vergelijken ----------------
def _delen(t, u):
    """Is t het begin of het eind van u? Dan komt terug wat er overblijft: ('soep', 'tomatensoep') -> 'tomat'"""
    if len(t) < 3 or len(u) <= len(t):
        return []
    uit = []
    if u.startswith(t):
        rest = u[len(t):]
        uit += [rest[len(m):] for m in {"", TUSSEN.match(rest)[0], "s" if rest[0] == "s" else "", "e" if rest[0] == "e" else "", "en" if rest[:2] == "en" else ""} if rest.startswith(m)]
    if u.endswith(t):
        uit.append(u[:-len(t)])
    return [woord(r) for r in uit if len(r) >= 2]


# Eén letter verschil, maar toch echt iets anders
NIET_BIJNA = [{woord(a), woord(b)} for a, b in (x.split("/") for x in "ongezoet/ongezout compleet/complex kruidig/kruimig balletjes/bolletjes macaron/macaroni spaghettini/spaghettoni zoethout/zouthout familiepak/familiezak fruitbag/fruitbal".split())]


def _bijna(t, u):
    """Eén letter verschil in een lang woord: 'mozarella' en 'mozzarella'."""
    if min(len(t), len(u)) < 7 or abs(len(t) - len(u)) > 1 or t[0] != u[0] or re.search(r"\d", t + u) or {t, u} in NIET_BIJNA:
        return False
    if len(t) > len(u):
        t, u = u, t
    k = next((i for i in range(len(t)) if t[i] != u[i]), len(t))
    return t[k:] == u[k + 1:] or t[k + 1:] == u[k + 1:] or (len(t) == len(u) and t[k:k + 2] == u[k:k + 2][::-1] and t[k + 2:] == u[k + 2:])


def _over(a, b, zwak):
    """De woorden van a die b niet kent en die we ook niet kunnen verklaren."""
    uit = set()
    for t in a - b:
        if t in zwak:
            continue
        for u in b:
            if any(r in b or r in zwak for r in _delen(u, t)):   # t = 'champignonsaus', b heeft 'champignon' en 'saus'
                break
            rest = _delen(t, u)                                  # t = 'saus', b heeft 'champignonsaus' en a ook 'champignon'
            if rest and (u in a or any(r in a or r in zwak for r in rest)):
                break
            if u not in a and _bijna(t, u):
                break
        else:
            uit.add(t)
    return uit


def zelfde_woorden(x, y, zwak):
    """Zeggen deze twee rijtjes woorden hetzelfde?"""
    if x == y:
        return True
    sx, sy = {SOORT_S[t] for t in x if t in SOORT_S}, {SOORT_S[t] for t in y if t in SOORT_S}
    if sx and sy and not sx & sy:   # hondenvoer en kattenvoer
        return False
    if any(g & x and g & y and not g & x & y for g in TEGEN_S):
        return False
    return not _over(x, y, zwak) and not _over(y, x, zwak)


def _wasjes(proc):
    return next((int(t[:-3]) for t in proc if t.endswith("was")), 0)


def _proc_anders(a, b):
    """30+ en 48+ is iets anders. 22 en 24 wasbeurten uit een even grote fles niet, 19 en 24 wel."""
    x, y, wa, wb = {t for t in a if not t.endswith("was")}, {t for t in b if not t.endswith("was")}, _wasjes(a), _wasjes(b)
    return bool(x and y and x != y) or bool(wa and wb and min(wa, wb) < .88 * max(wa, wb))


def past(a, b, zwak, pa=0, pb=0):
    """Kunnen deze twee hetzelfde product zijn?"""
    if a.verpakking and b.verpakking and a.verpakking != b.verpakking and "blik" in (a.verpakking, b.verpakking):   # een krat zit vol flessen
        return False
    if a.proc != b.proc and _proc_anders(a.proc, b.proc):
        return False
    x, y = sorted((a.aantal, b.aantal))
    if x != y and x != ONBEKEND and y != ONBEKEND and not (x == MEER and y > 1):   # één fles of vier kleintjes
        return False
    if not zelfde_woorden(a.woorden, b.woorden, zwak):
        return False
    grens = 2.5 if a.woorden == b.woorden else 1.5 if any(t in SOORT_S for t in a.woorden ^ b.woorden) else 1.8   # precies gelijke woorden: dan mag Lidl best half zo duur zijn
    if x != y and ONBEKEND in (x, y):
        grens = min(grens, 1.4)
    if any("%" in t for t in a.proc ^ b.proc):   # "yoghurt 2%" en "yoghurt": alleen als ook de prijs bijna gelijk is
        grens = min(grens, 1.2)
    if bool(_wasjes(a.proc)) != bool(_wasjes(b.proc)):   # 665 ml is 19 wasbeurten (oud) of 22 (nieuw, veel duurder)
        grens = min(grens, 1.4)
    return not pa or not pb or max(pa, pb) / min(pa, pb) <= grens


def _midden(p):
    p = sorted(p)
    return p[len(p) // 2] if len(p) % 2 else (p[len(p) // 2 - 1] + p[len(p) // 2]) / 2


def _aantal_raden(leden, zwak):
    """Plus schrijft '1980 ml' en Spar '1 liter'. Is dat één fles of zijn het er vier? Dat zien we aan de prijs bij de winkels die het wel zeggen:
    vier kleintjes zijn altijd veel duurder dan één grote."""
    bekend = collections.defaultdict(list)
    for x in leden:
        if x[0].aantal > 0:
            bekend[(x[0].woorden, x[0].aantal)].append(x[2])
    if not bekend:
        return leden
    uit = []
    for x in leden:
        s, prijs = x[0], x[2]
        if s.aantal <= 0:
            mogelijk = collections.defaultdict(list)
            for (ww, n), p in bekend.items():
                if not (s.aantal == MEER and n == EEN) and zelfde_woorden(ww, s.woorden, zwak):
                    mogelijk[n] += p
            beste = None
            for n, p in mogelijk.items():
                v = prijs / _midden(p)
                if (1 / 2.5 <= v <= (1.35 if len(mogelijk) > 1 else 1.8)) if n == EEN else (1 / 1.35 <= v <= 1.8):
                    v = max(v, 1 / v)
                    if beste is None or v < beste[0]:
                        beste = (v, n)
            if beste:
                x = (s._replace(aantal=beste[1]),) + x[1:]
        uit.append(x)
    return uit


def _net_zo_goed(x, z, ander):
    """Lijkt z minstens net zo veel op x als ander? 'Calvé regular' hoort bij gewone Calvé, ook al past '100%' er ook nog bij."""
    w, p = z.woorden != x.woorden, z.proc != x.proc
    return (w or p) and not (w and ander.woorden == x.woorden) and not (p and ander.proc == x.proc)


DRANK = tuple(woord(x) for x in "sap siroop wijn bier limonade drank drink thee".split())


def _drank(woorden):
    return any(t.endswith(DRANK) for t in woorden)


def _groepeer(leden, zwak):
    """leden: [(Soort, winkel, prijs, i, ean, eenheid)] van één merk en één inhoud -> lijsten met leden die hetzelfde zijn."""
    soort = collections.defaultdict(list)
    for x in _aantal_raden(leden, zwak):
        soort[x[0]].append(x)
    winkels = {k: {x[1] for x in v} for k, v in soort.items()}
    sleutels = sorted(soort, key=lambda k: (-len(winkels[k]), len(k.woorden), sorted(k.woorden), k.verpakking, k.aantal, sorted(k.proc)))
    if len(sleutels) == 1:
        return [soort[sleutels[0]]]
    prijs = {k: _midden([x[2] for x in v]) for k, v in soort.items()}
    codes = {k: {x[4] for x in v if x[4]} for k, v in soort.items()}
    eenheid = {k: {x[5] for x in v} for k, v in soort.items()}
    lijkt = {k: set() for k in sleutels}   # de namen passen bij elkaar
    for n, k in enumerate(sleutels):
        for m in sleutels[n + 1:]:   # 1 kilo 'appel' en 1 liter 'appelsap' is niet hetzelfde
            if codes[k] & codes[m] or past(k, m, zwak, prijs[k], prijs[m]) and (eenheid[k] & eenheid[m] or _drank(k.woorden) == _drank(m.woorden)):
                lijkt[k].add(m)
                lijkt[m].add(k)
    ja = {k: {m for m in v if not (codes[k] and codes[m]) or codes[k] & codes[m]} for k, v in lijkt.items()}   # twee barcodes: die weten het beter dan wij

    def dubbel(k, m):   # staat hetzelfde product twee keer bij één winkel?
        return codes[k] & codes[m] or (k.woorden == m.woorden and k.verpakking == m.verpakking and k.proc == m.proc and max(prijs[k], prijs[m]) / min(prijs[k], prijs[m]) < 1.1)

    def klopt(x, y, g, h):   # past het product met dezelfde barcode erbij, dan is het ook goed
        return y in ja[x] or any(y in ja[z] and codes[z] & codes[x] for z in g) or any(x in ja[z] and codes[z] & codes[y] for z in h)

    # Verkoopt één winkel twee varianten die bijna gelijk heten, dan maakt dat ene verschil hier dus wél uit: het percentage, het vulwoord of de verpakking.
    # Gaat het om een gewoon omschrijvend woord ('reep', 'bier'), dan geldt dat alleen bij dat ene product; bij andere woorden ('original', 'premium') bij alles van dit merk.
    telt, telt_hier, telt_ook = set(), set(), set()
    for k in sleutels:
        for m in lijkt[k]:
            if winkels[k] & winkels[m] and not dubbel(k, m):
                if k.proc != m.proc:
                    telt_ook |= {(k.woorden, "proc"), (m.woorden, "proc")}
                elif k.woorden != m.woorden:
                    for t in k.woorden ^ m.woorden:
                        if t in SOORT_S or t in OMSCHRIJF_S:
                            telt_hier.add((t, k.woorden & m.woorden - OMSCHRIJF_S - set(SOORT_S)))
                        else:
                            telt.add(t)
                else:
                    telt_ook.add((k.woorden, "verpakking"))
    groep = {k: [k] for k in sleutels}
    plek = {k: n for n, k in enumerate(sleutels)}
    # Eerst de paren die het meest op elkaar lijken: weinig andere woorden en bijna dezelfde prijs
    paren = sorted((len(k.woorden ^ m.woorden) + 8 * abs(math.log(prijs[k] / prijs[m])), plek[k], plek[m]) for k in sleutels for m in ja[k] if plek[k] < plek[m])
    for _, a, b in paren:
        k, m = sleutels[a], sleutels[b]
        g, h = groep[k], groep[m]
        if g is h or (k.woorden ^ m.woorden) & telt or any((t, k.woorden & m.woorden - OMSCHRIJF_S - set(SOORT_S)) in telt_hier for t in k.woorden ^ m.woorden):
            continue
        if any((x.woorden, wat) in telt_ook and getattr(k, wat) != getattr(m, wat) for wat in ("verpakking", "proc") for x in (k, m)):
            continue
        if any(not klopt(x, y, g, h) or winkels[x] & winkels[y] and not dubbel(x, y) for x in g for y in h):   # past niet bij iedereen in de groep: dan weten we het niet zeker
            continue
        # Past k net zo goed bij iets dat niet bij m past ("Milner belegen" bij 30+ én bij 15+)? Dan is het gokken.
        samen = set(g) | set(h)
        if any(z not in lijkt[ander] and not codes[x] & codes[z] and _net_zo_goed(x, z, ander) for x, ander in ((k, m), (m, k)) for z in lijkt[x] - samen):
            continue
        g.extend(h)
        for x in h:
            groep[x] = g
    klaar, uit = set(), []
    for k in sleutels:
        g = groep[k]
        if id(g) not in klaar:
            klaar.add(id(g))
            uit.append([x for y in g for x in soort[y]])
    return uit


def _altijd(ontleed_lijst):
    """Woorden die bij een merk niets zeggen, omdat minstens één winkel ze bij (bijna) alles van dat merk zet: BioToday 'bio', Ben & Jerry's 'ijs'."""
    aantal, met, tot = collections.Counter(), collections.Counter(), collections.Counter()
    totaal = collections.Counter()
    for w, merk, ww in ontleed_lijst:
        aantal[(w, merk)] += 1
        totaal[merk] += 1
        for t in ww:
            met[(w, merk, t)] += 1
            tot[(merk, t)] += 1
    uit = collections.defaultdict(set)
    for (w, merk, t), n in met.items():
        if n >= 4 and n >= .8 * aantal[(w, merk)] and tot[(merk, t)] >= .4 * totaal[merk] and t not in MAAKT_UIT_S:
            uit[merk].add(t)
    return uit


def _vulwoorden(merk):
    return set().union(*(w for w, m in PER_MERK_S if merk in m))


def _wasbeurten_naar_liters(emmers, wasjes):
    """Albert Heijn schrijft 'Robijn color, 22 wasbeurten' en DekaMarkt '665 ml, 22 wasbeurten'. Weten we van een andere winkel hoeveel liter
    die fles is, dan leggen we hem bij de literflessen. Kan het er meer dan één zijn, dan niet."""
    for merk, nrs in wasjes.items():
        zwak = _vulwoorden(merk) | NEUTRAAL_S | {woord(x) for x in merk.split()}
        flessen = [(totaal, x) for totaal, x in emmers.get((merk, "w"), []) if _wasjes(x[0].proc)]
        blijft = []
        for totaal, x in emmers[(merk, "st")]:
            s = x[0]._replace(proc=x[0].proc | {f"{int(totaal)}was"})
            kan = {} if x[3] not in nrs or woord("capsules") in s.woorden else \
                {t: y[5] for t, y in flessen if _wasjes(y[0].proc) == totaal and max(x[2], y[2]) <= 1.6 * min(x[2], y[2]) and zelfde_woorden(s.woorden, y[0].woorden, zwak)}
            if len(kan) == 1:
                (t, eenheid), = kan.items()
                emmers[(merk, "w")].append((t, (s,) + x[1:5] + (eenheid,)))
            else:
                blijft.append((totaal, x))
        emmers[(merk, "st")] = blijft


def zelfde(producten, merken=None):
    """producten: [(winkel, naam, maat, gewone prijs, barcode)] -> {volgnummer: groep}. Alleen groepen met minstens twee winkels."""
    if merken is None:
        merken = merkenlijst([(p[0], kaal(p[1])) for p in producten])
    emmers, alles, wasjes = collections.defaultdict(list), [], collections.defaultdict(set)
    for i, (w, naam, maat, prijs, ean) in enumerate(producten):
        o = ontleed(w, naam, maat, merken) if prijs else None
        if o:
            merk, s, (kind, totaal, eenheid, was) = o
            alles.append((w, merk, s.woorden))
            emmers[(merk, kind)].append((totaal, (s, w, prijs, i, ean, eenheid)))
            if was and kind == "st":
                wasjes[merk].add(i)
    _wasbeurten_naar_liters(emmers, wasjes)
    altijd, uit, bezet = _altijd(alles), {}, set()
    for (merk, kind), lijst in sorted(emmers.items()):
        lijst.sort(key=lambda x: (x[0], x[1][1], x[1][3]))
        zwak = {woord(x) for x in merk.split()} | NEUTRAAL_S | altijd.get(merk, set())
        if kind != "st" or merk in WAS_MERK:   # '6 stuks' zegt weinig over de inhoud, dan moeten de woorden echt kloppen
            zwak |= _vulwoorden(merk) | (set() if kind == "st" else set(SOORT_S))
        if merk in BABY_MERK:   # hier is 'biscuit' een smaak
            zwak = zwak - {woord("biscuit")}
        deel, begin = [], 0
        for totaal, x in lijst + [(float("inf"), None)]:   # 710 en 715 gram is dezelfde pot; 1980 ml (6 blikjes) en 2 liter niet
            if deel and (x is None or totaal > begin * 1.008 or kind == "st" and totaal != begin):
                for g in _groepeer(deel, zwak):
                    _bewaar(g, merk, begin, kind, uit, bezet)
                deel = []
            if x is not None:
                if not deel:
                    begin = totaal
                deel.append(x)
    _barcodes(producten, uit, bezet)
    return uit


def _barcodes(producten, uit, bezet):
    """Zelfde barcode is altijd hetzelfde product, ook als we het merk niet kennen of de naam heel anders is."""
    per, groep = collections.defaultdict(list), collections.defaultdict(list)
    for i, p in enumerate(producten):
        if p[4] and p[3]:
            per[str(p[4]).lstrip("0")].append(i)
    for i, nr in uit.items():
        groep[nr].append(i)
    for code, rijen in per.items():
        if len({producten[i][0] for i in rijen}) < 2:
            continue
        nrs = sorted({uit[i] for i in rijen if i in uit}, key=lambda nr: (-len(groep[nr]), nr))
        nr = nrs[0] if nrs else _nummer(f"barcode {code}", bezet)
        for ander in nrs[1:]:   # twee groepen die hetzelfde blijken: samen, zolang geen winkel er dan twee verschillende producten in heeft
            if not {producten[i][0] for i in groep[nr]} & {producten[i][0] for i in groep[ander]}:
                groep[nr] += groep.pop(ander)
        if len(nrs) < 2:
            groep[nr] += [i for i in rijen if i not in uit]
        for i in groep[nr]:
            uit[i] = nr


def _nummer(sleutel, bezet):
    """Een kort nummer dat elke dag gelijk blijft, zodat telefoons niets opnieuw hoeven te downloaden."""
    for zout in range(99):
        x = int(hashlib.sha1(f"{sleutel}|{zout or ''}".encode()).hexdigest()[:12], 16)
        nr = "".join("0123456789abcdefghijklmnopqrstuvwxyz"[x // 36 ** k % 36] for k in range(6))
        if nr not in bezet:
            break
    bezet.add(nr)
    return nr


def _bewaar(g, merk, totaal, kind, uit, bezet):
    if len({x[1] for x in g}) < 2:
        return
    telling = collections.Counter(x[0].woorden for x in g)
    gewoon = max(telling, key=lambda n: (telling[n], -len(n), sorted(n)))
    midden = _midden([x[2] for x in g])
    g = [x for x in g if (.4 if x[0].woorden == gewoon else .55) <= x[2] / midden <= (2.5 if x[0].woorden == gewoon else 1.8)]
    # Lidl schrijft '330 ml' bij een pak van zes. Is een winkel die het aantal niet noemt bijna twee keer zo duur als de rest, dan is het een groter pak.
    g = [x for x in g if x[1] in TELT or not (ander := [y[2] for y in g if y[1] != x[1]]) or x[2] <= 1.9 * _midden(ander)]
    if len({x[1] for x in g}) < 2:
        return
    telling = collections.Counter(" ".join(sorted(x[0].woorden)) for x in g)   # de schrijfwijze die het vaakst voorkomt
    naam = min(telling, key=lambda n: (-telling[n], len(n), n))
    aantal = max(x[0].aantal for x in g)
    nr = _nummer(f"{merk}|{naam}|{kind}{totaal}|{aantal}", bezet)
    for x in g:
        uit[x[3]] = nr


def zet(stores, rows):
    """Zet het groepsnummer achteraan in elke rij (kolom 15): rijen met hetzelfde nummer zijn precies hetzelfde product. Geeft de regel voor status.json."""
    for r in rows:
        r.extend([""] * (16 - len(r)))
    # De gewone prijs telt, niet de actieprijs: anders lijkt een halve prijs op een andere verpakking
    # Korte codes die met een 2 beginnen maakt een winkel zelf (vooral Lidl): die zeggen niets over een andere winkel
    p = [(stores[r[0]]["id"], r[1], r[3], max(r[2] or 0, r[5] or 0), "" if len(str(r[12])) == 8 and str(r[12])[0] == "2" else r[12]) for r in rows]
    uit = zelfde(p)
    winkels, codes = collections.defaultdict(set), collections.defaultdict(set)
    for i, r in enumerate(rows):
        r[15] = uit.get(i, "")
        if r[15]:
            winkels[r[15]].add(r[0])
            if r[12]:
                codes[r[15]].add(str(r[12]).lstrip("0"))
    n = collections.Counter(min(len(w), 6) for w in winkels.values())
    regel = f"{len(winkels)} producten herkend bij meer winkels ({sum(v for k, v in n.items() if k >= 4)} bij vier of meer), samen {len(uit)} van de {len(rows)} regels"
    beide = sum(1 for g, c in codes.items() if len(c) > 1)   # twee barcodes in één groep: kan (een nieuwe verpakking), maar veel is een waarschuwing
    return regel + (f"; {beide} met verschillende barcodes" if beide else "")


def oude_acties(rows):
    """Prijzen die mogelijk oud zijn (merkje in kolom 13) en die veel lager zijn dan precies hetzelfde product nu bij minstens twee andere winkels:
    dat is bijna altijd een aanbieding van weken geleden ("Calve pindakaas 1,99" bij Lidl). Geeft die rijen; die laten we niet meer zien."""
    groepen, weg = collections.defaultdict(list), []
    for r in rows:
        if r[15]:
            groepen[r[15]].append(r)
    for g in groepen.values():
        for r in g:
            if r[13]:
                nu = {}
                for x in g:
                    if x[0] != r[0] and not x[13]:
                        nu[x[0]] = min(x[2], nu.get(x[0], x[2]))
                if len(nu) >= 2 and r[2] < min(.7 * _midden(nu.values()), .85 * min(nu.values())):
                    weg.append(r)
    return weg
