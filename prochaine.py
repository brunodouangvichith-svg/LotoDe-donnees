"""Les prochains Quinté non partis (programme PMU) -> historique_site/prochaine.json."""
import datetime as dt
import json
import urllib.error
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = "https://online.turfinfo.api.pmu.fr/rest/client/1/programme/"
PARIS = ZoneInfo("Europe/Paris")
SORTIE = Path(__file__).parent / "historique_site" / "prochaine.json"


def lire(jour, suite=""):
    requete = urllib.request.Request(BASE + jour.strftime("%d%m%Y") + suite, headers={"User-Agent": "prochaine/1.0", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(requete, timeout=30) as r:
            corps = r.read()
            return json.loads(corps) if r.status == 200 and corps else None
    except urllib.error.HTTPError as e:
        if e.code in (400, 404):
            return None
        raise


def quinte(programme):
    for reunion in programme["programme"]["reunions"]:
        for c in reunion["courses"]:
            if any(p.get("typePari") in ("QUINTE_PLUS", "E_QUINTE_PLUS") for p in c.get("paris", [])):
                return reunion, c
    return None


def cotes(jour, reunion, course):
    """Les partants classés par cote PMU (la plus basse = le plus joué)."""
    reponse = lire(jour, f"/R{reunion['numOfficiel']}/C{course['numOrdre']}/participants")
    chevaux = []
    for p in (reponse or {}).get("participants", []):
        cote = (p.get("dernierRapportDirect") or p.get("dernierRapportReference") or {}).get("rapport")
        if p.get("statut") == "PARTANT" and cote:
            chevaux.append({"num": p["numPmu"], "nom": p["nom"], "cote": cote})
    return sorted(chevaux, key=lambda h: (h["cote"], h["num"]))


def main():
    maintenant = dt.datetime.now(PARIS)
    courses = []
    ancien = json.loads(SORTIE.read_text(encoding="utf-8")) if SORTIE.exists() else {}
    favoris = ancien.get("favoris", {})
    for ecart in range(5):
        programme = lire(maintenant.date() + dt.timedelta(days=ecart))
        trouve = programme and quinte(programme)
        if not trouve:
            continue
        reunion, c = trouve
        depart = dt.datetime.fromtimestamp(c["heureDepart"] / 1000, PARIS)
        if depart <= maintenant:
            continue
        # Cotes relevées tant que la course n'est pas partie ; le dernier relevé reste ensuite.
        if ecart < 2:
            liste = cotes(maintenant.date() + dt.timedelta(days=ecart), reunion, c)
            jour = depart.date().isoformat()
            if len(liste) >= 5 and liste[:8] != favoris.get(jour, {}).get("chevaux"):
                favoris[jour] = {"releve": maintenant.strftime("%d/%m à %H h %M"), "chevaux": liste[:8]}
        courses.append({
            "date": depart.date().isoformat(),
            "heure": depart.strftime("%H:%M"),
            "lieu": reunion["hippodrome"]["libelleCourt"].title(),
            "nom": c["libelle"].title(),
            "discipline": c.get("specialite", c.get("discipline", "")).replace("_", " ").lower().replace("attele", "attelé").replace("monte", "monté"),
            "distance": c.get("distance"),
            "partants": c.get("nombreDeclaresPartants"),
        })
        if len(courses) == 3:
            break
    if not courses:
        print("Aucune course à venir trouvée : fichier inchangé.")
        return
    SORTIE.write_text(json.dumps({"courses": courses, "favoris": dict(sorted(favoris.items())[-5:])}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(courses)


if __name__ == "__main__":
    main()
