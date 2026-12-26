"""Collecte l'historique des tirages du Loto depuis tirage-euromillions.net.

Source à citer en cas de réutilisation :
https://www.tirage-euromillions.net/loto/annee/

Seules les pages HTML annuelles sont lues : les liens d'export CSV/XLSX du site
sont interdits aux robots par son robots.txt.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import re
import sys
import time
import urllib.request
from pathlib import Path

BASE = "https://www.tirage-euromillions.net/loto/annee/"
USER_AGENT = "collecte-loto/1.0"
COLONNES = [
    "date", "tirage", "evenement",
    "boule_1", "boule_2", "boule_3", "boule_4", "boule_5", "boule_6",
    "numero_chance", "complementaire", "jackpot", "gagnants", "source",
]

BLOC = re.compile(r"<li\s+class=\"yr(?:\s[^\"]*)?\"(?P<attrs>[^>]*)>(?P<corps>.*?)</li>", re.S)
BOULE = re.compile(r'aria-label="numéro (?P<type>Chance |complémentaire )?(?P<n>\d+)"')


def telecharger(url: str, essais: int = 3) -> str:
    for essai in range(1, essais + 1):
        try:
            requete = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(requete, timeout=30) as reponse:
                return reponse.read().decode("utf-8")
        except OSError:
            if essai == essais:
                raise
            time.sleep(5 * essai)
    raise AssertionError("inatteignable")


def texte(fragment: str) -> str:
    sans_balises = re.sub(r"<[^>]+>", " ", fragment)
    return " ".join(html.unescape(sans_balises).split())


def champ(corps: str, classe: str, suivante: str) -> str:
    m = re.search(rf'class="{classe}">(.*?)<span class="{suivante}"', corps, re.S)
    return texte(m.group(1)) if m else ""


MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
        "août", "septembre", "octobre", "novembre", "décembre"]


def date_du_bloc(attrs: str, corps: str) -> str:
    """Date ISO : attribut id, sinon titre du lien (l'id manque sur certains blocs)."""
    m = re.search(r'id="d-(\d{4}-\d{2}-\d{2})', attrs)
    if m:
        return m[1]
    m = re.search(r'title="Résultat [^"]*?(\d{1,2})(?:er)? (\w+) (\d{4})"', corps)
    if m and m[2] in MOIS:
        return f"{m[3]}-{MOIS.index(m[2]) + 1:02d}-{int(m[1]):02d}"
    return ""


def analyser_page(page: str, annee: int) -> list[dict]:
    lignes: list[dict] = []
    blocs = list(BLOC.finditer(page))
    attendus = len(re.findall(r"<li\s+class=\"yr[\s\"]", page))
    if not blocs or len(blocs) != attendus:
        raise ValueError(f"{annee} : {len(blocs)} blocs lus sur {attendus}, page modifiée ?")

    for bloc in blocs:
        attrs, corps = bloc["attrs"], bloc["corps"]
        date = date_du_bloc(attrs, corps)
        lien = re.search(r'class="y-a" href="([^"]+)"', corps)
        if not date or int(date[:4]) != annee:
            raise ValueError(f"{annee} : date absente ou hors année : {attrs!r}")
        evenement = re.search(r'data-e="([^"]*)"', attrs)

        # Le 2e tirage, quand il existe, est dans un sous-bloc class="y-2".
        for rang, partie in enumerate(corps.split('class="y-2"'), start=1):
            boules, chance, complementaire = [], "", ""
            for b in BOULE.finditer(partie):
                if b["type"] == "Chance ":
                    chance = int(b["n"])
                elif b["type"]:
                    complementaire = int(b["n"])
                else:
                    boules.append(int(b["n"]))
            # Jour de tirage : la page annonce le tirage avant que les boules soient publiées.
            if not boules and date >= (dt.date.today() - dt.timedelta(days=1)).isoformat():
                break
            if len(boules) not in (5, 6) or len(set(boules)) != len(boules) \
                    or not all(1 <= n <= 49 for n in boules):
                raise ValueError(f"{date} tirage {rang} : boules invalides {boules}")
            lignes.append({
                "date": date,
                "tirage": rang,
                "evenement": evenement[1] if evenement else "",
                **{f"boule_{i}": n for i, n in enumerate(boules, start=1)},
                "numero_chance": chance,
                "complementaire": complementaire,
                "jackpot": champ(corps, "y-j", "y-w") if rang == 1 else "",
                "gagnants": champ(corps, "y-w", "y-c") if rang == 1 else "",
                "source": lien[1] if lien else f"{BASE}tirages-{annee}/",
            })
    return lignes


def collecter(sortie: Path, tout: bool = False, pause: float = 1.5) -> int:
    existantes: list[dict] = []
    if sortie.exists() and not tout:
        with sortie.open(encoding="utf-8-sig", newline="") as f:
            existantes = list(csv.DictReader(f, delimiter=";"))

    index = telecharger(BASE)
    annees = sorted({int(a) for a in re.findall(r"/loto/annee/tirages-(\d{4})/", index)})
    if not annees:
        raise ValueError("Aucune année trouvée sur la page d'index.")
    deja = {int(ligne["date"][:4]) for ligne in existantes}
    # On relit toujours la dernière année connue, qui peut être incomplète.
    a_lire = [a for a in annees if a not in deja or a >= max(deja)]

    nouvelles: list[dict] = []
    for annee in a_lire:
        time.sleep(pause)
        lignes = analyser_page(telecharger(f"{BASE}tirages-{annee}/"), annee)
        print(f"{annee} : {len(lignes)} tirages")
        nouvelles += lignes

    def cle(l: dict) -> tuple:
        return str(l["date"]), str(l["tirage"]), l["evenement"], l["source"]

    fusion = {cle(l): l for l in existantes}
    avant = len(fusion)
    if len({cle(l) for l in nouvelles}) != len(nouvelles):
        raise ValueError("Deux tirages distincts ont la même clé : rien n'a été écrit.")
    for l in nouvelles:
        fusion[cle(l)] = l

    sortie.parent.mkdir(parents=True, exist_ok=True)
    temporaire = sortie.with_suffix(".tmp")
    with temporaire.open("w", encoding="utf-8-sig", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES, delimiter=";", restval="", lineterminator="\n")
        ecrivain.writeheader()
        ecrivain.writerows(sorted(fusion.values(), key=lambda l: (l["date"], int(l["tirage"]))))
    temporaire.replace(sortie)

    dates = [str(l["date"]) for l in fusion.values()]
    print(f"\n{len(fusion)} tirages ({len(fusion) - avant} nouveaux), "
          f"du {min(dates)} au {max(dates)} -> {sortie}")
    print(f"Collecte du {dt.date.today()} - source : {BASE}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sortie", type=Path,
                        default=Path(__file__).parent / "historique_site" / "tirages_loto.csv")
    parser.add_argument("--tout", action="store_true", help="Relit toutes les années")
    args = parser.parse_args()
    sys.exit(collecter(args.sortie, tout=args.tout))
