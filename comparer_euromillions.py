"""Compare les grilles de grilles_euromillions.json avec les tirages Euromillions postérieurs à leur date."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import analyse_euromillions as em

GRILLES = Path(__file__).parent / "grilles_euromillions.json"

# Rangs du règlement (bons numéros, bonnes étoiles) -> rang
RANGS = {(5, 2): 1, (5, 1): 2, (5, 0): 3, (4, 2): 4, (4, 1): 5, (3, 2): 6, (4, 0): 7,
         (2, 2): 8, (3, 1): 9, (3, 0): 10, (1, 2): 11, (2, 1): 12, (2, 0): 13}


def resultat(bons: int, etoiles: int) -> str:
    return f"Rang {RANGS[bons, etoiles]}" if (bons, etoiles) in RANGS else "Perdu"


def _comparer(grilles: list, tirages: list) -> list:
    sortie = []
    for t in tirages:
        nb, ne = set(em.boules(t)), set(em.etoiles(t))
        lignes = []
        for g in grilles:
            trouves, etoiles = sorted(nb & set(g["boules"])), sorted(ne & set(g["etoiles"]))
            lignes.append({"cle": g["cle"], "trouves": trouves, "etoiles": etoiles,
                           "resultat": resultat(len(trouves), len(etoiles))})
        sortie.append({"date": t["date"], "boules": sorted(nb), "etoiles": sorted(ne),
                       "gagnants": t["gagnants"], "grilles": lignes})
    return sortie


def comparer(depuis: str | None = None) -> dict:
    config = json.loads(GRILLES.read_text(encoding="utf-8"))
    depuis = depuis or config["depuis"]
    tous = em.lire()
    recents = lambda ts: sorted(ts, key=lambda t: t["date"], reverse=True)
    historique = [{
        "depuis": h["depuis"], "jusqua": h["jusqua"], "grilles": h["grilles"],
        "comparaisons": _comparer(h["grilles"], recents(t for t in tous if h["depuis"] < t["date"] <= h["jusqua"])),
    } for h in config.get("historique", [])]
    historique.sort(key=lambda h: h["jusqua"], reverse=True)
    return {"depuis": depuis, "grilles": config["grilles"], "historique": historique,
            "comparaisons": _comparer(config["grilles"], recents(t for t in tous if t["date"] > depuis))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--depuis", help="Compare les tirages après cette date (AAAA-MM-JJ)")
    r = comparer(parser.parse_args().depuis)
    if not r["comparaisons"]:
        print(f"Aucun tirage après le {r['depuis']} : en attente du prochain.")
    for c in r["comparaisons"]:
        print(f"\n{c['date']} : {c['boules']} + étoiles {c['etoiles']}")
        for g in c["grilles"]:
            print(f"  Grille {g['cle']} : {len(g['trouves'])} numéro(s) {g['trouves']}, "
                  f"{len(g['etoiles'])} étoile(s) {g['resultat']}")
