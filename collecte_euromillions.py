"""Collecte l'historique des tirages de l'Euromillions depuis tirage-euromillions.net.

Source à citer en cas de réutilisation :
https://www.tirage-euromillions.net/euromillions/annees/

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

BASE = "https://www.tirage-euromillions.net/euromillions/annees/"
USER_AGENT = "collecte-euromillions/1.0"
COLONNES = [
    "date", "evenement", "boule_1", "boule_2", "boule_3", "boule_4", "boule_5",
    "etoile_1", "etoile_2", "jackpot", "gagnants", "code_my_million", "source",
]

BLOC = re.compile(r"<li\s+class=\"yr(?:\s[^\"]*)?\"(?P<attrs>[^>]*)>(?P<corps>.*?)</li>", re.S)
BOULE = re.compile(r'aria-label="(?P<type>numéro|étoile) (?P<n>\d+)"')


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


def champ(corps: str, classe: str) -> str:
    m = re.search(rf'<span class="{classe}(?:\s[^"]*)?">(.*?)</span>\s*(?=<span class="y-|$)', corps, re.S)
    return texte(m.group(1)) if m else ""


def analyser_page(page: str, annee: int) -> list[dict]:
    blocs = list(BLOC.finditer(page))
    attendus = len(re.findall(r"<li\s+class=\"yr[\s\"]", page))
    if not blocs or len(blocs) != attendus:
        raise ValueError(f"{annee} : {len(blocs)} blocs lus sur {attendus}, page modifiée ?")

    lignes: list[dict] = []
    for bloc in blocs:
        attrs, corps = bloc["attrs"], bloc["corps"]
        m = re.search(r'id="d-(\d{4}-\d{2}-\d{2})', attrs)
        if not m or int(m[1][:4]) != annee:
            raise ValueError(f"{annee} : date absente ou hors année : {attrs!r}")
        date = m[1]
        boules = [int(b["n"]) for b in BOULE.finditer(corps) if b["type"] == "numéro"]
        etoiles = [int(b["n"]) for b in BOULE.finditer(corps) if b["type"] == "étoile"]
        # Jour de tirage : la page annonce le tirage avant que les boules soient publiées.
        if not boules and date >= (dt.date.today() - dt.timedelta(days=1)).isoformat():
            continue
        if len(boules) != 5 or len(set(boules)) != 5 or not all(1 <= n <= 50 for n in boules):
            raise ValueError(f"{date} : boules invalides {boules}")
        if len(etoiles) != 2 or len(set(etoiles)) != 2 or not all(1 <= n <= 12 for n in etoiles):
            raise ValueError(f"{date} : étoiles invalides {etoiles}")
        lien = re.search(r'class="y-a" href="([^"]+)"', corps)
        evenement = re.search(r'data-e="([^"]*)"', attrs)
        lignes.append({
            "date": date,
            "evenement": evenement[1] if evenement else "",
            **{f"boule_{i}": n for i, n in enumerate(sorted(boules), start=1)},
            "etoile_1": min(etoiles), "etoile_2": max(etoiles),
            "jackpot": champ(corps, "y-j"),
            "gagnants": champ(corps, "y-w"),
            "code_my_million": champ(corps, "y-m"),
            "source": lien[1] if lien else f"{BASE}annee-{annee}/",
        })
    return lignes


def collecter(sortie: Path, tout: bool = False, pause: float = 1.5) -> int:
    existantes: list[dict] = []
    if sortie.exists() and not tout:
        with sortie.open(encoding="utf-8-sig", newline="") as f:
            existantes = list(csv.DictReader(f, delimiter=";"))

    index = telecharger(BASE)
    annees = sorted({int(a) for a in re.findall(r"/euromillions/annees/annee-(\d{4})/", index)})
    if not annees:
        raise ValueError("Aucune année trouvée sur la page d'index.")
    deja = {int(ligne["date"][:4]) for ligne in existantes}
    # On relit toujours la dernière année connue, qui peut être incomplète.
    a_lire = [a for a in annees if a not in deja or a >= max(deja)]

    nouvelles: list[dict] = []
    for annee in a_lire:
        time.sleep(pause)
        lignes = analyser_page(telecharger(f"{BASE}annee-{annee}/"), annee)
        print(f"{annee} : {len(lignes)} tirages")
        nouvelles += lignes

    if len({l["date"] for l in nouvelles}) != len(nouvelles):
        raise ValueError("Deux tirages ont la même date : rien n'a été écrit.")
    fusion = {l["date"]: l for l in existantes}
    avant = len(fusion)
    for l in nouvelles:
        fusion[l["date"]] = l

    sortie.parent.mkdir(parents=True, exist_ok=True)
    temporaire = sortie.with_suffix(".tmp")
    with temporaire.open("w", encoding="utf-8-sig", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES, delimiter=";", restval="", lineterminator="\n")
        ecrivain.writeheader()
        ecrivain.writerows(sorted(fusion.values(), key=lambda l: l["date"]))
    temporaire.replace(sortie)

    dates = [str(l["date"]) for l in fusion.values()]
    print(f"\n{len(fusion)} tirages ({len(fusion) - avant} nouveaux), "
          f"du {min(dates)} au {max(dates)} -> {sortie}")
    print(f"Collecte du {dt.date.today()} - source : {BASE}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sortie", type=Path,
                        default=Path(__file__).parent / "historique_site" / "tirages_euromillions.csv")
    parser.add_argument("--tout", action="store_true", help="Relit toutes les années")
    args = parser.parse_args()
    sys.exit(collecter(args.sortie, tout=args.tout))
