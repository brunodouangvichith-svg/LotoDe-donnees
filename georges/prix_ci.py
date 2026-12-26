"""Historique des prix quotidiens de chaque valeur de euronext.json : un CSV par valeur dans georges/prix/<TICKER>.csv (date, open, high, low, close, adj_close, volume).
Premier passage ou lundi (complet) : 5 ans, historique réécrit pour corriger les prix ajustés des dividendes ; autres jours : les 10 derniers jours, fusionnés par date.
Usage : python prix_ci.py [--complet] [TICKER ...]. Sources : Yahoo Finance (yfinance), parfois différées. Informatif, pas un conseil financier."""
import json, os, re, sys, time
import pandas as pd, yfinance as yf
from panier import VEILLE

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(ICI, "prix")
COLS = ["open", "high", "low", "close", "adj_close", "volume"]
LOT = 40

def sur(t): return re.sub(r"[^A-Za-z0-9._-]", "_", t.replace("^", ""))

def lot(tickers, periode):
    """{ticker: DataFrame} ; absent si Yahoo ne renvoie rien pour la valeur."""
    d = yf.download(tickers, period=periode, group_by="ticker", auto_adjust=False, threads=True, progress=False)
    out = {}
    for t in tickers:
        try: x = d[t] if len(tickers) > 1 else d
        except KeyError: continue
        x = x.rename(columns=lambda c: c.lower().replace(" ", "_")).dropna(subset=["close"])
        if len(x): out[t] = x[COLS].copy()
    return out

def ecrire(t, nouveau, complet):
    p = os.path.join(SORTIE, sur(t) + ".csv")
    nouveau.index = pd.to_datetime(nouveau.index).tz_localize(None).normalize()
    nouveau.index.name = "date"
    if not complet and os.path.exists(p):
        ancien = pd.read_csv(p, index_col="date", parse_dates=True)
        nouveau = pd.concat([ancien[~ancien.index.isin(nouveau.index)], nouveau]).sort_index()
    nouveau.round(4).to_csv(p)
    return len(nouveau)

if __name__ == "__main__":
    os.makedirs(SORTIE, exist_ok=True)
    args = sys.argv[1:]
    complet = "--complet" in args or time.gmtime().tm_wday == 0
    args = [a for a in args if a != "--complet"]
    try: tous = sorted(set(VEILLE) | set(json.load(open(os.path.join(ICI, "euronext.json")))["tickers"]))
    except (OSError, ValueError, KeyError): tous = sorted(VEILLE)
    tickers = args or tous
    complet = complet or not all(os.path.exists(os.path.join(SORTIE, sur(t) + ".csv")) for t in tickers)  # une valeur sans fichier : historique complet
    res = {}
    for i in range(0, len(tickers), LOT):
        res.update(lot(tickers[i:i + LOT], "5y" if complet else "10d"))
        time.sleep(1)
    vides = [t for t in tickers if t not in res]
    if len(vides) > len(tickers) / 2:  # Yahoo bloque ou est en panne : on ne touche à aucun fichier
        sys.exit(f"{len(vides)} valeurs sans données sur {len(tickers)} : abandon sans rien écrire")
    lignes = {t: ecrire(t, d, complet) for t, d in res.items()}
    print(f"{'complet (5 ans)' if complet else 'incrémental (10 jours)'} : {len(lignes)} valeurs écrites, {len(vides)} sans données : {vides[:30]}")
