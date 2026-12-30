"""Neo : version locale du projet « Système de neurones » (12 critères, horizon 10 séances, frais), sur les fichiers de prix, sans PostgreSQL.
Réseau d'une couche de 8 neurones (113 poids), 10 départs moyennés, réappris chaque mois sur le seul passé ; comparé à « acheter et garder » et à la moyenne 200 séances.
Usage : python neo.py  (GEORGES_PRIX=local/prix10 pour 10 ans)   (--tout : note toutes les actions ; écrit neo.json, ou NEO_SORTIE, et ajoute une ligne à neo_essais.jsonl). Statistiques, pas un conseil en investissement."""
import json, os, sys, time, warnings
import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from sklearn.metrics import roc_auc_score
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
import neurones

HOR, N_ACTIONS, N_RESEAUX = 10, 40, 10
FRAIS = 0.006  # hypothèse, aller-retour : courtage + écart achat-vente + taxe sur les transactions ; impôt sur les gains non compté
ACHAT, VENTE = 0.60, 0.40
CRITERES = ["r5", "r20", "r60", "rsi", "ecart50", "ecart200", "macd", "vol20", "atr", "volume_rel", "haut250", "force_rel"]

# Opérations que Yahoo n'ajuste pas : le saut de ce jour-là est faux, on l'annule. Vus au contrôle des 40 actions (variation de plus de 40 %).
RUPTURES = {"ATO.PA": "2024-11-12", "VIV.PA": "2024-12-09"}  # regroupement d'actions ; scission

def raccorder(df, jour):
    """Ramène les prix d'avant « jour » à l'échelle d'après : variation nulle ce jour-là."""
    avant = df.index < pd.Timestamp(jour)
    if avant.all() or not avant.any(): return df
    k = df.close[~avant].iloc[0] / df.close[avant].iloc[-1]
    df = df.copy()
    df.loc[avant, ["open", "high", "low", "close"]] *= k
    return df

def lire(nom):
    df = pd.read_csv(os.path.join(neurones.PRIX, nom + ".csv"), index_col="date", parse_dates=True)
    k = df.adj_close / df.close  # dividendes et divisions : ouverture, haut et bas ramenés à la même échelle que la clôture ajustée
    df = df.assign(montant=df.close * df.volume, open=df.open * k, high=df.high * k, low=df.low * k, close=df.adj_close)
    df = df[(df[["open", "high", "low", "close"]] > 0).all(axis=1)]
    return raccorder(df, RUPTURES[nom]) if nom in RUPTURES else df

def criteres(df, indice):
    """Les 12 critères de chaque séance, avec le seul passé. « df » vient de lire() ; « indice » : clôtures du CAC 40."""
    c = df.close
    ret = c.pct_change()
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    veille = c.shift()
    amplitude = pd.concat([df.high - df.low, (df.high - veille).abs(), (df.low - veille).abs()], axis=1).max(axis=1)
    i = indice.reindex(c.index).ffill()
    f = pd.DataFrame({"r5": c.pct_change(5), "r20": c.pct_change(20), "r60": c.pct_change(60), "rsi": neurones.rsi(c) / 100,
                      "ecart50": c / c.rolling(50).mean() - 1, "ecart200": c / c.rolling(200).mean() - 1,
                      "macd": (macd - macd.ewm(span=9, adjust=False).mean()) / c, "vol20": ret.rolling(20).std(),
                      "atr": amplitude.rolling(14).mean() / c, "volume_rel": df.volume / df.volume.rolling(20).mean(),
                      "haut250": c / c.rolling(250).max() - 1, "force_rel": c.pct_change(20) - i.pct_change(20)})
    return f.replace([np.inf, -np.inf], np.nan)

def univers():
    """Les actions de Paris les plus échangées la première année de l'historique (choix connu avant les années de test).
    shortcut: la liste des valeurs est celle d'aujourd'hui, les sociétés radiées manquent ; à corriger avec une source qui les garde."""
    montants = {}
    for f in os.listdir(neurones.PRIX):
        if not f.endswith(".PA.csv"): continue
        df = lire(f[:-4])
        debut = df[df.index < df.index.min() + pd.DateOffset(years=1)] if len(df) else df
        if len(df) > 1000 and len(debut): montants[f[:-4]] = debut.montant.median()
    return sorted(montants, key=montants.get, reverse=True)[:N_ACTIONS]

def jeu():
    indice = lire("FCHI").close
    lignes = []
    for t in univers():
        df = lire(t)
        f = criteres(df, indice)
        achat = df.open.shift(-1)  # achat à l'ouverture du lendemain du signal
        f["fwd"] = df.close.shift(-HOR) / achat - 1
        f["fin"] = df.index.to_series().shift(-HOR)
        f["jour"] = df.open.shift(-2) / achat - 1  # gain d'ouverture à ouverture d'une position décidée ce soir
        f["mm200"] = (f.ecart200 > 0).astype(float)
        f["t"] = t
        lignes.append(f.dropna(subset=CRITERES))
    return pd.concat(lignes).sort_index()

def apprendre(app):
    sc = StandardScaler().fit(app[CRITERES].values)
    x, y = sc.transform(app[CRITERES].values), (app.fwd > FRAIS).astype(int)
    return sc, [MLPClassifier(hidden_layer_sizes=(8,), alpha=1e-2, batch_size=512, max_iter=60, random_state=g).fit(x, y) for g in range(N_RESEAUX)]

def proba(modele, x):
    sc, reseaux = modele
    z = sc.transform(np.asarray(x, dtype=float))
    return np.mean([r.predict_proba(z)[:, 1] for r in reseaux], axis=0)

def positions(p):
    """Acheter au-dessus de ACHAT, vendre au-dessous de VENTE, sinon garder l'état de la veille."""
    return pd.Series(np.where(p > ACHAT, 1.0, np.where(p < VENTE, 0.0, np.nan)), index=p.index).ffill().fillna(0.0)

def bilan(test, colonne):
    """Portefeuille à parts égales ; la part d'une action non détenue reste en liquide. Frais : la moitié à l'achat, la moitié à la vente."""
    pos = test.pivot_table(index=test.index, columns="t", values=colonne)
    gains = test.pivot_table(index=test.index, columns="t", values="jour")
    pos = pos.where(gains.notna()).ffill().fillna(0.0)
    mouvements = pos.diff().abs()
    mouvements.iloc[0] = pos.iloc[0]
    r = (pos * gains.fillna(0.0) - mouvements * FRAIS / 2).mean(axis=1)
    v = (1 + r).cumprod()
    return {"rendement": round(float(v.iloc[-1] - 1), 4), "perte_max": round(float((v / v.cummax().clip(lower=1) - 1).min()), 4),
            "investi": round(float(pos.values.mean()), 2)}

def evaluer(x, annees):
    """Chaque mois des années de test : apprentissage sur les seuls résultats déjà connus au premier jour du mois."""
    test = x[x.index.year.isin(annees)].dropna(subset=["jour"])
    morceaux = []
    for mois, bloc in test.groupby(test.index.to_period("M")):
        app = x[x.fin < mois.start_time]
        morceaux.append(bloc.assign(p=proba(apprendre(app), bloc[CRITERES])))
    test = pd.concat(morceaux)
    test["reseau"] = test.groupby("t").p.transform(positions)
    test["garder"] = 1.0
    par_annee = {str(a): {n: bilan(test[test.index.year == a], n) for n in ("reseau", "mm200", "garder")} for a in annees}
    note = test.dropna(subset=["fwd"])
    return par_annee, float(roc_auc_score(note.fwd > FRAIS, note.p))

def reussi(par_annee):
    """Critère de décision du projet : mieux que « acheter et garder », avec une perte maximale plus faible, chaque année de test (trois au moins)."""
    return len(par_annee) >= 3 and all(a["reseau"]["rendement"] > a["garder"]["rendement"] and a["reseau"]["perte_max"] > a["garder"]["perte_max"] for a in par_annee.values())

def dernieres(noms, indice, fin):
    """La dernière séance de chaque valeur de « noms » ; une valeur à l'historique trop court ou ancien est laissée de côté."""
    lignes = []
    for t in noms:
        f = criteres(lire(t), indice).dropna()
        if len(f) and f.index[-1] >= fin - pd.Timedelta(days=15): lignes.append(f.iloc[-1:].assign(t=t))
    return pd.concat(lignes)

def signaux(x, jour=None):
    """Signal du jour ; « pèse » : de combien la probabilité change quand le critère est remis à sa moyenne."""
    modele = apprendre(x.dropna(subset=["fwd"]))
    if jour is None: jour = x[x.index == x.index.max()]
    base = proba(modele, jour[CRITERES])
    effets = {}
    for c in CRITERES:
        neutre = jour[CRITERES].copy()
        neutre[c] = modele[0].mean_[CRITERES.index(c)]
        effets[c] = base - proba(modele, neutre)
    e = pd.DataFrame(effets)
    return str(x.index.max().date()), {t: {"p": round(float(p), 3), "seance": str(jour.index[i].date()), "signal": "acheter" if p > ACHAT else "vendre" if p < VENTE else "attendre",
                                           "pèse": {c: round(float(e[c].iloc[i]), 3) for c in e.iloc[i].abs().nlargest(3).index}}
                                       for i, (t, p) in enumerate(zip(jour.t, base))}

if __name__ == "__main__":
    t0 = time.time()
    warnings.filterwarnings("ignore", category=ConvergenceWarning)  # 60 passes voulues : arrêt tôt contre le sur-apprentissage
    x = jeu()
    fin = x.index.max().year
    par_annee, auc = evaluer(x, list(range(x.index.year.min() + 2, fin + 1)))
    tout = None
    if "--tout" in sys.argv:  # toutes les actions d'Euronext (« VALEUR.PLACE.csv »), pas seulement les 40 de l'apprentissage
        noms = sorted(f[:-4] for f in os.listdir(neurones.PRIX) if f.endswith(".csv") and "." in f[:-4])
        tout = dernieres(noms, lire("FCHI").close, x.index.max())
    date, jour = signaux(x, tout)
    essai = {"date": time.strftime("%Y-%m-%d"), "horizon": HOR, "frais": FRAIS, "seuils": [ACHAT, VENTE], "actions": int(x.t.nunique()), "prix": neurones.PRIX, "debut": str(x.index.min().date()),
             "auc": round(auc, 4), "annees": par_annee, "reussi": reussi(par_annee)}
    sortie = os.environ.get("NEO_SORTIE", "neo.json")
    with open(os.path.join(os.path.dirname(sortie), "neo_essais.jsonl"), "a") as f: f.write(json.dumps(essai) + "\n")  # tous les essais gardés
    json.dump({**essai, "seance": date, "signaux": jour}, open(sortie, "w"), ensure_ascii=False, indent=1)
    print(json.dumps(essai, indent=1), f"\nséance {date} :", pd.Series([s["signal"] for s in jour.values()]).value_counts().to_dict(), f"| {time.time() - t0:.0f} s")
