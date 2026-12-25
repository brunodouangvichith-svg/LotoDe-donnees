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


def lire(jour):
    requete = urllib.request.Request(BASE + jour.strftime("%d%m%Y"), headers={"User-Agent": "prochaine/1.0", "Accept": "application/json"})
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


def main():
    maintenant = dt.datetime.now(PARIS)
    courses = []
    for ecart in range(5):
        programme = lire(maintenant.date() + dt.timedelta(days=ecart))
        trouve = programme and quinte(programme)
        if not trouve:
            continue
        reunion, c = trouve
        depart = dt.datetime.fromtimestamp(c["heureDepart"] / 1000, PARIS)
        if depart <= maintenant:
            continue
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
    SORTIE.write_text(json.dumps({"courses": courses}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(courses)


if __name__ == "__main__":
    main()
