"""Apprentissage année par année : quelle stratégie jouer en N+1 d'après les années <= N ?

Chaque grille n'utilise que les tirages antérieurs à l'année jouée. Après chaque
année, l'agent renforce le poids des stratégies qui ont mieux réussi que le hasard,
puis joue l'année suivante la stratégie au poids le plus fort.
"""

from __future__ import annotations

import csv
import json
import random
from collections import Counter
from math import exp, sqrt
from pathlib import Path

from comparer_grilles import resultat
from poids import entrainer
from reseau import Reseau
from simulation_grilles import CSV, DEBUT_FORMULE, construire_grilles, hasard

MEMOIRE = Path(__file__).parent / "resultats_loto" / "apprentissage.json"
VITESSE = 10  # poids de chaque année dans l'apprentissage
CHANCE_SUCCES = 1 - hasard()[1]["Perdu"]


def boules(t: dict) -> list[int]:
    return [int(t[f"boule_{i}"]) for i in range(1, 6)]


def recentes(passe: list[dict], annee: int) -> tuple[list[int], int]:
    """Les plus sortis sur les deux dernières années seulement."""
    recent = [t for t in passe if int(t["date"][:4]) >= annee - 2]
    return construire_grilles(recent)["A"]


def retard(passe: list[dict], annee: int) -> tuple[list[int], int]:
    """Les numéros absents depuis le plus longtemps."""
    vus = {n: i for i, t in enumerate(passe) for n in boules(t)}
    chances = {int(t["numero_chance"]): i for i, t in enumerate(passe)}
    return (sorted(sorted(range(1, 50), key=lambda n: (vus.get(n, -1), n))[:5]),
            min(range(1, 11), key=lambda n: (chances.get(n, -1), n)))


def temoin(passe: list[dict], annee: int) -> tuple[list[int], int]:
    """Grille au hasard (reproductible) : sert de point de comparaison."""
    tirage = random.Random(annee)
    return sorted(tirage.sample(range(1, 50), 5)), tirage.randint(1, 10)


STRATEGIES = {
    "Fréquences hautes": lambda p, a: construire_grilles(p)["A"],
    "Fréquences basses": lambda p, a: construire_grilles(p)["B"],
    "Équilibrée": lambda p, a: construire_grilles(p)["C"],
    "Récentes (2 ans)": recentes,
    "Retard": retard,
    "Témoin au hasard": temoin,
}


def jouer(grille: tuple[list[int], int], tirages: list[dict]) -> int:
    """Nombre de tirages avec gain ou remboursement."""
    choisis, chance = set(grille[0]), str(grille[1])
    return sum(resultat(len(choisis & set(boules(t))), t["numero_chance"] == chance) != "Perdu"
               for t in tirages)


def apprendre(tirages: list[dict], appris: dict, neurones: dict) -> dict:
    def poids_appris(passe: list[dict], annee: int) -> tuple[list[int], int]:
        s = appris["instantanes"][annee]
        return s["boules"], s["chance"]

    def reseau(passe: list[dict], annee: int) -> tuple[list[int], int]:
        s = neurones["instantanes"][annee]
        return s["boules"], s["chance"]

    strategies = {**STRATEGIES, "Poids appris": poids_appris, "Réseau de neurones": reseau}
    annees = sorted({int(t["date"][:4]) for t in tirages})
    poids = dict.fromkeys(strategies, 1 / len(strategies))
    historique, total_agent, total_tirages = [], 0, 0

    for annee in annees[1:]:
        passe = [t for t in tirages if int(t["date"][:4]) < annee]
        essai = [t for t in tirages if int(t["date"][:4]) == annee]
        choix = max(poids, key=poids.get)  # décidé AVANT de voir l'année jouée
        succes = {nom: jouer(f(passe, annee), essai) for nom, f in strategies.items()}
        total_agent += succes[choix]
        total_tirages += len(essai)
        historique.append({
            "annee": annee, "tirages": len(essai), "choix": choix,
            "succes_agent": succes[choix], "succes": succes,
        })
        for nom in poids:
            poids[nom] *= exp(VITESSE * (succes[nom] / len(essai) - CHANCE_SUCCES))
        somme = sum(poids.values())
        poids = {nom: p / somme for nom, p in poids.items()}

    taux = total_agent / total_tirages
    ecart = (taux - CHANCE_SUCCES) / sqrt(CHANCE_SUCCES * (1 - CHANCE_SUCCES) / total_tirages)
    prochaine = annees[-1] + 1
    choix = max(poids, key=poids.get)
    grille = strategies[choix](tirages, prochaine)
    return {
        "dernier_tirage": tirages[-1]["date"],
        "historique": historique,
        "poids": poids,
        "poids_appris": {"par_annee": {a: s["poids"] for a, s in appris["instantanes"].items()},
                         "par_tirage": appris["par_tirage"]},
        "reseau": {"par_tirage": neurones["par_tirage"],
                   "grille": neurones["instantanes"][prochaine]},
        "bilan": {"tirages": total_tirages, "succes": total_agent, "taux": taux,
                  "hasard": CHANCE_SUCCES, "ecarts_types": ecart},
        "projection": {"annee": prochaine, "strategie": choix, "boules": grille[0],
                       "chance": grille[1], "probabilite_succes": CHANCE_SUCCES},
    }


def main() -> None:
    with CSV.open(encoding="utf-8-sig", newline="") as f:
        complet = list(csv.DictReader(f, delimiter=";"))
    tirages = [t for t in complet if t["date"] >= DEBUT_FORMULE and t["numero_chance"]]
    tirages.sort(key=lambda t: t["date"])
    neurones = entrainer(complet, Reseau)
    r = apprendre(tirages, entrainer(complet), neurones)
    # Autres points de départ : montre ce qui relève du hasard de l'initialisation.
    graines = [neurones["par_tirage"]]
    for graine in range(1, 5):
        Reseau.graine = graine
        graines.append(entrainer(complet, Reseau)["par_tirage"])
    Reseau.graine = 0
    r["reseau"]["graines"] = graines
    r["reseau"]["structure"] = neurones["structure"]
    MEMOIRE.parent.mkdir(exist_ok=True)
    MEMOIRE.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")

    for a in r["historique"]:
        print(f"{a['annee']} : {a['choix']:<18} {a['succes_agent']:>3}/{a['tirages']} "
              f"= {a['succes_agent'] / a['tirages']:.1%}")
    b, p = r["bilan"], r["projection"]
    print(f"\nAgent : {b['taux']:.2%} contre {b['hasard']:.2%} au hasard "
          f"({b['ecarts_types']:+.2f} écart-type ; significatif seulement au-delà de 2)")
    for nom in r["poids"]:
        n = sum(a["succes"][nom] for a in r["historique"])
        print(f"  {nom:<18} {n / b['tirages']:.2%}  poids {r['poids'][nom]:.0%}")
    m = r["poids_appris"]["par_tirage"]
    dernier = r["poids_appris"]["par_annee"][p["annee"]]
    print("\nPoids appris : " + ", ".join(f"{k} {v:+.3f}" for k, v in dernier.items()))
    print(f"Tirage par tirage : {m['bons_par_tirage']:.4f} bon(s) contre {m['hasard']:.4f} au hasard "
          f"({m['ecarts_types']:+.2f} écart-type, {m['tirages']} tirages)")
    n, g = r["reseau"]["par_tirage"], r["reseau"]["grille"]
    print(f"Réseau de neurones : {n['bons_par_tirage']:.4f} bon(s) par tirage ({n['ecarts_types']:+.2f} écart-type) ; "
          f"grille {p['annee']} : {g['boules']} + Chance {g['chance']}")
    print(f"\nProjection {p['annee']} ({p['strategie']}) : {p['boules']} + Chance {p['chance']}, "
          f"probabilité de succès {p['probabilite_succes']:.1%} par tirage")


if __name__ == "__main__":
    main()
