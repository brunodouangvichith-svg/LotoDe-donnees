"""Pré-signal à règles, sans IA, pour toutes les valeurs : croise la solidité comptable (notes/), la tendance et le RSI (data/technique.json) et, pour les candidates,
la probabilité Monte Carlo. Écrit georges/data/signaux_regles.json et signaux_regles.md. Sert à classer les valeurs avant lecture par l'analyste.
Règles fixes, non validées par backtest. Informatif, pas un conseil financier."""
import json, os, re, time

ICI = os.path.dirname(os.path.abspath(__file__))
DATA, NOTES = os.path.join(ICI, "data"), os.path.join(ICI, "notes")
SOLIDITE = {"solide": 1.0, "à surveiller": 0.8, "fragile": 0.0}

def solidite(ticker):
    try: txt = open(os.path.join(NOTES, re.sub(r"[^A-Za-z0-9._-]", "_", ticker.replace("^", "")) + ".md"), encoding="utf-8").read(2500)
    except OSError: return "n/d"
    return (re.search(r"Solidité comptable : \**([^*\n]+?)\**\s*$", txt, re.M) or [0, "n/d"])[1].strip()

def signal(t, sol):
    """achat : tendance haussière confirmée, Monte Carlo ≥ seuil et espérance positive (état « candidate »), comptes non fragiles.
    vente : tendance baissière et comptes fragiles. Sinon neutre."""
    if t["etat"] == "candidate" and sol in ("solide", "à surveiller"): return "achat", round(t["proba"] * SOLIDITE[sol], 3)
    if t["avis"] == "vente" and sol == "fragile": return "vente", round(1 - t["proba"] if t.get("proba") else 0.5, 3)
    return "neutre", 0.0

if __name__ == "__main__":
    tech = json.load(open(os.path.join(DATA, "technique.json")))
    out = []
    for tk, t in sorted(tech.items()):
        sol = solidite(tk); s, score = signal(t, sol)
        out.append({"ticker": tk, "signal": s, "score": score, "solidite": sol, **{k: t.get(k) for k in ("prix", "rsi", "ecart_sma50", "perf_3m", "proba")}})
    out.sort(key=lambda x: (x["signal"] != "achat", x["signal"] != "vente", -x["score"]))
    n = {k: sum(x["signal"] == k for x in out) for k in ("achat", "vente", "neutre")}
    date = time.strftime("%Y-%m-%d")
    json.dump({"date": date, "compte": n, "signaux": out}, open(os.path.join(DATA, "signaux_regles.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    md = [f"# Pré-signal à règles : {date}", "", "*Sans IA, règles fixes, non validées par backtest. Informatif, pas un conseil financier.*", "",
          f"{n['achat']} achat, {n['vente']} vente, {n['neutre']} neutre sur {len(out)} valeurs.", "", "| Valeur | Signal | Solidité | Probabilité | RSI | Écart à la moyenne 50 j | Perf. 3 mois |", "|---|---|---|---|---|---|---|"]
    f = lambda x, p: "n/d" if x is None else f"{x:{p}}"
    md += [f"| {x['ticker']} | {x['signal']} | {x['solidite']} | {f(x['proba'], '.0%')} | {f(x['rsi'], '.0f')} | {f(x['ecart_sma50'], '+.1%')} | {f(x['perf_3m'], '+.1%')} |" for x in out if x["signal"] != "neutre"]
    open(os.path.join(DATA, "signaux_regles.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print(n)
