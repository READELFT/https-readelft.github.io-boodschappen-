"""Van de afdeling van de winkel naar de soorten in de app.

Elke winkel zet zijn producten in afdelingen ("Koffie en thee", "Huishouden"). Dat is betrouwbaarder dan raden op naam:
een koffiezetapparaat staat niet bij de koffie. Een code bestaat uit één of meer letters; "vz" betekent: vlees of zuivel.

  g groente en fruit   v vlees, vis, vega   z zuivel, kaas, eieren   b brood en ontbijt   k pasta, saus, blik, kruiden
  i diepvries          d drinken            s koek, snoep, chips     a bier, wijn, sterk
  h huishouden         p verzorging         y baby en kind           r dieren             n geen boodschappen (non-food)

Winkels die hun afdeling niet meegeven (AH en Lidl) krijgen een afdeling op basis van de producten waar we hem wel van weten.
"""
import math
import re
import unicodedata
from collections import Counter, defaultdict
from urllib.parse import unquote, urlparse

# Tijdelijke of gemengde afdelingen zeggen niets over het product zelf
THEMA = re.compile(r"^(kerst|pasen|sint|sint-maarten|halloween|feestdagen|feestweken|themashops|aanbiedingen|gratis-bezorging|"
                   r"zakelijk-assortiment|bbq|alles-voor-de-barbecue|bewuste-voeding|oud-en-nieuw|populaire.*|nieuw.*)$")

# De eerste regel die past, wint
REGELS = [(re.compile(r), c) for r, c in [
    (r"diepvriesdier|dierenvoeding|diervoeding|^huisdier|^hond|^kat(ten)?(-|$)|knaagdier|^vogels?(-|$)|dierbenodigd|^vissen$|kattenbak|^dieren", "r"),
    (r"diepvries(?!-?zak)|^ijs$|^ijsblokjes$|^ijsjes", "i"),
    (r"chocolademelk", "z"),
    (r"biologisch-kind-drogist", "py"),
    (r"toilet(?!artikel)|keukenpapier", "h"),
    (r"luier|^baby|babyvoeding|babyverzorging|peutervoeding", "y"),
    (r"haar(verz|styl)|huid|deodorant|mondverz|scheer|scheren|bad-douche|dameshyg|hygiene|geneesmiddel|vitamine|ehbo|pleister|zonnebrand|"
     r"zonbescherm|zakdoekjes|tissues$|^geuren$|anticonceptie|voorbehoed|gehoorb|handverzorging|zwangerschap|^gezondheid$|^drogisterij|"
     r"kind-drogist", "p"),
    (r"tabak|kantoor|speelgoed|kleding|textiel|beenmode|elektronica|postzegels|(^|-)tuin$|^bloemen|haardhout|barbecue-benodigd|feestartikel|"
     r"versiering|disposables|plantverzorg|keukenhulp|koken-(wonen|tafelen|non)|in-en-om-het-huis|^non-food|overige?-non-food|"
     r"kledingonderhoud|cadeau|tijdschrift", "n"),
    (r"toiletpapier|kaarsen|lampen|batterij|lucifers|ongedierte|vuilnis|afvalzak|folie|afwas|vaatwas|schoonma|wasmiddel|^wassen$|toilet|"
     r"luchtverf|keukenpapier|^papier$|^hg$|^huishoud|wasverz", "h"),
    (r"mondverfris|keelpastil|kauwg|keelsnoep|pepermunt", "s"),
    (r"alcohol-?vrij|(^|-)bier(en)?($|-)|^pils|radler|(^|-)wijn(en)?($|-)|sterke-dr|aperitie|mixdrank|premix|seltzer|slijterij|mousserend|"
     r"^rose$|likor", "a"),
    (r"koffiemelk", "dz"),
    (r"smoothie|(^|-)sap(pen)?($|-)|puursap|vruchtensap|fruitsap|frisdrank|siro(op|pen)|^water($|-)|mineraal|limonade|energ|sportdrank|"
     r"(^|-)thee($|-)|(^|-)koffie($|-)|cacao|drinkpakjes|^filters$", "d"),
    (r"viscons|vleescons|groentecons|fruitcons|vruchtencons|conserven|soep(en)?$|^soep|saus|sauz|(^|-)oli(e|en)($|-)|azijn|frituur|"
     r"kruiden-(-)?spec|^kruiden$|kruiden-toeb|smaakmaker|(?<!verse-)pasta($|-)|rijst($|-)|couscous|noedel|keuken($|s)|wereld|bakproduct|^bakken$|"
     r"zoetstof|suiker(-zoet|$)|augurk|tomatenpuree|maaltijdmix|maaltijdpakket|houdbare-maalt|zuren", "k"),
    (r"^(verse-)?kruiden|groente|^(gesneden-)?fruit|aardappel|^sla-|champignon|gedroogd-fruit|verspakket|soeppakket|biologisch-agf|"
     r"rauwkost|uien", "g"),
    (r"chips|zoutje|noten|nootjes|popcorn|toast|snoep|(^|-)drop$|chocola|(?<!ontbijt)koek|cake|tussendoor|zoetwaren|uitdeel|borrelhap", "s"),
    (r"kaas(?!.*(vlees|tapas))|kazen", "z"),
    (r"melk|yoghurt|kwark|(^|-)vla($|-)|toetje|zuivel|boter-|^boter|eieren|slagroom|room$|creme|kefir|high-protein|^pappen|lactose|desserts?$", "z"),
    (r"brood(?!salade)|bakkerij|beschuit|cracker|ontbijt|beleg|muesli|cereals|bolletjes|croissant|gebak|taart|banket|bagel|^broden", "b"),
    (r"vleeswaren.*kaas|kaas.*(vlees|tapas)", "vz"),
    (r"vlees|kip|rund|varken|gehakt|worst|(^|-)vis($|-)|schelp|zeewier|sushi|vegetar|falafel|tofu|gourmet|fondue|burgers|rollade|"
     r"(^|-)wild|(^|-)pate|barbecue|vlugklaar|reepjes|^bbq", "v"),
]]
# Afdelingen waarin van alles door elkaar staat: wel eten, maar geen zekere soort
GEMENGD = re.compile(r"verse-maaltijden|maaltijden-salades|verse-kant-en-klaar|gemak|tapas|broodsalade|salades|spreads|pizza|pannenkoek|"
                     r"snacks(?!aus)|delicatess|^pudding$")

JUMBO = [("groente", "g"), ("verse maaltijden", "E"), ("vleeswaren", "vz"), ("vlees", "v"), ("brood en gebak", "b"), ("zuivel", "z"),
         ("conserven", "k"), ("wereldkeuken", "k"), ("ontbijt", "bk"), ("koek", "s"), ("koffie", "d"), ("frisdrank", "d"),
         ("bier", "a"), ("diepvries", "i"), ("drogisterij", "p"), ("baby", "y"), ("huishouden en dieren", "hr"),
         ("huisdier", "r"), ("huishoud", "h"), ("non-food", "n")]
ETEN = "gvzbkids"      # "E" = eten, soort onbekend


def van_stuk(s):
    if THEMA.match(s):
        return ""
    if GEMENGD.search(s) and "diepvries" not in s:
        return "E"
    for r, c in REGELS:
        if r.search(s):
            return c
    return ""


def van_naam(naam):
    """Afdeling zoals Jumbo die noemt."""
    n = (naam or "").lower()
    for w, c in JUMBO:
        if n.startswith(w) or w in n:
            return c
    return ""


def van_pad(url):
    """Afdeling uit het adres van de categoriepagina. """
    p = [unquote(x).lower().removesuffix(".html").replace("'", "") for x in urlparse(url).path.split("/") if x]
    p = [x for x in p if x not in ("boodschappen", "producten", "nl", "categorieen", "h", "product") and not re.fullmatch(r"h?\d+", x)]
    if not p or THEMA.match(p[0]):
        return ""
    if re.match(r"(huisdier|dieren)", p[0]):
        return "r"
    # "folie, boterham- en diepvrieszakken" ligt bij het huishouden, niet in de vriezer
    if not p[0].startswith("diepvries") and any(re.search(r"diepvries", x) and re.search(r"folie|zak|papier|bewaren", x) for x in p):
        return "h"
    if p[0].startswith("diepvries") or any("diepvries" in x for x in p):
        return "r" if any(re.search(r"dierenvoeding|dieren$(?<!schaaldieren)|hond|kat($|-)", x) for x in p[1:]) else "i"
    if p[0].startswith("baby"):   # Aldi zet baby en verzorging bij elkaar: dan zegt de laag eronder welke van de twee
        if not re.search(r"verzorg|drogist|persoonlijk|hygi", p[0]) or any(re.search(r"baby|luier|kind", x) for x in p[1:]):
            return "y"
        return "p" if p[1:] else "py"
    if any(re.search(r"sappen|smoothie", x) for x in p[1:]):
        return "d"
    # de tweede laag zegt het meest ("thee" boven "kruidenthee"), daarna de diepere lagen en als laatste de hoofdafdeling
    for x in p[1:] + p[:1]:
        c = van_stuk(x)
        if c:
            return c
    return ""


# Albert Heijn: de afdeling uit de Bonuslijst
AH = [(r"diepvries", "i"), (r"huisdier", "r"), (r"baby", "y"), (r"koffie|frisdrank|sappen, water", "d"), (r"fruit|groente", "g"), (r"bier|wijn", "a"),
      (r"ontbijt|beleg", "b"), (r"koek|tussendoor", "s"), (r"soepen|pasta|wereldkeuken", "k"), (r"vlees|vis|vegetarisch", "v"), (r"kaas|zuivel|eieren", "z"),
      (r"bakkerij", "b"), (r"huishoud", "h"), (r"drogist|gezondheid|verzorging", "p"), (r"koken|tafelen|vrije tijd", "n")]


def van_ah(afdeling, soort=""):
    a, b = (afdeling or "").lower(), (soort or "").lower()
    if re.search(r"smoothie|shots?$|groenteshots|sap\b|jus d'orange|\bfris$", b):
        return "d"
    if "maaltijden" in a or "borrel" in a:
        return "s" if re.search(r"chips|noten|pinda|amandel|zoutjes|crackers|toast|popcorn", b) else "k" if re.search(r"saus|aioli|olijven", b) else "E"
    if a.startswith("kerst") or a.startswith("pasen"):
        return ""
    return next((c for r, c in AH if re.search(r, a)), "")


LIDL = [(r"dier", "r"), (r"diepvries", "i"), (r"baby|luier", "y"), (r"toiletpapier|huishoud|schoonmaak|was", "h"), (r"verzorging|drogist|hygi", "p"),
        (r"bier|wijn|sterke|geesten", "a"), (r"groente|fruit|kruiden$", "g"), (r"vlees|vis|gevogelte|worst|varken|rund", "v"),
        (r"kaas|zuivel|eieren|melk|yoghurt", "z"), (r"ontbijt|broodbeleg|brood|gebak|bakkerij|toast", "b"), (r"koekjes|snoep|snacks|hartige hapjes|chocola", "s"),
        (r"kant-en-klaar", "E"), (r"voedselvoorraad|saus|olie|kruiden|soep|conserven|bakbenod", "k"), (r"drank|sap|koffie|thee|water", "d")]


def van_lidl(p, url=""):
    """Lidl zet de afdeling als pad bij elk product: 'Werelden van nood/Eten en dichtbij voedsel/Snoep & snacks/Koekjes & gebak'."""
    pad = str((p.get("keyfacts") or {}).get("wonCategoryPrimary") or "").lower().split("/")[2:] or \
        [x for x in str(p.get("category") or "").lower().split("/")[1:]]
    tekst = " / ".join(pad)
    if p.get("category") == "F+V" and "diepvries" not in url:
        return "g"
    if "koekjes & gebak" in tekst:
        return "s"
    if "vleesvervangers" in tekst:
        return "v"
    for laag in ([" / ".join(pad)] if re.search("dier|diepvries|baby", tekst) else pad):
        for r, c in LIDL:
            if re.search(r, laag):
                return c
    return van_pad(url.replace("/assortiment-", "/").replace("/c/", "/"))


# ---------------- leren van de winkels die hun afdeling wel meegeven ----------------
def woorden(naam):
    t = unicodedata.normalize("NFKD", naam or "").encode("ascii", "ignore").decode().lower()
    t = re.sub(r"\b\d+([.,]\d+)?\s*(x|g|gr|gram|kg|kilo|ml|cl|l|liter|st|stuks?|stk|pack)?\b", " ", t)
    w = [x for x in re.findall(r"[a-z]{2,}", t) if x not in ("de", "het", "van", "met", "en", "in", "voor", "op", "bio", "stuks")]
    return w + [a + "_" + b for a, b in zip(w, w[1:])] + (["$" + w[-1]] if w else [])


class Rader:
    """Telt welke woorden bij welke afdeling horen en raadt daarmee de afdeling van andere producten.
    Is hij niet zeker genoeg, dan geeft hij niets terug."""

    def __init__(self, voorbeelden):
        self.n = Counter()
        self.w = defaultdict(Counter)
        for naam, code in voorbeelden:
            if len(code) != 1 or code == "E":
                continue
            self.n[code] += 1
            for x in set(woorden(naam)):
                self.w[x][code] += 1
        self.tot = sum(self.n.values())
        self.codes = sorted(self.n)

    def raad(self, naam, zeker=2.5):
        if self.tot < 500:
            return ""
        ws = [x for x in set(woorden(naam)) if x in self.w]
        if not ws:
            return ""
        s = {c: math.log(self.n[c] / self.tot) for c in self.codes}
        for x in ws:
            k = self.w[x]
            som = sum(k.values())
            for c in self.codes:   # kans op deze afdeling als dit woord erin staat, vergeleken met gewoon
                s[c] += math.log((k[c] + 3 * self.n[c] / self.tot) / (som + 3) / (self.n[c] / self.tot))
        r = sorted(s, key=s.get, reverse=True)
        return r[0] if s[r[0]] - s[r[1]] >= zeker else ""
