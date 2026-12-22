"""Poids appris tirage après tirage sur tout l'historique (depuis 1976).

Chaque numéro reçoit un score = somme pondérée de 4 indices calculés sur le seul
passé. Après chaque tirage, les poids sont corrigés selon ce qui est sorti
(régression logistique en ligne). Aucun tirage n'est vu avant d'être prédit.
"""

from __future__ import annotations

from collections import deque
from math import comb, log, sqrt

import numpy as np

INDICES = ["fréquence totale", "100 derniers tirages", "20 derniers tirages", "retard"]
PAS = 0.002  # fixé d'avance : en essayer plusieurs reviendrait à tricher


class Modele:
    def __init__(self, n: int, k: int):
        self.n, self.k = n, k
        self.base = log(k / (n - k))
        self.poids = np.zeros(len(INDICES))
        self.total = np.zeros(n)
        self.vus = 0
        self.fenetres = [(deque(), np.zeros(n), taille) for taille in (100, 20)]
        self.retard = np.zeros(n)

    def indices(self) -> np.ndarray:
        x = np.stack([self.total] + [f[1] for f in self.fenetres] + [self.retard], axis=1)
        ecart = x.std(axis=0)
        return (x - x.mean(axis=0)) / np.where(ecart > 0, ecart, 1)

    def scores(self, x: np.ndarray) -> np.ndarray:
        return x @ self.poids

    def corriger(self, x: np.ndarray, y: np.ndarray) -> None:
        p = 1 / (1 + np.exp(-(self.base + self.scores(x))))
        self.poids += PAS * (x.T @ (y - p))

    def resume(self) -> dict:
        return dict(zip(INDICES, self.poids.round(4).tolist()))

    def choisir(self) -> list[int]:
        scores = self.scores(self.indices())
        # tri stable : à score égal, le plus petit numéro
        return sorted(int(i) + 1 for i in np.argsort(-scores, kind="stable")[:self.k])

    def apprendre(self, sortis: list[int]) -> None:
        y = np.zeros(self.n)
        y[[s - 1 for s in sortis]] = 1
        if self.vus:
            self.corriger(self.indices(), y)
        self.vus += 1
        self.total += y
        self.retard = np.where(y > 0, 0, self.retard + 1)
        for file, compte, taille in self.fenetres:
            file.append(y)
            compte += y
            if len(file) > taille:
                compte -= file.popleft()


def entrainer(lignes: list[dict], modele: type = Modele) -> dict:
    """Parcourt tout l'historique une fois.

    Renvoie, pour chaque année, la grille et les poids connus au 1er janvier,
    ainsi que la mesure tirage par tirage sur les tirages principaux depuis 2009.
    """
    boules, chance = modele(49, 5), modele(10, 1)
    instantanes, trouves, mesures = {}, 0, 0

    def instantane() -> dict:
        return {"boules": boules.choisir(), "chance": chance.choisir()[0],
                "poids": boules.resume()}

    for t in sorted(lignes, key=lambda t: (t["date"], int(t["tirage"]))):
        annee = int(t["date"][:4])
        if annee not in instantanes:
            instantanes[annee] = instantane()
        sortis = [int(t[f"boule_{i}"]) for i in range(1, 7) if t[f"boule_{i}"]]
        if annee >= 2009 and t["tirage"] == "1" and t["numero_chance"]:
            trouves += len(set(boules.choisir()) & set(sortis))
            mesures += 1
        boules.apprendre(sortis)
        if t["numero_chance"]:
            chance.apprendre([int(t["numero_chance"])])
    instantanes[max(instantanes) + 1] = instantane()

    moyenne_hasard = 25 / 49
    variance = sum(k * k * comb(5, k) * comb(44, 5 - k) / comb(49, 5) for k in range(6)) - moyenne_hasard ** 2
    moyenne = trouves / mesures
    return {
        "instantanes": instantanes,
        "structure": boules.structure() if hasattr(boules, "structure") else None,
        "par_tirage": {"tirages": mesures, "bons_par_tirage": moyenne, "hasard": moyenne_hasard,
                       "ecarts_types": (moyenne - moyenne_hasard) / sqrt(variance / mesures)},
    }
