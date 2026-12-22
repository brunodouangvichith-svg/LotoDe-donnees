"""Liste des actions cotées sur Euronext (Yahoo Finance) -> georges/euronext.json.
Moins de 500 valeurs = panne ou blocage : on garde l'ancienne liste. Informatif, pas un conseil financier."""
import json, os, sys, time
import yfinance as yf
from yfinance import EquityQuery as Q

BOURSES = {"PAR": "Paris", "AMS": "Amsterdam", "BRU": "Bruxelles", "LIS": "Lisbonne", "MIL": "Milan", "OSL": "Oslo", "ISE": "Dublin"}
CAP_MIN = 10_000_000  # devise locale : écarte warrants, certificats et coquilles sans capitalisation
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "euronext.json")

def page(ex, off):
    for essai in range(3):
        try:
            return yf.screen(Q("eq", ["exchange", ex]), size=250, offset=off, sortField="intradaymarketcap", sortAsc=False)["quotes"]
        except Exception:
            time.sleep(5 * (essai + 1))
    raise RuntimeError(f"Yahoo ne répond pas pour {ex}")

def liste():
    par = {}
    for ex, nom in BOURSES.items():
        sym, off = [], 0
        while True:
            q = page(ex, off)
            sym += [x["symbol"] for x in q if x.get("quoteType") == "EQUITY" and (x.get("marketCap") or 0) >= CAP_MIN]
            if len(q) < 250 or (q[-1].get("marketCap") or 0) < CAP_MIN:  # trié par capitalisation décroissante
                break
            off += 250
            time.sleep(1)
        par[nom] = sym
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
