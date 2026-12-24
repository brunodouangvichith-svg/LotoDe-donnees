"""Relève le montant gagné par rang sur la page de résultat des derniers tirages -> historique_site/gains.json.

Une page illisible ne bloque pas la collecte : le tirage sera réessayé au passage suivant.
"""
import csv
import html
import json
import re
import time
from pathlib import Path

from collecte_loto import telecharger

ICI = Path(__file__).parent / "historique_site"
SORTIE = ICI / "gains.json"


def montant(t: str) -> float:
    m = re.search(r"(\d[\d\s.]*(?:,\d+)?)\s*(M)?\s*€", t)
    if not m:
        return None
    x = float(re.sub(r"[\s.]", "", m[1]).replace(",", "."))
    return x * 1_000_000 if m[2] else x


def tableaux(page: str) -> list:
    """Une liste {rang: montant} par tableau de la page."""
    sortie = []
    for table in re.findall(r"<table\b.*?</table>", page, re.S | re.I):
        rangs = {}
        for ligne in re.findall(r"<tr\b.*?</tr>", table, re.S | re.I):
            cases = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split())
                     for c in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", ligne, re.S | re.I)]
            if not cases:
                continue
            rang = re.fullmatch(r"(?:rang\s*)?(\d{1,2})(?:er|e|ème)?", cases[0], re.I)
            gain = next((g for g in map(montant, cases[1:]) if g is not None), None)
            if rang and gain is not None:
                rangs[rang[1]] = gain
        if rangs:
            sortie.append(rangs)
    return sortie


def main() -> None:
    connus = json.loads(SORTIE.read_text(encoding="utf-8")) if SORTIE.exists() else {"loto": {}, "euromillions": {}}
    echecs = []
    for jeu, nom in (("loto", "tirages_loto.csv"), ("euromillions", "tirages_euromillions.csv")):
        with (ICI / nom).open(encoding="utf-8-sig", newline="") as f:
            pages = {r["date"]: r["source"] for r in csv.DictReader(f, delimiter=";")}
        for date in sorted(pages)[-12:]:
            if date in connus[jeu]:
                continue
            try:
                page = telecharger(pages[date])
            except OSError as e:
                echecs.append(f"{jeu} {date} : {e}")
                continue
            t = tableaux(page)
            if jeu == "loto":
                principal = next((x for x in t if len(x) >= 8), None)
                second = next((x for x in t if len(x) == 4), None)
                if principal:
                    connus[jeu][date] = {"1": principal, **({"2": second} if second else {})}
            else:
                principal = next((x for x in t if len(x) >= 12), None)
                if principal:
                    connus[jeu][date] = principal
            if not principal:
                i = page.find("€")
                echecs.append(f"{jeu} {date} : tableau illisible ({len(t)} tableaux lus)\n{page[max(0, i - 1500):i + 1500]}")
            time.sleep(1.5)
    SORTIE.write_text(json.dumps(connus, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    journal = ICI / "gains_echecs.txt"
    if echecs:
        journal.write_text("\n\n".join(echecs[:3]), encoding="utf-8")
    elif journal.exists():
        journal.unlink()
    print(len(connus["loto"]), "tirages Loto,", len(connus["euromillions"]), "Euromillions,", len(echecs), "échec(s)")


if __name__ == "__main__":
    main()
