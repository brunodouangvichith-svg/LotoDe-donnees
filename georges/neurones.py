"""Réseau de neurones d'aide à l'analyse : un petit perceptron multicouche (scikit-learn) apprend, sur l'historique des prix de toutes les valeurs Euronext,
quelles valeurs surperforment la médiane du mois sur les 20 séances suivantes. Il ne voit que des prix (momentum, moyennes, RSI, volatilité, repli, volumes) : ni bilans, ni actualités.
Entraîné sur les 60 % de dates les plus anciennes, jugé sur les 40 % récentes (AUC, écart de rendement entre les meilleurs et les moins bons déciles). Il n'est utilisé par l'analyste que si cet avantage est mesuré hors échantillon.
Écrit neurones.json : métriques, verdict d'utilité, et probabilité de surperformance de chaque valeur aujourd'hui.
Usage : python neurones.py   (variables GEORGES_PRIX et GEORGES_SORTIE pour le lancer ailleurs, par exemple sur GitHub). Statistiques, pas une promesse de rendement : pas un conseil financier."""
import json, os, time
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

PRIX = os.environ.get("GEORGES_PRIX", "github/georges/prix")
SORTIE = os.environ.get("GEORGES_SORTIE", "neurones.json")
HOR, PAS, DEPART = 20, 5, 252
CARACT = ["r5", "r20", "r60", "r120", "d50", "d200", "rsi", "vol20", "vol60", "repli", "volumes", "amplitude"]
AUC_MIN, ECART_MIN = 0.53, 0.0  # seuils d'utilité hors échantillon : AUC et écart de rendement meilleur décile moins pire décile

def rsi(c, n=14):
    d = c.diff()
    h, b = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean(), (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + h / b.replace(0, np.nan))

def caracteristiques(df):
    """Une ligne par séance, calculée avec le seul passé (aucune fenêtre ne regarde en avant)."""
    c, a = df.close, df.adj_close
    ret = a.pct_change()
    f = pd.DataFrame({"r5": a.pct_change(5), "r20": a.pct_change(20), "r60": a.pct_change(60), "r120": a.pct_change(120),
                      "d50": c / c.rolling(50).mean() - 1, "d200": c / c.rolling(200).mean() - 1, "rsi": rsi(c) / 100,
                      "vol20": ret.rolling(20).std() * np.sqrt(252), "vol60": ret.rolling(60).std() * np.sqrt(252), "repli": c / c.rolling(252).max() - 1,
                      "volumes": (df.volume.rolling(20).mean() / df.volume.rolling(100).mean().replace(0, np.nan)).clip(0, 5),
                      "amplitude": ((df.high - df.low) / c).rolling(20).mean()})
    return f.replace([np.inf, -np.inf], np.nan)

def jeu():
    """(apprentissage et test, dernières lignes de chaque valeur)."""
    lignes, dernieres = [], {}
    for fic in sorted(os.listdir(PRIX)):
        if not fic.endswith(".csv"): continue
        try: df = pd.read_csv(os.path.join(PRIX, fic), index_col="date", parse_dates=True)
        except Exception: continue
        if len(df) < DEPART + HOR + 10: continue
        f = caracteristiques(df)
        f["fwd"] = df.adj_close.shift(-HOR) / df.adj_close - 1
        f["fin"] = df.index.to_series().shift(-HOR)  # date à laquelle le résultat « fwd » est connu
        f["t"] = fic[:-4]
        d = f.dropna(subset=CARACT)
        if len(d): dernieres[fic[:-4]] = d[CARACT].iloc[-1]
        lignes.append(d.iloc[::PAS].dropna(subset=["fwd"]))
    x = pd.concat(lignes)
    x["mois"] = x.index.to_period("M")
    x["exces"] = x.fwd - x.groupby("mois").fwd.transform("median")  # rendement moins la médiane du même mois : on retire l'effet de marché
    x["cible"] = (x.exces > 0).astype(int)
    return x.sort_index(), pd.DataFrame(dernieres).T

def modele():
    return MLPClassifier(hidden_layer_sizes=(32, 16), alpha=1e-3, early_stopping=True, validation_fraction=0.1, n_iter_no_change=8, max_iter=200, random_state=0)

def couper(x):
    """60 % ancien / 40 % récent ; l'apprentissage écarte les lignes dont le résultat n'est pas encore connu à la coupure."""
    coupure = x.index.to_series().quantile(0.6)
    return coupure, x[x.fin <= coupure], x[x.index > coupure]

def evaluer(x):
    coupure, app, test = couper(x)
    sc = StandardScaler().fit(app[CARACT])
    m = modele().fit(sc.transform(app[CARACT]), app.cible)
    p = m.predict_proba(sc.transform(test[CARACT]))[:, 1]
    test = test.assign(p=p)
    auc = float(roc_auc_score(test.cible, p))
    haut, bas = test[test.p >= test.p.quantile(0.9)], test[test.p <= test.p.quantile(0.1)]
    ecart = float(haut.exces.mean() - bas.exces.mean())
    utile = auc >= AUC_MIN and ecart > ECART_MIN
    return {"coupure": str(coupure.date()), "apprentissage": int(len(app)), "test": int(len(test)), "auc_test": round(auc, 4), "meilleur_decile": round(float(haut.exces.mean()), 5),
            "pire_decile": round(float(bas.exces.mean()), 5), "ecart_deciles": round(ecart, 5), "utile": bool(utile)}

if __name__ == "__main__":
    t0 = time.time()
    x, dernieres = jeu()
    mesure = evaluer(x)
    sc = StandardScaler().fit(x[CARACT])
    m = modele().fit(sc.transform(x[CARACT]), x.cible)  # modèle final : toutes les dates
    prob = pd.Series(m.predict_proba(sc.transform(dernieres[CARACT].astype(float)))[:, 1], index=dernieres.index)
    rang = prob.rank(pct=True)
    out = {"date": time.strftime("%Y-%m-%d"), "horizon_jours": HOR, "valeurs": int(x.t.nunique()), "observations": int(len(x)), "caracteristiques": CARACT, "mesure": mesure,
           "prevision": {t: {"p": round(float(prob[t]), 3), "rang": round(float(rang[t]), 3)} for t in prob.index}, "duree_s": round(time.time() - t0)}
    os.makedirs(os.path.dirname(os.path.abspath(SORTIE)), exist_ok=True)
    json.dump(out, open(SORTIE + ".tmp", "w"), separators=(",", ":")); os.replace(SORTIE + ".tmp", SORTIE)
    print(json.dumps(mesure, ensure_ascii=False), f"| {len(prob)} valeurs notées en {out['duree_s']} s")
