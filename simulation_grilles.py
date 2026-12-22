"""Simulation : grilles tirées de l'historique jusqu'à une année, jouées l'année suivante."""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from math import comb
from pathlib import Path

from comparer_grilles import resultat

CSV = Path(__file__).parent / "historique_site" / "tirages_loto.csv"
DEBUT_FORMULE = "2008-10-06"


def construire_grilles(apprentissage: list[dict]) -> dict[str, tuple[list[int], int]]:
    boules = Counter(int(t[f"boule_{i}"]) for t in apprentissage for i in range(1, 6))
    chances = Counter(int(t["numero_chance"]) for t in apprentissage)
    tri = sorted(range(1, 50), key=lambda n: (-boules[n], n))
    tri_chance = sorted(range(1, 11), key=lambda n: (-chances[n], n))
    moyenne = 5 * len(apprentissage) / 49
    extremes = tri[:2] + tri[-2:]
    milieu = min((n for n in tri if n not in extremes), key=lambda n: (abs(boules[n] - moyenne), n))
    chance_moyenne = min(tri_chance, key=lambda n: abs(chances[n] - len(apprentissage) / 10))
    return {
        "A": (sorted(tri[:5]), tri_chance[0]),
        "B": (sorted(tri[-5:]), tri_chance[-1]),
        # C : 2 plus sortis, 1 le plus proche de la moyenne, 2 moins sortis.
        "C": (sorted(extremes + [milieu]), chance_moyenne),
    }


def hasard() -> tuple[float, dict[str, float]]:
    """Valeurs attendues pour une grille quelconque, par tirage."""
    total = comb(49, 5)
    probas: dict[str, float] = {}
    for k in range(6):
        p = comb(5, k) * comb(44, 5 - k) / total
        for chance, pc in ((True, 0.1), (False, 0.9)):
            cle = resultat(k, chance)
            probas[cle] = probas.get(cle, 0) + p * pc
    return 25 / 49, probas


def simuler(annee: int | None = None) -> dict:
    with CSV.open(encoding="utf-8-sig", newline="") as f:
        # Tirages principaux seulement : le 2e tirage n'a pas de numéro Chance.
        tirages = [t for t in csv.DictReader(f, delimiter=";")
                   if t["date"] >= DEBUT_FORMULE and t["numero_chance"]]
    annee = annee or int(max(t["date"] for t in tirages)[:4])   # par défaut : l'année du dernier tirage
    apprentissage = [t for t in tirages if t["date"] < f"{annee}-01-01"]
    essai = [t for t in tirages if t["date"][:4] == str(annee)]
    if not apprentissage or not essai:
        raise ValueError(f"Pas assez de tirages pour simuler {annee}.")

    moyenne_hasard, probas = hasard()
    grilles = []
    for cle, (boules, chance) in construire_grilles(apprentissage).items():
        bons, chances, rangs, meilleurs = Counter(), 0, Counter(), []
        for t in essai:
            trouves = sorted({int(t[f"boule_{i}"]) for i in range(1, 6)} & set(boules))
            ok = int(t["numero_chance"]) == chance
            bons[len(trouves)] += 1
            chances += ok
            rangs[resultat(len(trouves), ok)] += 1
            meilleurs.append((len(trouves), ok, t["date"], trouves))
        _, ok, date, trouves = max(meilleurs)
        grilles.append({
            "cle": cle, "boules": boules, "chance": chance,
            "moyenne": sum(k * n for k, n in bons.items()) / len(essai),
            "repartition": [bons[k] for k in range(6)],
            "chances": chances,
            "rangs": {nom: n for nom, n in rangs.items() if nom != "Perdu"},
            "gagnants": len(essai) - rangs["Perdu"],
            "meilleur": {"date": date, "trouves": trouves, "chance": ok},
        })
    n = len(essai)
    return {
        "annee": annee,
        "apprentissage": {"tirages": len(apprentissage), "au": apprentissage[-1]["date"]},
        "essai": {"tirages": n, "du": essai[0]["date"], "au": essai[-1]["date"]},
        "grilles": grilles,
        "hasard": {
            "moyenne": moyenne_hasard,
            "repartition": [n * comb(5, k) * comb(44, 5 - k) / comb(49, 5) for k in range(6)],
            "chances": n / 10,
            "gagnants": n * (1 - probas["Perdu"]),
            "rangs": {nom: n * p for nom, p in probas.items() if nom != "Perdu"},
        },
    }


def main(annee: int) -> None:
    try:
        s = simuler(annee)
    except ValueError as e:
        raise SystemExit(str(e))
    hasard_ = s["hasard"]
    print(f"Apprentissage : {s['apprentissage']['tirages']} tirages jusqu'au {s['apprentissage']['au']}")
    print(f"Essai : {s['essai']['tirages']} tirages du {s['essai']['du']} au {s['essai']['au']}")
    for g in s["grilles"]:
        print(f"\nGrille {g['cle']} : {g['boules']} + Chance {g['chance']}")
        print(f"  bons numéros par tirage : {g['moyenne']:.3f} (hasard {hasard_['moyenne']:.3f})")
        print(f"  répartition 0 à 5 bons : {g['repartition']}")
        print(f"  Chance trouvée : {g['chances']} (hasard {hasard_['chances']:.0f})")
        for nom, n in sorted(g["rangs"].items()):
            print(f"  {nom} : {n} (hasard {hasard_['rangs'][nom]:.1f})")
        m = g["meilleur"]
        print(f"  meilleur tirage : {m['date']}, {m['trouves']}{' + Chance' if m['chance'] else ''}")
    print(f"\nHasard : {hasard_['gagnants']:.1f} tirages avec gain ou remboursement par grille.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annee", type=int, help="Année jouée (par défaut : celle du dernier tirage)")
    main(parser.parse_args().annee)
