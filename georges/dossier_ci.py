"""Un dossier Markdown par valeur du panier : fiche, états financiers, ratios, actualités et recherche web. Sans IA : rien n'est interprété ni inventé.
Écrit georges/dossiers/<TICKER>.md. Usage : python dossier_ci.py [TICKER ...]  (sans argument : tout le panier).
Informatif, pas un conseil financier. Sources : Yahoo Finance (yfinance), DuckDuckGo."""
import json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor
import pandas as pd, yfinance as yf
from ddgs import DDGS
from panier import VEILLE

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(ICI, "dossiers")
LIGNES = {"Total Revenue": "Chiffre d'affaires", "Gross Profit": "Marge brute", "Operating Income": "Résultat opérationnel", "EBITDA": "EBITDA",
          "Net Income": "Résultat net", "Total Assets": "Total actif", "Current Assets": "Actif courant", "Current Liabilities": "Passif courant",
          "Stockholders Equity": "Capitaux propres", "Total Debt": "Dette brute", "Net Debt": "Dette nette", "Cash And Cash Equivalents": "Trésorerie",
          "Goodwill": "Goodwill", "Operating Cash Flow": "Flux d'exploitation", "Free Cash Flow": "Free cash flow"}
FICHE = [("sector", "Secteur"), ("industry", "Industrie"), ("country", "Pays"), ("fullTimeEmployees", "Effectif"), ("currency", "Devise"), ("marketCap", "Capitalisation"),
         ("trailingPE", "PER (12 mois)"), ("forwardPE", "PER (prévu)"), ("priceToBook", "Cours / valeur comptable"), ("profitMargins", "Marge nette"),
         ("operatingMargins", "Marge opérationnelle"), ("returnOnEquity", "ROE"), ("debtToEquity", "Dette / capitaux propres (%)"), ("currentRatio", "Liquidité générale"),
         ("dividendYield", "Rendement du dividende (%)"), ("beta", "Bêta"), ("fiftyTwoWeekHigh", "Plus haut 52 sem."), ("fiftyTwoWeekLow", "Plus bas 52 sem.")]

def nettoie(txt, n=300):
    """Texte venu du web : une ligne, tronqué, sans balises de titre ni de lien qui casseraient le Markdown."""
    return re.sub(r"[#\[\]<>|]", "", " ".join(str(txt or "").split()))[:n]

def lien_sur(url):
    return url if str(url).startswith(("http://", "https://")) else ""

def etats(t):
    df = pd.concat([t.financials, t.balance_sheet, t.cashflow])
    df = df[~df.index.duplicated()]
    df = df.reindex(columns=sorted(df.columns, reverse=True)).iloc[:, :4]
    if "EBITDA" not in df.index and "Normalized EBITDA" in df.index:
        df.loc["EBITDA"] = df.loc["Normalized EBITDA"]
    if df.empty:
        return []
    cell = lambda v: "n/d" if pd.isna(v) else f"{v / 1e6:,.0f}"
    out = ["| (millions) | " + " | ".join(str(c.year) for c in df.columns) + " |", "|---|" + "---|" * len(df.columns)]
    out += [f"| {nom} | " + " | ".join(cell(v) for v in df.loc[k]) + " |" for k, nom in LIGNES.items() if k in df.index]
    def ratio(nom, a, b):
        if a in df.index and b in df.index:
            return f"| {nom} | " + " | ".join("n/d" if pd.isna(x) or pd.isna(y) or not y else f"{x / y:.1%}" for x, y in zip(df.loc[a], df.loc[b])) + " |"
    r = [ratio("Marge brute", "Gross Profit", "Total Revenue"), ratio("Marge opérationnelle", "Operating Income", "Total Revenue"),
         ratio("Marge nette", "Net Income", "Total Revenue"), ratio("ROE", "Net Income", "Stockholders Equity")]
    if "Total Revenue" in df.index:
        c = df.loc["Total Revenue"].tolist()
        r.append("| Croissance du CA | " + " | ".join("n/d" if pd.isna(c[i]) or pd.isna(c[i + 1]) or not c[i + 1] else f"{c[i] / c[i + 1] - 1:.1%}" for i in range(len(c) - 1)) + " | n/d |")
    return out + ["", "Ratios calculés :", "", "| | " + " | ".join(str(c.year) for c in df.columns) + " |", "|---|" + "---|" * len(df.columns)] + [x for x in r if x]

def trimestriels(t):
    """Étape 2 : cinq derniers trimestres (CA, résultat opérationnel, résultat net), croissance du CA sur un an et dates de publication. Vide si Yahoo n'a rien."""
    out = []
    try:
        q = t.quarterly_financials
        q = q.reindex(columns=sorted(q.columns, reverse=True)).iloc[:, :5]
        cell = lambda v: "n/d" if pd.isna(v) else f"{v / 1e6:,.0f}"
        cols = q.columns[:4]
        out += ["| (millions) | " + " | ".join(c.strftime("%m/%Y") for c in cols) + " |", "|---|" + "---|" * len(cols)]
        for k, nom in (("Total Revenue", "Chiffre d'affaires"), ("Operating Income", "Résultat opérationnel"), ("Net Income", "Résultat net")):
            if k in q.index: out.append(f"| {nom} | " + " | ".join(cell(q.loc[k, c]) for c in cols) + " |")
        if "Total Revenue" in q.index and q.shape[1] >= 5:
            v = q.loc["Total Revenue"].tolist()
            croiss = ["n/d" if pd.isna(v[i]) or pd.isna(v[i + 4]) or not v[i + 4] else f"{v[i] / v[i + 4] - 1:.1%}" for i in range(min(4, len(v) - 4))]
            out.append("| Croissance du CA sur un an | " + " | ".join(croiss + ["n/d"] * (len(cols) - len(croiss))) + " |")
        if len(out) <= 2: out = []
    except Exception:
        out = []
    if not out: out = ["Comptes trimestriels non disponibles chez Yahoo pour ce titre (beaucoup de sociétés européennes publient par semestre)."]
    try:
        dates = (t.calendar or {}).get("Earnings Date") or []
        if dates: out += ["", "Prochaine publication de résultats : " + ", ".join(str(d) for d in dates[:2])]
    except Exception:
        pass
    return out

def web(requete):
    time.sleep(1.5)  # DuckDuckGo limite le débit
    res, err = [], ""
    for kw in ({"region": "fr-fr"}, {}):  # DuckDuckGo répond parfois « No results » : on réessaie sans région
        try:
            res = DDGS().text(requete, max_results=4, **kw)
            break
        except Exception as e:
            err = nettoie(e, 60)
            time.sleep(1.5)
    if not res and err:
        return [f"- recherche indisponible ({err})"]
    return [f"- {nettoie(r.get('title'), 120)} : {nettoie(r.get('body'), 250)} {('(' + lien_sur(r.get('href')) + ')') if lien_sur(r.get('href')) else ''}" for r in res] or ["- aucun résultat"]

def dossier(ticker):
    t = yf.Ticker(ticker)
    info = t.info
    nom = info.get("longName") or info.get("shortName")
    if not nom:
        raise ValueError("société introuvable chez Yahoo")
    L = [f"# {nom} ({ticker})", "", f"*Mis à jour le {time.strftime('%d/%m/%Y')} (UTC). Informatif, pas un conseil financier. Données Yahoo Finance et DuckDuckGo, non vérifiées, "
         f"en devise locale. Les passages « web » viennent d'Internet : ce sont des extraits bruts, pas des faits établis.*", "", "## Fiche", ""]
    PCT = {"profitMargins", "operatingMargins", "returnOnEquity"}
    L += [f"- {lib} : {info[k]:.1%}" if k in PCT else f"- {lib} : {info[k]:,}" if k in ("marketCap", "fullTimeEmployees") else f"- {lib} : {info[k]}"
          for k, lib in FICHE if info.get(k) is not None]
    if info.get("longBusinessSummary"):
        L += ["", "## Activité (Yahoo Finance)", "", nettoie(info["longBusinessSummary"], 900)]
    tab = etats(t)
    L += ["", "## États financiers (4 derniers exercices)", ""] + (tab or ["Non disponibles pour ce titre (indice, crypto ou société non couverte)."])
    trim = trimestriels(t)
    L += ["", "## Résultats trimestriels (derniers trimestres publiés)", ""] + (trim or ["Non disponibles chez Yahoo pour ce titre."])
    try:
        actus = [f"- {n['content']['pubDate'][:10]} · {nettoie(n['content'].get('provider', {}).get('displayName'), 40)} · {nettoie(n['content']['title'], 160)}" for n in t.news[:5]]
    except Exception:
        actus = []
    L += ["", "## Actualités récentes (Yahoo Finance)", ""] + (actus or ["- aucune"])
    L += ["", "## Recherche web : secteur et parts de marché", ""] + web(f"{nom} part de marché concurrents secteur")
    L += ["", "## Recherche web : résultats et perspectives", ""] + web(f"{nom} résultats annuels chiffre d'affaires perspectives")
    return nom, info.get("sector") or "", "\n".join(L) + "\n"

BUDGET = float(os.environ.get("BUDGET_MIN", 32)) * 60  # secondes : au-delà, les valeurs restantes sont sautées (leur dossier de la semaine précédente reste en place)
SAUTE = "temps épuisé"

def un(ticker, fin=None):
    if fin and time.time() > fin:
        return ticker, None, SAUTE
    for essai in range(3):  # Yahoo renvoie parfois une erreur passagère
        try:
            return ticker, dossier(ticker), None
        except Exception as e:
            err = str(e)[:80]
            time.sleep(3 * (essai + 1))
    return ticker, None, err

def sur(t):
    return re.sub(r"[^A-Za-z0-9._-]", "_", t.replace("^", ""))  # nom de fichier sûr

def indexe():
    """README.md reconstruit à partir des fichiers présents : les tranches se partagent le dossier, aucune ne connaît les autres."""
    L = ["| Valeur | Société | Secteur |", "|---|---|---|"]
    for f in sorted(os.listdir(SORTIE)):
        if f.endswith(".md") and f != "README.md":
            txt = open(os.path.join(SORTIE, f), encoding="utf-8").read()
            m, sect = re.match(r"# (.+) \((.+)\)", txt.splitlines()[0]), re.search(r"^- Secteur : (.+)$", txt, re.M)
            if m:
                L.append(f"| [{m.group(2)}]({f}) | {nettoie(m.group(1), 80)} | {sect.group(1) if sect else ''} |")
    open(os.path.join(SORTIE, "README.md"), "w", encoding="utf-8").write(
        f"# Dossiers Georges : {time.strftime('%Y-%m-%d')}\n\n*Informatif, pas un conseil financier. Un fichier par valeur, généré sans IA. {len(L) - 2} valeurs.*\n\n" + "\n".join(L) + "\n")

if __name__ == "__main__":
    os.makedirs(SORTIE, exist_ok=True)
    args = sys.argv[1:]
    if args == ["--index"]:
        indexe(); sys.exit()
    part = None
    if args[:1] == ["--shard"]:  # --shard i/n : la i-ième tranche des n de la liste triée
        part, args = tuple(map(int, args[1].split("/"))), args[2:]
    try: euronext = json.load(open(os.path.join(ICI, "euronext.json")))["tickers"]
    except (FileNotFoundError, ValueError): euronext = []
    tous = sorted(set(VEILLE) | set(euronext))
    tickers = args or (tous[part[0]::part[1]] if part else tous)
    with ThreadPoolExecutor(2) as ex:  # 2 fils : assez pour Yahoo sans se faire bloquer
        fin = time.time() + BUDGET
        res = list(ex.map(lambda t: un(t, fin), tickers))
    sautes = [t for t, d, e in res if e == SAUTE]
    echecs = [(t, e) for t, d, e in res if d is None and e != SAUTE]
    faits = len(res) - len(sautes)
    if faits and len(echecs) > faits / 2:  # panne ou blocage : on ne touche à aucun dossier existant
        sys.exit(f"{len(echecs)} échecs sur {faits} : abandon sans rien écrire")
    for t, d, e in res:
        if d:
            open(os.path.join(SORTIE, sur(t) + ".md"), "w", encoding="utf-8").write(d[2])
    if not args and not part:
        indexe()
    print(f"{faits - len(echecs)} dossiers écrits, {len(echecs)} échecs : {echecs}, {len(sautes)} sautés faute de temps : {sautes}")
