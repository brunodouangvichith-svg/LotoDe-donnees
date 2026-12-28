"""Extraits économiques et stratégiques lus sur le site de chaque société (georges/sites.json). Sans IA : des phrases recopiées, choisies par mots-clés,
avec leur adresse. Courtes citations seulement, jamais les pages entières. Écrit georges/extraits_sites.json.
Usage : python extraits_ci.py [TICKER ...]   |   python extraits_ci.py --test"""
import hashlib, io, ipaddress, json, logging, os, re, socket, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor, TimeoutError as Depasse, as_completed
from html import unescape
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

logging.getLogger("pypdf").setLevel(logging.CRITICAL)
ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(ICI, "extraits_sites.json")
BUDGET = float(os.environ.get("BUDGET_MIN", 150)) * 60  # au-delà, les valeurs restantes gardent leurs extraits précédents
AGENT = "Mozilla/5.0 (compatible; Georges/1.0; lecture personnelle)"
PAGES, PAR_PAGE = 6, 20000
MOTS = [(r"strateg|strategy|strategie|ambition|plan-20", 5), (r"investor|investisseur|investitor|relazioni|relations", 4),
        (r"results|resultat|annual|report|rapport|financial|financi", 3), (r"press|news|actualit|communique|comunicati|nyhet|media", 5),
        (r"about|a-propos|group|groupe|company|societe|who-we-are|chi-siamo", 1)]


def public(url):
    """Seules les adresses web publiques : ni ce Mac (Georges écoute sur 127.0.0.1), ni le réseau local, même par redirection."""
    # shortcut: l'adresse est résolue une seconde fois à la connexion (rebinding DNS possible) ; figer l'IP si l'essaim lit des sites choisis par un tiers
    p = urlsplit(url)
    if p.scheme not in ("http", "https") or not p.hostname or p.port not in (None, 80, 443):
        return False
    try:
        ips = [a[4][0] for a in socket.getaddrinfo(p.hostname, None)]
    except OSError:
        return False
    return all(ipaddress.ip_address(ip.split("%")[0]).is_global for ip in ips)


class _Redirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not public(newurl):
            raise ValueError(f"redirection refusée : {newurl[:100]}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OUVRIR = urllib.request.build_opener(_Redirection).open


def telecharger(url):
    """(adresse finale, type, octets), 5 Mo au plus."""
    if not public(url):
        raise ValueError("adresse refusée")
    with OUVRIR(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=20) as r:
        return r.geturl(), r.headers.get_content_type(), r.read(5_000_000)


def texte_et_liens(url, type_, corps):
    if type_ == "application/pdf":
        from pypdf import PdfReader
        t = " ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(corps)).pages[:15])
        return " ".join(t.split()), []
    if "html" not in type_:
        return "", []
    h = corps.decode("utf-8", "replace")
    liens = [(urljoin(url, unescape(a)), re.sub(r"<[^>]+>", " ", b))
             for a, b in re.findall(r'(?is)<a\s[^>]*?href="([^"]+)"[^>]*>(.*?)</a>', h)]
    h = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer)\b.*?</\1>|<!--.*?-->", " ", h)
    t = unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?i)</(p|li|h[1-6]|div|td)>|<br\s*/?>", "\n", h)))
    return "\n".join(x for x in (" ".join(l.split()) for l in t.split("\n")) if x), liens  # un bloc HTML par ligne


def domaine(url):
    return ".".join((urlsplit(url).hostname or "").split(".")[-2:])  # shortcut: « co.uk » compterait pour un domaine ; aucune place Euronext concernée


def note(url, libelle):
    cible = f"{urlsplit(url).path} {libelle}".lower()
    return max((n for motif, n in MOTS if re.search(motif, cible)), default=0)


def explorer(site, lire=telecharger):
    """Explorateur et lecteur : [(adresse, texte)] de l'accueil puis des pages les plus prometteuses du même domaine."""
    robots = {}

    def permis(u):
        p = urlsplit(u)
        base = f"{p.scheme}://{p.netloc}"
        if base not in robots:
            r = RobotFileParser()
            try:
                r.parse(lire(base + "/robots.txt")[2].decode("utf-8", "replace").splitlines())
            except Exception:
                r.parse([])  # pas de robots.txt lisible : rien n'est interdit
            robots[base] = r
        return robots[base].can_fetch(AGENT, u)

    pages, vus, file = [], set(), [(9, site)]
    chez_eux = domaine(site)
    while file and len(pages) < PAGES and len(vus) < 3 * PAGES:
        file.sort(key=lambda x: -x[0])
        _, u = file.pop(0)
        u = urldefrag(u)[0]
        if u in vus or not permis(u):
            continue
        vus.add(u)
        try:
            fin, type_, corps = lire(u)
            texte, liens = texte_et_liens(fin, type_, corps)
        except Exception:
            if not pages:
                raise
            continue
        if not pages:
            chez_eux = domaine(fin)  # l'accueil redirige parfois vers le domaine du groupe
        if len(texte) > 200:
            pages.append((fin, texte[:PAR_PAGE]))
        file += [(note(l, lib), l) for l, lib in liens if domaine(l) == chez_eux and note(l, lib)]
    return pages


# mots-clés en anglais, français, italien, néerlandais, norvégien et portugais
CATEGORIES = {
    "objectifs": r"guidance|outlook|we (aim|target|expect)|targets?\b|ambition|objectifs?\b|perspectives|vise |obiettiv|doelstelling|ambisjon|by 20[2-3]\d|d.ici 20[2-3]\d|entro il 20",
    "resultats": r"(revenue|sales|turnover|ebitda|ebit\b|net (profit|income)|chiffre d.affaires|r[ée]sultat net|ricavi|fatturato|omzet|omsetning|receitas).{0,80}\d",
    "acquisitions_partenariats": r"acquir|acquisition|merger|partnership|partenariat|acquisi[sz]ion|overname|oppkj[øo]p|aquisi[cç]",
    "investissements": r"invest(s|ed|ing|ment)? in |capex|capital expenditure|new (plant|factory|facility|site)|nouvelle usine|investit|investiment|nuovo stabilimento",
    "strategie": r"strateg|strat[ée]gi|strategy|our (mission|priorities|vision)|nos priorit",
    "risques": r"headwinds?|uncertaint|risques? (li[ée]s|de)|tariffs?\b|shortage|profit warning|impairment",
}
BRUIT = re.compile(r"cookie|privacy|confidentialit|newsletter|subscribe|s.abonner|javascript|browser|all rights reserved|tous droits|iscriviti|consent|unsubscribe|click here", re.I)

def extraits(pages):
    """[[categorie, extrait, adresse]] : 10 phrases au plus, 3 par catégorie, les plus chiffrées d'abord."""
    vus, trouves = set(), []
    for url, texte in pages:
        for p in re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý0-9])|\n", texte):
            p, cle = p.strip(), " ".join(p.lower().split())
            if not 50 <= len(p) <= 280 or len(p.split()) < 8 or cle in vus or BRUIT.search(p):
                continue
            cat = next((c for c, motif in CATEGORIES.items() if re.search(motif, p, re.I)), None)
            if cat:
                vus.add(cle)
                note_ = 3 * bool(re.search(r"\d\s*(%|million|billion|milliard|miliard|milion|€|EUR|NOK|bn\b|m\b)|€\s*\d", p)) + bool(re.search(r"20(2[6-9]|30)", p))
                trouves.append((note_, len(trouves), [cat, p, url]))
    par, garde = {}, []
    for _, _, x in sorted(trouves, key=lambda t: (-t[0], t[1])):
        if par.get(x[0], 0) < 3 and len(garde) < 10:
            par[x[0]] = par.get(x[0], 0) + 1
            garde.append(x)
    return garde

# faits nouveaux : le premier type qui correspond l'emporte
NOUVEAUTES = {
    "alerte": r"profit warning|avertissement sur r[ée]sultat|product recall|rappel de produit|lawsuit|litigation|contentieux|data breach|cyber ?attack",
    "brevet": r"patents?\b|brevets?\b|brevett",
    "contrat": r"(awarded|wins?|won|signs?|signed|secures?|secured|receives?|received).{0,60}(contract|order|tender|framework agreement)|contract (worth|valued)|new order|(remporte|d[ée]croche|signe).{0,60}(contrat|commande|march[ée])|commessa|aggiudica|kontrakt",
    "autorisation": r"\bapprov(al|ed|es)\b|marketing authori[sz]ation|\bFDA\b|CE mark|homologation|autorisation de mise|certification|approvazione",
    "produit": r"launch(es|ed)?\b|unveils?\b|introduces?\b|lance |d[ée]voile|lancia",
    "acquisition_partenariat": r"acquir|acquisition|merger|partnership|joint venture|partenariat|rachat|acquisi[sz]ion|\bMoU\b",
    "investissement": r"new (plant|factory|facility)|nouvelle usine|nuovo stabilimento|capacity expansion|invests? (€|in )",
    "direction": r"appoint(s|ed|ment)|nomination|nomm[ée]|new (CEO|CFO|chair)|nomina",
}

def evenements(pages):
    """[(type, phrase, adresse)] : titres et phrases qui annoncent un fait."""
    vus, out = set(), []
    for url, texte in pages:
        for p in re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý0-9])|\n", texte):
            p, cle = p.strip(), empreinte(p)
            if not 30 <= len(p) <= 280 or len(p.split()) < 5 or cle in vus or BRUIT.search(p):
                continue
            typ = next((t for t, motif in NOUVEAUTES.items() if re.search(motif, p, re.I)), None)
            if typ:
                vus.add(cle)
                out.append((typ, p, url))
    return out[:40]

def empreinte(phrase):
    return hashlib.sha1("".join(c for c in phrase.lower() if c.isalnum()).encode()).hexdigest()[:10]

def fusionner(avant, pages, jour):
    """Entrée d'une société. « Nouveau » = jamais vu à un passage précédent ; le premier passage sert de référence."""
    ev, vus = evenements(pages), list(avant.get("vus", []))
    neuf = [[t, p, u, jour] for t, p, u in ev if empreinte(p) not in vus] if "vus" in avant else []
    limite = time.strftime("%Y-%m-%d", time.gmtime(time.mktime(time.strptime(jour, "%Y-%m-%d")) - 60 * 86400))
    vus += [h for h in (empreinte(p) for _, p, _ in ev) if h not in vus]
    return {"date": jour, "extraits": extraits(pages) or avant.get("extraits", []),
            "nouveautes": neuf + [x for x in avant.get("nouveautes", []) if x[3] >= limite], "vus": vus[-300:]}

def un(ticker, site, fin):
    if time.time() > fin:
        return ticker, None
    try:
        return ticker, explorer(site)
    except Exception:
        return ticker, None

def test():
    assert not public("http://127.0.0.1/") and not public("http://169.254.169.254/") and public("http://93.184.216.34/")
    t, liens = texte_et_liens("https://a.com/", "text/html", b'<p>We target revenue of 2 billion euros by 2030 across all markets.</p><p>Please accept our cookie policy to continue browsing this strategy website.</p><a href="/strategy">Strategy</a>')
    e = extraits([("https://a.com/", t)])
    assert [x[0] for x in e] == ["objectifs"] and liens[0][0] == "https://a.com/strategy", e
    assert len(extraits([("u", "\n".join(f"Our strategy number {i} is to grow the business in every market." for i in range(9)))])) == 3
    un_ = fusionner({}, [("u", "Company wins a major contract worth 5 million euros today.")], "2026-01-04")
    assert un_["nouveautes"] == [] and len(un_["vus"]) == 1  # premier passage : référence
    deux = fusionner(un_, [("u", "Company wins a major contract worth 5 million euros today.\nCompany files a new patent for its sensor technology.")], "2026-01-11")
    assert [(x[0], x[3]) for x in deux["nouveautes"]] == [("brevet", "2026-01-11")], deux["nouveautes"]
    assert fusionner(deux, [], "2026-06-01")["nouveautes"] == []  # plus de 60 jours
    print("ok")

if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        test(); sys.exit()
    sites = {t: v["site"] for t, v in json.load(open(os.path.join(ICI, "sites.json"), encoding="utf-8"))["sites"].items() if v.get("site")}
    liste = [t for t in (sys.argv[1:] or sites) if t in sites]
    try: avant = json.load(open(SORTIE, encoding="utf-8"))["societes"]
    except (OSError, ValueError, KeyError): avant = {}
    # shortcut: tout est relu chaque semaine et le fichier réécrit ; découper par place si l'historique git pèse trop
    jour, fin, lus = time.strftime("%Y-%m-%d"), time.time() + BUDGET, 0
    ex = ThreadPoolExecutor(8)
    futurs = [ex.submit(un, t, sites[t], fin) for t in liste]
    try:
        for f in as_completed(futurs, timeout=BUDGET + 120):
            t, pages = f.result()
            if pages:  # un site muet ou en panne garde ce qu'il avait
                avant[t], lus = fusionner(avant.get(t, {}), pages, jour), lus + 1
    except Depasse:
        print("temps épuisé : des sites trop lents sont abandonnés")
    if not lus:
        print("aucun extrait : fichier inchangé"); sys.stdout.flush(); os._exit(1)
    json.dump({"date": jour, "societes": dict(sorted((t, v) for t, v in avant.items() if t in sites))}, open(SORTIE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"{lus} sociétés lues sur {len(liste)}, {sum(len(v['extraits']) for v in avant.values())} extraits, {sum(len(v.get('nouveautes', [])) for v in avant.values())} nouveautés")
    sys.stdout.flush(); os._exit(0)  # ne pas attendre un site qui ne répond jamais
