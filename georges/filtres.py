"""Filtres de signal : consensus de deux analyses, puis filtre Monte Carlo."""
import numpy as np

SEUIL_MC, MULT_BARRIERES, JOURS, N = 0.60, 0.5, 5, 500  # points de départ du guide, à valider par backtest

def avis_regles(prix, sma50, rsi):
    """Deuxième analyse, règles fixes : tendance confirmée par le RSI."""
    if prix > sma50 and rsi < 70: return "achat"
    if prix < sma50 and rsi > 30: return "vente"
    return "neutre"

def consensus(avis_a, avis_b):
    return avis_a if avis_a == avis_b else None  # désaccord : pas de signal

def vol_parkinson(haut, bas, fenetre=20):
    x = np.log(np.asarray(haut)[-fenetre:] / np.asarray(bas)[-fenetre:]) ** 2
    return float(np.sqrt(x.sum() / (4 * len(x) * np.log(2))))

def proba_monte_carlo(prix, vol_jour, direction, mu_jour=0.0, jours=JOURS, n=N, mult=MULT_BARRIERES):
    """Probabilité d'atteindre l'objectif avant le stop. Barrières symétriques à ±mult·σ sur l'horizon.
    direction : +1 (long) ou -1 (short) ; graine fixe, donc résultat reproductible."""
    pas = jours * 24
    ecart = mult * vol_jour * np.sqrt(jours)
    objectif, stop = prix * (1 + direction * ecart), prix * (1 - direction * ecart)
    rng = np.random.default_rng(0)
    chemins = prix * np.cumprod(1 + mu_jour / 24 + rng.normal(0, vol_jour, (n, pas)) / np.sqrt(24), axis=1)
    haut, bas = (chemins >= objectif, chemins <= stop) if direction > 0 else (chemins <= objectif, chemins >= stop)
    t_obj = np.where(haut.any(1), haut.argmax(1), pas)  # premier instant, pas = jamais
    t_stop = np.where(bas.any(1), bas.argmax(1), pas)
    return float(((t_obj < pas) & (t_obj < t_stop)).mean())

def taille_kelly(p, b, fraction=0.25, plafond=0.05):
    """Part du capital papier : quart de Kelly, plafonnée à 5 %, sans levier. b = gain moyen / perte moyenne."""
    return max(0.0, min((p * b - (1 - p)) / b * fraction, plafond))

if __name__ == "__main__":
    assert consensus("achat", "achat") == "achat" and consensus("achat", "vente") is None
    assert avis_regles(110, 100, 55) == "achat" and avis_regles(110, 100, 75) == "neutre" and avis_regles(90, 100, 50) == "vente"
    p0 = proba_monte_carlo(100, 0.02, 1)
    assert 0.35 < p0 < 0.65 and p0 == proba_monte_carlo(100, 0.02, 1)          # sans dérive ~50 %, reproductible
    assert proba_monte_carlo(100, 0.02, 1, mu_jour=0.01) > p0 + 0.2             # dérive haussière : long plus probable
    assert proba_monte_carlo(100, 0.02, -1, mu_jour=0.01) < p0 - 0.2            # ... et short moins probable
    assert taille_kelly(0.5, 1) == 0 and taille_kelly(0.4, 1) == 0     # pas d'avantage : taille nulle
    assert abs(taille_kelly(0.55, 1) - 0.025) < 1e-9 and taille_kelly(0.9, 1) == 0.05  # quart de Kelly, puis plafond
    print("ok", round(p0, 3))
