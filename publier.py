"""Écrit public/donnees.json (tirages et statistiques) et public/version.json pour l'application.

Aucune grille personnelle : « grilles » et « grilles-euromillions » ne sont pas publiées.
"""
import hashlib
import json
from pathlib import Path

import interface_loto as app

SORTIE = Path(__file__).parent / "public"
ANS_LOTO = (1, 5)       # boutons « N dernières années » de l'application
ANS_EURO = (1, 5)

d = {}


def ajoute(cle, f):
    d[cle] = json.loads(json.dumps(f(), ensure_ascii=False))


t = app.tirages("")
dernier = t["dernier"]
ajoute("/api/tirages?annee=", lambda: t)
ajoute("/api/tirages", lambda: t)
for a in t["annees"]:
    ajoute(f"/api/tirages?annee={a}", lambda: app.tirages(a))

debuts = {"1976-05-19", "1996-01-01", "2008-10-06"} | {f"{a}-01-01" for a in t["annees"]}
debuts |= {f"{int(dernier[:4]) - n}{dernier[4:].replace('02-29', '02-28')}" for n in ANS_LOTO}
for x in sorted(debuts):
    try:
        ajoute(f"/api/frequences?debut={x}", lambda: app.frequences(x))
    except ValueError as e:
        print("ignoré", x, e)

em = {"2004-02-13", "2016-09-27", "2004-01-01"} | {f"{a}-01-01" for a in range(2005, int(dernier[:4]) + 1)}
em |= {f"{int(dernier[:4]) - n}{dernier[4:]}" for n in ANS_EURO}
for x in sorted(em):
    for g in ("boules", "etoiles"):
        try:
            ajoute(f"/api/euromillions-univers?debut={x}&type={g}", lambda: app.univers_euromillions(x, g))
        except ValueError as e:
            print("ignoré", x, g, e)

for nom, f in {
    "simulation": lambda: app.simulation_grilles.simuler(),
    "reseau": lambda: json.loads(app.apprentissage.MEMOIRE.read_text(encoding="utf-8")),
    "euromillions": app.donnees_euromillions,
    "semaine": app.semaine_propice,
    "stats-gains": app.stats_gains,
    "stats-gains-euromillions": app.stats_gains_euromillions,
    "euromillions-recents": app.tirages_recents_euromillions,
    "tirages-recents": app.tirages_recents,
    "historique": app.historique,
}.items():
    ajoute("/api/" + nom, f)

# Grille du réseau après chaque tirage : l'application en a besoin si elle n'a pas été ouverte entre deux tirages.
try:
    suivi = json.loads((SORTIE / "donnees.json").read_text(encoding="utf-8")).get("/api/reseau-grilles", {})
except FileNotFoundError:
    suivi = {}
g = d["/api/reseau"]["reseau"]["grille"]
suivi[d["/api/reseau"]["dernier_tirage"]] = {"boules": g["boules"], "chance": g["chance"]}
d["/api/reseau-grilles"] = suivi

try:
    suivi = json.loads((SORTIE / "donnees.json").read_text(encoding="utf-8")).get("/api/reseau-grilles-euromillions", {})
except FileNotFoundError:
    suivi = {}
em_appris = json.loads((Path(__file__).parent / "resultats_euromillions" / "apprentissage.json").read_text(encoding="utf-8"))
g = em_appris["reseau"]["grille"]
suivi[em_appris["dernier_tirage"]] = {"boules": g["boules"], "etoiles": g["etoiles"]}
d["/api/reseau-grilles-euromillions"] = suivi

# Montants par rang des derniers tirages (gains.py).
ajoute("/api/gains", lambda: json.loads((SORTIE.parent / "historique_site" / "gains.json").read_text(encoding="utf-8")))
# Classement du Quinté (turf.json), quand il existe : l'onglet Turf le reçoit sans nouvel APK.
if (SORTIE.parent / "historique_site" / "turf.json").exists():
    ajoute("/api/turf", lambda: json.loads((SORTIE.parent / "historique_site" / "turf.json").read_text(encoding="utf-8")))

# Pronostics de presse du Quinté (presse_turf.py).
if (SORTIE.parent / "historique_site" / "presse.json").exists():
    ajoute("/api/presse", lambda: json.loads((SORTIE.parent / "historique_site" / "presse.json").read_text(encoding="utf-8")))

# Arrivées des éditions passées de la course du jour (relevées dans la presse).
if (SORTIE.parent / "historique_site" / "historique_course.json").exists():
    ajoute("/api/historique-course", lambda: json.loads((SORTIE.parent / "historique_site" / "historique_course.json").read_text(encoding="utf-8")))

# Prochains Quinté (prochaine.py).
if (SORTIE.parent / "historique_site" / "prochaine.json").exists():
    ajoute("/api/prochaine", lambda: json.loads((SORTIE.parent / "historique_site" / "prochaine.json").read_text(encoding="utf-8")))

texte = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
SORTIE.mkdir(exist_ok=True)
(SORTIE / "donnees.json").write_text(texte, encoding="utf-8")
version = {"format": 1, "id": hashlib.sha256(texte.encode()).hexdigest()[:16],
           "loto": d["/api/historique"]["loto"][-1][0],
           "euromillions": d["/api/historique"]["euromillions"][-1][0]}
(SORTIE / "version.json").write_text(json.dumps(version), encoding="utf-8")
print(len(d), "réponses,", len(texte) // 1024, "Ko", version)
