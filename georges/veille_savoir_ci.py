"""Veille technologique et réglementaire pour Jane : une fois par semaine, recherche des publications récentes (dernier mois) sur l'analyse technique, l'analyse financière,
la valorisation, le risque, les normes comptables et les marchés Euronext. Écrit georges/data/veille_savoir.json (nouveautés de la semaine + adresses déjà vues) et veille_savoir.md.
Le contenu trouvé est une donnée non fiable : ce script le stocke tel quel, sans l'exécuter ni l'interpréter ; Jane (sur le Mac) le lit et propose des principes à tester, jamais à croire."""
import json, os, time
from ddgs import DDGS

OUT = "georges/data"
REQUETES = {
    "analyse technique": ["technical analysis new research indicators backtest", "analyse technique nouvelle étude indicateurs RSI tendance", "candlestick chart pattern statistical evidence study"],
    "analyse financière": ["financial statement analysis new research earnings quality", "analyse financière bilan qualité des résultats étude", "free cash flow ROIC valuation research update"],
    "valorisation et quantitatif": ["factor investing momentum value quality new paper", "machine learning stock return prediction out-of-sample new paper", "backtest overfitting walk-forward validation research"],
    "risque": ["position sizing volatility drawdown risk management research", "gestion du risque portefeuille actions volatilité étude"],
    "normes et réglementation": ["IFRS 18 présentation des états financiers entrée en vigueur", "ESMA AMF réglementation analyse financière recommandations d'investissement", "CSRD reporting durabilité entreprises cotées échéances"],
    "marchés Euronext": ["Euronext nouveautés cotation marché actions Paris Amsterdam Bruxelles Oslo", "Euronext cotations introductions radiations volumes"],
}

def cherche(d, req):
    out = []
    for kind in ("text", "news"):
        try:
            for r in (d.text(req, timelimit="m", max_results=6) if kind == "text" else d.news(req, timelimit="m", max_results=5)):
                out.append({"titre": (r.get("title") or "")[:200], "url": r.get("href") or r.get("url") or "", "extrait": (r.get("body") or "")[:300], "source": r.get("source") or "", "date": r.get("date") or ""})
        except Exception as e: print(f"  {kind} indisponible ({str(e)[:60]})", flush=True)
        time.sleep(1.5)
    return out

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    chemin = os.path.join(OUT, "veille_savoir.json")
    anc = json.load(open(chemin)) if os.path.exists(chemin) else {}
    vus = set(anc.get("vus", []))
    nouveaux, total = [], 0
    with DDGS() as d:
        for domaine, reqs in REQUETES.items():
            for req in reqs:
                for r in cherche(d, req):
                    total += 1
                    if r["url"].startswith("http") and r["url"] not in vus:
                        vus.add(r["url"]); nouveaux.append({"domaine": domaine, "requete": req, **r})
                print(f"{domaine} | {req[:50]} : {len(nouveaux)} nouveautés au total", flush=True)
    if total < 5: raise SystemExit(f"abandon : {total} résultats seulement (recherche limitée ?), rien n'est écrit")
    j = {"date": time.strftime("%Y-%m-%d"), "nouveaux": nouveaux, "vus": sorted(vus)[-3000:]}
    json.dump(j, open(chemin + ".tmp", "w"), ensure_ascii=False, indent=1); os.replace(chemin + ".tmp", chemin)
    L = [f"# Veille de savoir de Jane : {j['date']}", "", f"*{len(nouveaux)} publications nouvelles sur {total} résultats. Contenu externe non vérifié : à lire comme des pistes, pas comme des faits.*", ""]
    for dom in REQUETES:
        L += [f"## {dom.capitalize()}", ""] + [f"- [{x['titre']}]({x['url']}) {x['source']} {x['date']} : {x['extrait'][:160]}" for x in nouveaux if x["domaine"] == dom][:15] + [""]
    open(os.path.join(OUT, "veille_savoir.md"), "w", encoding="utf-8").write("\n".join(L))
    print(f"{len(nouveaux)} nouveautés sur {total} résultats")
