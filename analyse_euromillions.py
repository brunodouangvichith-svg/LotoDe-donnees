"""Même analyse que pour le Loto, appliquée à l'Euromillions (5 numéros sur 50 + 2 étoiles).

1. Fréquences des numéros et des étoiles, avec un test d'uniformité (khi-deux).
2. Apprentissage année par année : quelle stratégie jouer en N+1 d'après les années <= N ?
   Chaque grille n'utilise que les tirages antérieurs à l'année jouée.
3. Poids appris et réseau de neurones (poids.py, reseau.py), tirage après tirage.

Les tirages sont indépendants : rien ici ne prédit le prochain tirage.
"""

from __future__ import annotations

import csv
import json
import random
from collections import Counter
from math import comb, exp, sqrt
from pathlib import Path

import numpy as np

from poids import Modele
from reseau import Reseau

RACINE = Path(__file__).parent
CSV = RACINE / "historique_site" / "tirages_euromillions.csv"
SORTIE = RACINE / "resultats_euromillions"
VITESSE = 10          # comme pour le Loto : poids de chaque année dans l'apprentissage
PREMIERE_MESURE = 2009  # comme pour le Loto : mesure tirage par tirage depuis 2009
ETOILES_12 = "2016-09-27"  # les étoiles vont de 1 à 12 depuis cette date
ETOILES_11 = "2011-05-10"  # de 1 à 11 entre cette date et la précédente, 1 à 9 avant


def etoiles_max(date: str) -> int:
    return 12 if date >= ETOILES_12 else 11 if date >= ETOILES_11 else 9


def gagne(bons: int, etoiles: int) -> bool:
    """Un rang du règlement (13 rangs) : au moins 2 numéros, ou 1 numéro + 2 étoiles."""
    return bons >= 2 or (bons == 1 and etoiles == 2)


def proba_gain(maxi_etoiles: int = 12) -> float:
    total = comb(50, 5) * comb(maxi_etoiles, 2)
    return sum(comb(5, b) * comb(45, 5 - b) * comb(2, s) * comb(maxi_etoiles - 2, 2 - s)
               for b in range(6) for s in range(3) if gagne(b, s)) / total


CHANCE_SUCCES = proba_gain()


def lire() -> list[dict]:
    with CSV.open(encoding="utf-8-sig", newline="") as f:
        lignes = list(csv.DictReader(f, delimiter=";"))
    return sorted(lignes, key=lambda t: t["date"])


def boules(t: dict) -> list[int]:
    return [int(t[f"boule_{i}"]) for i in range(1, 6)]


def etoiles(t: dict) -> list[int]:
    return [int(t["etoile_1"]), int(t["etoile_2"])]


# ---------------------------------------------------------------- fréquences

def khi2(comptes: list[int]) -> tuple[float, float]:
    """Statistique du khi-deux contre l'uniformité, et sa p-valeur si scipy est là."""
    attendu = sum(comptes) / len(comptes)
    stat = sum((c - attendu) ** 2 / attendu for c in comptes)
    return stat, gamma_sup(len(comptes) - 1, stat)


def gamma_sup(ddl: int, stat: float) -> float:
    """P(khi-deux à ddl degrés >= stat) : gamma incomplète régularisée (Numerical Recipes)."""
    from math import lgamma, log
    a, x = ddl / 2, stat / 2
    if x < a + 1:  # série pour P(a, x), puis 1 - P
        terme = somme = 1 / a
        for n in range(1, 500):
            terme *= x / (a + n)
            somme += terme
        return 1 - somme * exp(-x + a * log(x) - lgamma(a))
    b, c, d = x + 1 - a, 1e300, 1 / (x + 1 - a)  # fraction continue pour Q(a, x)
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = 1 / (an * d + b)
        c = b + an / c
        h *= d * c
    return h * exp(-x + a * log(x) - lgamma(a))


def frequences(tirages: list[dict]) -> dict:
    ln = [t for t in tirages if t["date"] >= ETOILES_12]
    cb = Counter(n for t in tirages for n in boules(t))
    ce = Counter(n for t in ln for n in etoiles(t))
    table_b = [{"numero": n, "apparitions": cb[n], "pourcentage": 100 * cb[n] / (5 * len(tirages))}
               for n in range(1, 51)]
    table_e = [{"numero": n, "apparitions": ce[n], "pourcentage": 100 * ce[n] / (2 * len(ln))}
               for n in range(1, 13)]
    return {"boules": table_b, "etoiles": table_e, "tirages_etoiles": len(ln),
            "khi2_boules": khi2([cb[n] for n in range(1, 51)]),
            "khi2_etoiles": khi2([ce[n] for n in range(1, 13)])}


# --------------------------------------------------------------- stratégies

def top(comptes: Counter, rang: range, k: int, haut: bool) -> list[int]:
    ordre = sorted(rang, key=lambda n: (-comptes[n] if haut else comptes[n], n))
    return sorted(ordre[:k])


def frequent(passe: list[dict], annee: int, haut: bool = True, depuis: int = 0):
    ps = [t for t in passe if int(t["date"][:4]) >= depuis]
    cb = Counter(n for t in ps for n in boules(t))
    ce = Counter(n for t in ps for n in etoiles(t))
    return top(cb, range(1, 51), 5, haut), top(ce, range(1, etoiles_max(f"{annee}-06-01") + 1), 2, haut)


def retard(passe: list[dict], annee: int):
    vus_b = {n: i for i, t in enumerate(passe) for n in boules(t)}
    vus_e = {n: i for i, t in enumerate(passe) for n in etoiles(t)}
    domaine = range(1, etoiles_max(f"{annee}-06-01") + 1)
    return (sorted(sorted(range(1, 51), key=lambda n: (vus_b.get(n, -1), n))[:5]),
            sorted(sorted(domaine, key=lambda n: (vus_e.get(n, -1), n))[:2]))


def temoin(passe: list[dict], annee: int):
    """Grille au hasard (reproductible) : sert de point de comparaison."""
    tirage = random.Random(annee)
    return (sorted(tirage.sample(range(1, 51), 5)),
            sorted(tirage.sample(range(1, etoiles_max(f"{annee}-06-01") + 1), 2)))


STRATEGIES = {
    "Fréquences hautes": lambda p, a: frequent(p, a, True),
    "Fréquences basses": lambda p, a: frequent(p, a, False),
    "Récentes (2 ans)": lambda p, a: frequent(p, a, True, a - 2),
    "Retard": retard,
    "Témoin au hasard": temoin,
}


def jouer(grille: tuple[list[int], list[int]], essai: list[dict]) -> int:
    """Nombre de tirages avec un rang gagnant."""
    gb, ge = set(grille[0]), set(grille[1])
    return sum(gagne(len(gb & set(boules(t))), len(ge & set(etoiles(t)))) for t in essai)


# ---------------------------------------------------- poids appris / réseau

def choisir(modele: Modele, k: int, maxi: int) -> list[int]:
    scores = modele.scores(modele.indices())[:maxi]
    return sorted(int(i) + 1 for i in np.argsort(-scores, kind="stable")[:k])


def entrainer(tirages: list[dict], modele: type) -> dict:
    """Parcourt tout l'historique une fois, sans jamais voir un tirage avant de le prédire."""
    b, e = modele(50, 5), modele(12, 2)
    instantanes, trouves, mesures = {}, 0, 0

    def instantane(date: str) -> dict:
        return {"boules": choisir(b, 5, 50), "etoiles": choisir(e, 2, etoiles_max(date)),
                "poids": b.resume()}

    for t in tirages:
        annee = int(t["date"][:4])
        if annee not in instantanes:
            instantanes[annee] = instantane(t["date"])
        if annee >= PREMIERE_MESURE:
            trouves += len(set(choisir(b, 5, 50)) & set(boules(t)))
            mesures += 1
        b.apprendre(boules(t))
        e.apprendre(etoiles(t))
    instantanes[max(instantanes) + 1] = instantane(f"{max(instantanes) + 1}-06-01")

    moyenne_hasard = 25 / 50
    variance = sum(k * k * comb(5, k) * comb(45, 5 - k) / comb(50, 5) for k in range(6)) - moyenne_hasard ** 2
    moyenne = trouves / mesures
    return {
        "instantanes": instantanes,
        "structure": b.structure() if hasattr(b, "structure") else None,
        "par_tirage": {"tirages": mesures, "bons_par_tirage": moyenne, "hasard": moyenne_hasard,
                       "ecarts_types": (moyenne - moyenne_hasard) / sqrt(variance / mesures)},
    }


# ------------------------------------------------------------- apprentissage

def apprendre(tirages: list[dict], appris: dict, neurones: dict) -> dict:
    strategies = {
        **STRATEGIES,
        "Poids appris": lambda p, a: (appris["instantanes"][a]["boules"], appris["instantanes"][a]["etoiles"]),
        "Réseau de neurones": lambda p, a: (neurones["instantanes"][a]["boules"], neurones["instantanes"][a]["etoiles"]),
    }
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
        historique.append({"annee": annee, "tirages": len(essai), "choix": choix,
                           "succes_agent": succes[choix], "succes": succes})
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
        "historique": historique, "poids": poids,
        "poids_appris": {"par_annee": {a: s["poids"] for a, s in appris["instantanes"].items()},
                         "par_tirage": appris["par_tirage"]},
        "reseau": {"par_tirage": neurones["par_tirage"], "grille": neurones["instantanes"][prochaine]},
        "bilan": {"tirages": total_tirages, "succes": total_agent, "taux": taux,
                  "hasard": CHANCE_SUCCES, "ecarts_types": ecart},
        "projection": {"annee": prochaine, "strategie": choix, "boules": grille[0],
                       "etoiles": grille[1], "probabilite_succes": CHANCE_SUCCES},
    }


def main() -> None:
    tirages = lire()
    SORTIE.mkdir(exist_ok=True)

    f = frequences(tirages)
    print(f"{len(tirages)} tirages, du {tirages[0]['date']} au {tirages[-1]['date']}")
    for nom, cle, n in (("Numéros (1-50)", "boules", len(tirages)), ("Étoiles (1-12, depuis 2016-09-27)", "etoiles", f["tirages_etoiles"])):
        table = sorted(f[cle], key=lambda r: (-r["apparitions"], r["numero"]))
        stat, p = f["khi2_" + cle]
        print(f"\n{nom} sur {n} tirages : khi-deux {stat:.1f}, p = {p:.2f} (uniformité rejetée seulement si p < 0,05)")
        print("  plus sortis : " + ", ".join(f"{r['numero']} ({r['apparitions']})" for r in table[:5]))
        print("  moins sortis : " + ", ".join(f"{r['numero']} ({r['apparitions']})" for r in table[-5:][::-1]))
        with (SORTIE / f"frequences_{cle}.csv").open("w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["numero", "apparitions", "pourcentage"], delimiter=";")
            w.writeheader()
            w.writerows(f[cle])

    neurones = entrainer(tirages, Reseau)
    r = apprendre(tirages, entrainer(tirages, Modele), neurones)
    graines = [neurones["par_tirage"]]
    for graine in range(1, 5):
        Reseau.graine = graine
        graines.append(entrainer(tirages, Reseau)["par_tirage"])
    Reseau.graine = 0
    r["reseau"]["graines"] = graines
    r["reseau"]["structure"] = neurones["structure"]
    r["frequences"] = {k: f[k] for k in ("boules", "etoiles")}
    (SORTIE / "apprentissage.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")

    print()
    for a in r["historique"]:
        print(f"{a['annee']} : {a['choix']:<18} {a['succes_agent']:>3}/{a['tirages']} "
              f"= {a['succes_agent'] / a['tirages']:.1%}")
    bl, p = r["bilan"], r["projection"]
    print(f"\nAgent : {bl['taux']:.2%} contre {bl['hasard']:.2%} au hasard "
          f"({bl['ecarts_types']:+.2f} écart-type ; significatif seulement au-delà de 2)")
    for nom in r["poids"]:
        n = sum(a["succes"][nom] for a in r["historique"])
        print(f"  {nom:<18} {n / bl['tirages']:.2%}  poids {r['poids'][nom]:.0%}")
    m = r["poids_appris"]["par_tirage"]
    dernier = r["poids_appris"]["par_annee"][p["annee"]]
    print("\nPoids appris : " + ", ".join(f"{k} {v:+.3f}" for k, v in dernier.items()))
    print(f"Tirage par tirage : {m['bons_par_tirage']:.4f} bon(s) contre {m['hasard']:.4f} au hasard "
          f"({m['ecarts_types']:+.2f} écart-type, {m['tirages']} tirages)")
    n, g = r["reseau"]["par_tirage"], r["reseau"]["grille"]
    print(f"Réseau de neurones : {n['bons_par_tirage']:.4f} bon(s) par tirage ({n['ecarts_types']:+.2f} écart-type) ; "
          f"grille {p['annee']} : {g['boules']} + étoiles {g['etoiles']}")
    print("Autres graines du réseau : " + ", ".join(f"{x['ecarts_types']:+.2f}" for x in graines[1:]) + " écart-type")
    print(f"\nProjection {p['annee']} ({p['strategie']}) : {p['boules']} + étoiles {p['etoiles']}, "
          f"probabilité de gain {p['probabilite_succes']:.1%} par tirage")


if __name__ == "__main__":
    main()
