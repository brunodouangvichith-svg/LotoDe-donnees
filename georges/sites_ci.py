"""Site web de chaque société de la liste Euronext. Sans IA.
Source : le champ « website » de Yahoo Finance ; à défaut, une recherche DuckDuckGo dont on ne garde qu'un domaine portant le nom de la société
(marqué « recherche » : à vérifier). Écrit georges/sites.json. Reprise : les sites déjà trouvés ne sont pas redemandés.
Usage : python sites_ci.py [TICKER ...]   |   python sites_ci.py --test"""
import json, os, re, sys, time, unicodedata
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(ICI, "sites.json")
BUDGET = float(os.environ.get("BUDGET_MIN", 40)) * 60  # au-delà, les valeurs restantes attendent le prochain passage
ANNUAIRES = re.compile(r"wikipedia|yahoo|boursorama|bloomberg|reuters|marketscreener|zonebourse|investing|linkedin|facebook|euronext|societe\.com|pappers|wsj|morningstar|tradingview|google|youtube")
GENERIQUES = {"group", "groupe", "holding", "holdings", "company", "societe", "spa", "asa", "plc", "international", "industries", "the", "compagnie", "corporation", "limited"}

def plat(t):
    return re.sub(r"[^a-z0-9 ]", " ", unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower())

def adresse(url):
    """Adresse web propre, ou None : http(s) seulement, avec un nom de domaine."""
    url = str(url or "").strip()
    if url and "://" not in url: url = "https://" + url
    p = urlsplit(url)
    return url if p.scheme in ("http", "https") and re.fullmatch(r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}", p.hostname or "") else None

def choisir(nom, resultats):
    """Parmi des résultats de recherche, le premier domaine qui porte un mot distinctif du nom et n'est pas un annuaire."""
    mots = [m for m in plat(nom).split() if len(m) >= 4 and m not in GENERIQUES]
    for r in resultats:
        u = adresse(r.get("href"))
        if not u: continue
        hote = urlsplit(u).hostname.lower()
        label = hote.split(".")[-2].replace("-", "")
        if not ANNUAIRES.search(hote) and any(m in label for m in mots):
            return f"https://{hote}/"
    return None

def chercher(ticker):
    import yfinance as yf
    from ddgs import DDGS
    for essai in range(3):
        try:
            info = yf.Ticker(ticker).info
            break
        except Exception:
            info = {}
            time.sleep(3 * (essai + 1))
    nom = info.get("longName") or info.get("shortName")
    if not nom: return ticker, None
    site = adresse(info.get("website"))
    if site: return ticker, {"nom": nom, "site": site, "source": "yahoo"}
    try:
        time.sleep(1.5)  # DuckDuckGo limite le débit
        site = choisir(nom, DDGS().text(f"{nom} site officiel investisseurs", max_results=6))
    except Exception:
        site = None
    return ticker, {"nom": nom, "site": site, "source": "recherche" if site else None}

def test():
    assert adresse("www.ucb.com") == "https://www.ucb.com" and adresse("javascript:alert(1)") is None and adresse("") is None
    r = [{"href": "https://fr.wikipedia.org/wiki/Vinci"}, {"href": "https://www.autre.com/vinci"}, {"href": "https://www.vinci.com/finance"}]
    assert choisir("VINCI SA", r) == "https://www.vinci.com/"
    assert choisir("Groupe Holding SA", r) is None  # aucun mot distinctif : on ne devine pas
    print("ok")

if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        test(); sys.exit()
    liste = sys.argv[1:] or json.load(open(os.path.join(ICI, "euronext.json"), encoding="utf-8"))["tickers"]
    try: sites = json.load(open(SORTIE, encoding="utf-8"))["sites"]
    except (OSError, ValueError, KeyError): sites = {}
    if not sys.argv[1:]: sites = {t: v for t, v in sites.items() if t in set(liste)}  # les valeurs sorties de la cote disparaissent
    # shortcut: un site trouvé n'est jamais revérifié ; supprimer sites.json pour tout refaire
    a_faire, fin = [t for t in liste if not sites.get(t, {}).get("site")], time.time() + BUDGET
    with ThreadPoolExecutor(3) as ex:
        for t, v in ex.map(lambda t: chercher(t) if time.time() < fin else (t, None), a_faire):
            if v: sites[t] = v
    trouves = sum(bool(v.get("site")) for v in sites.values())
    if not trouves: sys.exit("aucun site trouvé : fichier inchangé")
    json.dump({"date": time.strftime("%Y-%m-%d"), "sites": dict(sorted(sites.items()))}, open(SORTIE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"{trouves} sites sur {len(liste)} valeurs ({sum(v.get('source') == 'recherche' for v in sites.values())} par recherche, à vérifier)")
