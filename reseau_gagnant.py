"""Probabilité d'au moins un gagnant du jackpot, estimée par un petit réseau de neurones.

Entrées : cagnotte, tirages depuis le dernier gain, année, saison, tirage spécial, jour de la semaine.
Sur les tirages depuis 2023 (réseau entraîné avant), il ne fait pas mesurablement mieux que les
trois tranches de cagnotte. Il ne dit rien des numéros ni des chances d'une grille.
"""
import numpy as np
import pandas as pd

REGLAGES = {"loto": (2, 0.1), "euromillions": (8, 0.03)}  # neurones, pénalité (choisis sur 2021-2022)


def _entrees(dates: pd.Series, cagnotte, serie, special) -> np.ndarray:
    j, mois = np.log(np.asarray(cagnotte, float)), dates.dt.month.to_numpy() / 12 * 2 * np.pi
    jours = (dates.dt.dayofweek.to_numpy()[:, None] == np.arange(7)).astype(float)
    return np.column_stack([j, j ** 2, np.asarray(serie) / 10, (dates.dt.year.to_numpy() - 2018) / 5,
                            np.sin(mois), np.cos(mois), np.asarray(special, float), jours])


def _apprendre(X, y, Xt, neurones, l2, graines=10, pas=800):
    moyenne, ecart = X.mean(0), X.std(0) + 1e-9
    X, Xt = (X - moyenne) / ecart, (Xt - moyenne) / ecart
    depart, sortie = np.log(y.mean() / (1 - y.mean())), 0
    for g in range(graines):
        r = np.random.default_rng(g)
        W = [r.normal(0, X.shape[1] ** -0.5, (X.shape[1], neurones)), np.zeros(neurones), r.normal(0, .1, neurones), np.array([depart])]
        m, v = [0 * w for w in W], [0 * w for w in W]
        for t in range(1, pas + 1):
            a = np.tanh(X @ W[0] + W[1])
            e = (1 / (1 + np.exp(-(a @ W[2] + W[3]))) - y) / len(y)
            da = np.outer(e, W[2]) * (1 - a * a)
            G = [X.T @ da + l2 * W[0], da.sum(0), a.T @ e + l2 * W[2], np.array([e.sum()])]
            for i in range(4):
                m[i] = .9 * m[i] + .1 * G[i]
                v[i] = .999 * v[i] + .001 * G[i] ** 2
                W[i] = W[i] - .01 * (m[i] / (1 - .9 ** t)) / (np.sqrt(v[i] / (1 - .999 ** t)) + 1e-8)
        sortie = sortie + 1 / (1 + np.exp(-(np.tanh(Xt @ W[0] + W[1]) @ W[2] + W[3])))
    return sortie / graines


def estimer(jeu: str, d: pd.DataFrame, a_venir: list, cagnotte: float) -> float:
    """d : historique trié, avec les colonnes date, J (cagnotte en M€), n (gagnants), evenement."""
    y = (d["n"] > 0).to_numpy(float)
    serie, c = [], 0
    for gain in y:
        serie.append(c)
        c = 0 if gain else c + 1
    X = _entrees(d["date"], d["J"], serie, d["evenement"] != "regular")
    n = len(a_venir)
    Xt = _entrees(pd.Series(pd.to_datetime(a_venir)), [cagnotte] * n, [c + k for k in range(n)], [False] * n)
    return float(1 - np.prod(1 - _apprendre(X, y, Xt, *REGLAGES[jeu])))
