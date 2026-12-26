"""Tri quotidien du panier de Georges, sans modèle d'IA : règles fixes + simulation de Monte Carlo + espérance après frais.
Écrit georges/data/scan.json, scan.md et actus.md. Informatif : ce n'est pas un conseil financier et rien n'est validé par backtest."""
import json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np, pandas as pd, yfinance as yf
from finta import TA
import filtres
from panier import VEILLE

FRAIS, DATA = 0.001, os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

def trier(t):
    try:
        d = yf.Ticker(t).history(period="12mo")
        d.columns = [c.lower() for c in d.columns]
        c = d["close"]
        if len(c) < 60:
            raise ValueError("historique trop court")
        sma, rsi = c.rolling(50).mean().iloc[-1], TA.RSI(d).iloc[-1]
        avis = filtres.avis_regles(c.iloc[-1], sma, rsi)
        tech = {"avis": avis, "prix": round(float(c.iloc[-1]), 2), "rsi": round(float(rsi), 1), "ecart_sma50": round(float(c.iloc[-1] / sma - 1), 4),
                "perf_3m": round(float(c.iloc[-1] / c.iloc[-64] - 1), 4) if len(c) > 64 else None}
        if avis != "achat":
            return {"ticker": t, "etat": "écartée", **tech}
        vol, prix = filtres.vol_parkinson(d["high"], d["low"]), float(c.iloc[-1])
        p = filtres.proba_monte_carlo(prix, vol, 1, mu_jour=float(c.pct_change().tail(60).mean()))
        ecart = filtres.MULT_BARRIERES * vol * np.sqrt(filtres.JOURS)
        ev = p * ecart - (1 - p) * ecart - 2 * FRAIS
        if p < filtres.SEUIL_MC or ev <= 0:
            return {"ticker": t, "etat": "écartée", **tech}
        pertes = -c.pct_change().dropna()
        pertes = pertes[pertes > 0]
        return {"ticker": t, "etat": "candidate", **tech, "prix": round(prix, 2), "objectif": round(prix * (1 + ecart), 2), "stop": round(prix * (1 - ecart), 2),
                "gain_potentiel": round(float(ecart), 4), "horizon_jours": filtres.JOURS, "proba": round(p, 3), "esperance": round(float(ev), 4),
                "es_jour": round(float(pertes[pertes >= np.quantile(pertes, 0.975)].mean()), 4)}
    except Exception as e:
        return {"ticker": t, "etat": "erreur", "raison": str(e)[:80]}

def actus(t):
    try:
        return [f"- {n['content']['pubDate'][:10]} · {n['content'].get('provider', {}).get('displayName', '')} · {n['content']['title']}" for n in yf.Ticker(t).news[:3]]
    except Exception:
        return []

if __name__ == "__main__":
    try: tickers = sorted(set(VEILLE) | set(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "euronext.json")))["tickers"]))  # toutes les valeurs Euronext
    except (OSError, ValueError, KeyError): tickers = VEILLE
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(trier, tickers))
    erreurs = [r for r in res if r["etat"] == "erreur"]
    if len(erreurs) > len(res) / 2:  # Yahoo bloque ou est en panne : on n'écrase pas les données existantes
        sys.exit(f"{len(erreurs)} erreurs sur {len(res)} valeurs : abandon sans rien écrire")
    cand = sorted((r for r in res if r["etat"] == "candidate"), key=lambda r: -r["proba"])
    json.dump({r["ticker"]: {k: r[k] for k in ("etat", "avis", "prix", "rsi", "ecart_sma50", "perf_3m", "proba") if k in r} for r in res if r["etat"] != "erreur"},
              open(f"{DATA}/technique.json", "w"), separators=(",", ":"))  # toutes les valeurs : base du pré-signal et du tri local
    os.makedirs(DATA, exist_ok=True)
    date = time.strftime("%Y-%m-%d")
    json.dump({"date": date, "total": len(res), "candidates": cand, "erreurs": [r["ticker"] for r in erreurs]}, open(f"{DATA}/scan.json", "w"), ensure_ascii=False, indent=1)
    avert = "*Informatif, pas un conseil financier. Tri automatique sans IA, non validé par backtest ; cours Yahoo Finance, devise locale, parfois différés.*"
    md = [f"# Tri du panier : {date}", "", avert, "", f"{len(cand)} candidates d'achat sur {len(res)} valeurs ({len(erreurs)} sans données).", "",
          "| Valeur | Probabilité | Entrée | Objectif | Stop | Gain potentiel (5 j) | Perte des pires jours |", "|---|---|---|---|---|---|---|"]
    md += [f"| {r['ticker']} | {r['proba']:.0%} | {r['prix']} | {r['objectif']} | {r['stop']} | +{r['gain_potentiel']:.1%} | {r['es_jour']:.1%} |" for r in cand]
    open(f"{DATA}/scan.md", "w").write("\n".join(md) + "\n")
    a = [f"# Actualités des candidates : {date}", "", avert, ""]
    for r in cand[:15]:
        a += [f"## {r['ticker']}"] + (actus(r["ticker"]) or ["- aucune actualité"]) + [""]
    open(f"{DATA}/actus.md", "w").write("\n".join(a))
    print(f"{len(cand)} candidates, {len(erreurs)} erreurs")
