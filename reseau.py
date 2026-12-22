"""Petit réseau de neurones (numpy) : 4 indices par numéro -> 8 neurones -> 1 score.

Il apprend tirage après tirage, comme poids.py, sans jamais voir un tirage avant
de l'avoir prédit. Réglages fixés d'avance.
"""

from __future__ import annotations

import numpy as np

from poids import INDICES, PAS, Modele

NEURONES = 8


class Reseau(Modele):
    graine = 0

    def __init__(self, n: int, k: int):
        super().__init__(n, k)
        hasard = np.random.default_rng(self.graine)
        self.w = hasard.normal(0, 0.1, (len(INDICES), NEURONES))
        self.b = np.zeros(NEURONES)
        self.v = hasard.normal(0, 0.1, NEURONES)
        self.c = 0.0

    def scores(self, x: np.ndarray) -> np.ndarray:
        return np.tanh(x @ self.w + self.b) @ self.v + self.c

    def corriger(self, x: np.ndarray, y: np.ndarray) -> None:
        h = np.tanh(x @ self.w + self.b)
        erreur = y - 1 / (1 + np.exp(-(self.base + h @ self.v + self.c)))
        # rétropropagation, calculée avant de modifier la couche de sortie
        retour = np.outer(erreur, self.v) * (1 - h ** 2)
        self.v += PAS * (h.T @ erreur)
        self.c += PAS * erreur.sum()
        self.w += PAS * (x.T @ retour)
        self.b += PAS * retour.sum(axis=0)

    def structure(self) -> dict:
        """Poids du réseau et ses estimations actuelles, pour l'affichage."""
        estimations = 1 / (1 + np.exp(-(self.base + self.scores(self.indices()))))
        return {"indices": INDICES, "entrees": self.w.round(3).tolist(),
                "sorties": self.v.round(3).tolist(),
                "estimations": (100 * estimations).round(2).tolist()}

    def resume(self) -> dict:
        return {}  # les poids d'un réseau ne se lisent pas un par un
