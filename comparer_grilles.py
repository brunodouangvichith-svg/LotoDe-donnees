"""Compare les grilles de grilles.json avec les tirages postérieurs à leur date."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

RACINE = Path(__file__).parent
GRILLES = RACINE / "grilles.json"
CSV = RACINE / "historique_site" / "tirages_loto.csv"


def resultat(bons: int, chance: bool) -> str:
    """Rang du Loto pour le tirage principal (formule 5 boules + numéro Chance)."""
    rangs = {(5, True): 1, (5, False): 2, (4, True): 3, (4, False): 4,
             (3, True): 5, (3, False): 6, (2, True): 7, (2, False): 8}
    if (bons, chance) in rangs:
        return f"Rang {rangs[bons, chance]}"
    return "Mise remboursée (numéro Chance)" if chance else "Perdu"


def _comparer(grilles: list, tirages: list) -> list:
    comparaisons = []
    for t in tirages:
        sortis = {int(t[f"boule_{i}"]) for i in range(1, 6)}
        principal = t["tirage"] == "1"
        lignes = []
        for g in grilles:
            trouves = sorted(sortis & set(g["boules"]))
            chance = principal and t["numero_chance"] == str(g["chance"])
            lignes.append({
                "cle": g["cle"], "trouves": trouves, "chance": chance,
                # Le 2e tirage a ses propres gains (option payante) : pas de rang ici.
                "resultat": resultat(len(trouves), chance) if principal else "",
            })
        comparaisons.append({
            "date": t["date"], "tirage": int(t["tirage"]), "boules": sorted(sortis),
            "numero_chance": t["numero_chance"], "grilles": lignes,
        })
    return comparaisons


def comparer(depuis: str | None = None) -> dict:
    config = json.loads(GRILLES.read_text(encoding="utf-8"))
    depuis = depuis or config["depuis"]
    with CSV.open(encoding="utf-8-sig", newline="") as f:
        tous = list(csv.DictReader(f, delimiter=";"))
    tri = lambda ts: sorted(ts, key=lambda t: (t["date"], -int(t["tirage"])), reverse=True)

    # Anciens jeux de grilles, gardés avec leurs résultats (depuis < date <= jusqua).
    historique = [{
        "depuis": h["depuis"], "jusqua": h["jusqua"], "grilles": h["grilles"],
        "comparaisons": _comparer(h["grilles"], tri(t for t in tous if h["depuis"] < t["date"] <= h["jusqua"])),
    } for h in config.get("historique", [])]
    historique.sort(key=lambda h: h["jusqua"], reverse=True)

    return {"depuis": depuis, "grilles": config["grilles"], "historique": historique,
            "comparaisons": _comparer(config["grilles"], tri(t for t in tous if t["date"] > depuis))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--depuis", help="Compare les tirages après cette date (AAAA-MM-JJ)")
    r = comparer(parser.parse_args().depuis)
    if not r["comparaisons"]:
        print(f"Aucun tirage après le {r['depuis']} : en attente du prochain.")
    for c in r["comparaisons"]:
        chance = f" + Chance {c['numero_chance']}" if c["numero_chance"] else " (2e tirage)"
        print(f"\n{c['date']} : {c['boules']}{chance}")
        for g in c["grilles"]:
            detail = f"{len(g['trouves'])} bon(s) {g['trouves']}" + (" + Chance" if g["chance"] else "")
            print(f"  Grille {g['cle']} : {detail} {g['resultat']}".rstrip())
