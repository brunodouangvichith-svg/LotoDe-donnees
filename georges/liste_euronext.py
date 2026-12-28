"""Liste des actions cotées sur Euronext (Yahoo Finance) -> georges/euronext.json.
Moins de 500 valeurs = panne ou blocage : on garde l'ancienne liste. Informatif, pas un conseil financier."""
import json, os, re, sys, time
import yfinance as yf
from yfinance import EquityQuery as Q

BOURSES = {"PAR": "Paris", "AMS": "Amsterdam", "BRU": "Bruxelles", "LIS": "Lisbonne", "MIL": "Milan", "OSL": "Oslo", "ISE": "Dublin"}
PAGES_MAX = 8  # 2 000 lignes par place : Paris en compte 964, Oslo 460 ; trié par capitalisation décroissante, les sociétés viennent avant les certificats
CAP_MIN = 10_000_000  # devise locale : écarte les micro-capitalisations, warrants et coquilles
# Yahoo range dans « actions » des obligations (OLO, FRN, ISIN) et des ETP, et laisse la capitalisation vide à de vraies sociétés (Gjensidige, ageas, Euronext N.V.) :
DETTE = re.compile(r"%|\bFRN\b|\bOLO\b|PERPETUAL|\bCALL\b|COVERED|\bZC\b|\bSUB\b|\bFX\b|\bMC\b|\d{4}-\d{2}", re.I)
PRODUIT = re.compile(r"WisdomTree|IncomeShares|Leverage Shares|\bETP\b|\bETF\b|iShares|Xtrackers|Lyxor|Invesco|VanEck|21Shares|Pantarai|Physical|Bitcoin|\bEther\b|\b\d+x\b", re.I)
ISIN = re.compile(r"^[A-Z]{2}[0-9A-Z]{10}\.|-PRO\.")  # symbole = ISIN, ou titre de dette norvégien
SOCIETE = re.compile(r"\b(S\.?A\.?S?|N\.?V\.?|ASA|SE|AB|plc|AS|Ltd|S\.p\.A|SpA|Group|Holding|Corp|Inc|AG|SCA|A/S|Oyj|BV)\b\.?", re.I)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "euronext.json")

def page(ex, off):
    for essai in range(3):
        try:
            return yf.screen(Q("eq", ["exchange", ex]), size=250, offset=off, sortField="intradaymarketcap", sortAsc=False)["quotes"]
        except Exception:
            time.sleep(5 * (essai + 1))
    raise RuntimeError(f"Yahoo ne répond pas pour {ex}")

def garde(x):
    """Une action : capitalisation d'au moins CAP_MIN, ou capitalisation vide mais nom de société ; jamais une dette ni un ETP."""
    if x.get("quoteType") != "EQUITY": return False
    nom = f"{x.get('longName') or ''} {x.get('shortName') or ''}"
    if ISIN.search(x["symbol"]) or DETTE.search(nom) or PRODUIT.search(nom): return False
    cap = x.get("marketCap") or 0
    if cap >= CAP_MIN: return True
    # capitalisation vide : une société qui a coté ces 45 derniers jours (écarte les lignes périmées, comme Christian Dior après son retrait de la cote)
    return cap == 0 and bool(SOCIETE.search(nom)) and time.time() - (x.get("regularMarketTime") or 0) < 45 * 86400

def sans_doublon(quotes):
    """Une société cotée sous deux symboles à la même place : on garde la ligne la mieux renseignée."""
    best = {}
    for x in quotes:
        k = (x.get("longName") or x.get("shortName") or x["symbol"]).lower()
        if k not in best or (x.get("marketCap") or 0, -len(x["symbol"])) > (best[k].get("marketCap") or 0, -len(best[k]["symbol"])):
            best[k] = x
    return list(best.values())

# Symboles Yahoo « fantômes » d'Oslo (un seul cours) qui doublent le vrai symbole de la société
REMPLACE = {f"{a}.OL": f"{b}.OL" for a, b in (p.split(":") for p in
    "ABGO:ABG ENHO:ENH NYKDO:NYKD ODFBO:ODFB ODFO:ODF ODLO:ODL OETO:OET OTLO:OTL PLSVO:PLSV PUBLIO:PUBLI SNIO:SNI WWIO:WWI".split())}

def liste():
    par = {}
    for ex, nom in BOURSES.items():
        quotes, off = [], 0
        while off < PAGES_MAX * 250:  # jusqu'au bout, mais Milan range ~28 000 certificats dans « actions » : on s'arrête à 2 000 lignes par place
            q = page(ex, off)
            quotes += [x for x in q if garde(x)]
            if len(q) < 250:
                break
            off += 250
            time.sleep(1)
        par[nom] = list(dict.fromkeys(REMPLACE.get(x["symbol"], x["symbol"]) for x in sans_doublon(quotes)))
    return par

if __name__ == "__main__":
    try:
        par = liste()
    except Exception as e:
        sys.exit(f"liste inchangée : {e}") if os.path.exists(OUT) else sys.exit(str(e))
    tous = sorted({s for v in par.values() for s in v})
    if len(tous) < 500 and os.path.exists(OUT):
        print(f"seulement {len(tous)} valeurs : liste inchangée"); sys.exit(0)
    json.dump({"date": time.strftime("%Y-%m-%d"), "par_bourse": {k: len(v) for k, v in par.items()}, "tickers": tous}, open(OUT, "w"), indent=0)
    print(len(tous), "valeurs", {k: len(v) for k, v in par.items()})
