"""Interface web locale pour l'historique du Loto (accessible depuis ce PC seulement)."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import re
import threading
import webbrowser
import datetime as dt
from collections import Counter
from itertools import combinations
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
import pandas as pd

import analyse_loto_fdj as analyse
import analyse_euromillions as euromillions
import apprentissage
import collecte_euromillions
import collecte_loto
import comparer_euromillions
import comparer_grilles
import simulation_grilles

RACINE = Path(__file__).parent
CSV = RACINE / "historique_site" / "tirages_loto.csv"
PAGE = RACINE / "web" / "index.html"
PIVOT = pd.Timestamp("2008-10-06")
VERROU_MAJ = threading.Lock()


def frequences(debut: str) -> dict:
    """Calcule les fréquences en mémoire, sans réécrire resultats_loto/."""
    borne = pd.to_datetime(debut, format="%Y-%m-%d")
    avant, apres = analyse.charger_historique_site(CSV, borne, PIVOT)
    reponse = {}
    for cle, frames, nb_boules, annexe, maxi_annexe in (
        ("actuelle", apres, 5, "numero_chance", 10),
        ("ancienne", avant, 6, "complementaire", 49),
    ):
        if not frames:
            reponse[cle] = None
            continue
        df = analyse.dedoublonner_tirages(pd.concat(frames, ignore_index=True))
        colonnes = analyse.extraire_colonnes_boules(df, max_boules=nb_boules)

        def compter(cols: list[str], maxi: int) -> list[dict]:
            table = analyse.compter_frequences([df[c] for c in cols], 1, maxi)
            return table.sort_values("numero").to_dict(orient="records")

        # Liens de l'« univers » : combien de fois deux numéros sont sortis ensemble.
        matrice = df[colonnes].astype(int).to_numpy()
        paires = Counter(p for ligne in matrice for p in combinations(sorted(ligne.tolist()), 2))
        derniers = {int(n): d.strftime("%Y-%m-%d")
                    for ligne, d in sorted(zip(matrice, df["date_tirage"]), key=lambda x: x[1])
                    for n in ligne}

        reponse[cle] = {
            "paires": [[a, b, n] for (a, b), n in paires.items()],
            "derniers": derniers,
            "par_annee": [
                {"annee": int(annee), "comptes": analyse.compter_frequences(
                    [groupe[c] for c in colonnes], 1, 49
                ).sort_values("numero")["apparitions"].tolist()}
                for annee, groupe in df.groupby(df["date_tirage"].dt.year)
            ],
            "tirages": len(df),
            "du": df["date_tirage"].min().strftime("%Y-%m-%d"),
            "au": df["date_tirage"].max().strftime("%Y-%m-%d"),
            "boules": compter(colonnes, 49),
            "annexe": compter([annexe], maxi_annexe),
        }
    return reponse


def tirages(annee: str) -> dict:
    df = pd.read_csv(CSV, sep=";", encoding="utf-8-sig", dtype=str).fillna("")
    annees = sorted(df["date"].str[:4].unique(), reverse=True)
    annee = annee if annee in annees else annees[0]
    choisis = df[df["date"].str.startswith(annee)].sort_values(
        ["date", "evenement", "tirage"], ascending=[False, True, True]
    )
    return {"annees": annees, "annee": annee, "total": len(df),
            "dernier": df["date"].max(), "tirages": choisis.to_dict(orient="records")}


def historique() -> dict:
    """Tout l'historique en lignes compactes, pour l'agent."""
    entier = lambda v: int(v) if v.isdigit() else 0
    gagnants = lambda v: entier(v.split(" ")[0]) if v else 0
    df = pd.read_csv(CSV, sep=";", encoding="utf-8-sig", dtype=str).fillna("")
    df = df.sort_values(["date", "evenement", "tirage"])
    loto = [[r["date"], r["tirage"], r["evenement"], [int(r[f"boule_{i}"]) for i in range(1, 7) if r[f"boule_{i}"]],
             entier(r["numero_chance"]), entier(r["complementaire"]), r["jackpot"], gagnants(r["gagnants"])]
            for _, r in df.iterrows()]
    em = [[t["date"], euromillions.boules(t), euromillions.etoiles(t), t["jackpot"], gagnants(t["gagnants"])]
          for t in euromillions.lire()]
    return {"loto": loto, "euromillions": em}


def tirages_recents(n: int = 400) -> dict:
    """Derniers tirages du Loto (principal et second), avec le nombre de gagnants du jackpot."""
    df = pd.read_csv(CSV, sep=";", encoding="utf-8-sig", dtype=str).fillna("")
    df = df.sort_values(["date", "evenement", "tirage"]).tail(n)
    lignes = []
    for _, r in df.iterrows():
        m = re.match(r"(\d+)", r["gagnants"])
        lignes.append({"date": r["date"], "tirage": r["tirage"],
                       "boules": [int(r[f"boule_{i}"]) for i in range(1, 6) if r[f"boule_{i}"]],
                       "gagnants": int(m.group(1)) if m else 0})
    return {"tirages": lignes}


def _gains(df: pd.DataFrame, actuel: tuple[str, pd.Timestamp], tout: str) -> dict:
    """Fréquence des gagnants au rang 1 (jackpot) pour la période actuelle, tout l'historique, 5 ans et 12 mois."""
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"], format="%Y-%m-%d")
    df = df.sort_values("date").reset_index(drop=True)
    # « 3 gagnants » -> 3 ; « Pas de gagnant » -> 0
    df["n"] = df["gagnants"].str.extract(r"^(\d+)")[0].fillna(0).astype(int)
    fin = df["date"].max()
    periodes = {"actuel": actuel, "tout": (tout, df["date"].min()),
                "5ans": ("5 dernières années", fin - pd.DateOffset(years=5)),
                "1an": ("12 derniers mois", fin - pd.DateOffset(years=1))}
    reponse = {"jusqu_au": fin.strftime("%Y-%m-%d"), "cagnotte": df.iloc[-1]["jackpot"], "periodes": {}}
    for cle, (nom, debut) in periodes.items():
        d = df[df["date"] >= debut].reset_index(drop=True)
        if d.empty:
            continue
        gagnants = d[d["n"] > 0]
        semaines = (d["date"].iloc[-1] - d["date"].iloc[0]).days / 7 + 1 if len(d) > 1 else 1
        # séries de tirages consécutifs sans gagnant (record et série en cours)
        record, debut_serie, serie, meilleur = 0, None, 0, None
        for i, n in enumerate(d["n"]):
            if n == 0:
                if serie == 0:
                    debut_serie = i
                serie += 1
                if serie > record:
                    record, meilleur = serie, (debut_serie, i)
            else:
                serie = 0
        dernier_gain = gagnants["date"].iloc[-1] if len(gagnants) else None
        en_cours = int((d["date"] > dernier_gain).sum()) if dernier_gain is not None else len(d)
        reponse["periodes"][cle] = {
            "nom": nom, "du": d["date"].iloc[0].strftime("%Y-%m-%d"), "tirages": len(d),
            "tirages_gagnants": len(gagnants), "gagnants": int(d["n"].sum()), "semaines": round(semaines, 1),
            "part_gagnants": len(gagnants) / len(d),
            "semaines_par_tirage_gagnant": semaines / len(gagnants) if len(gagnants) else None,
            "semaines_par_gagnant": semaines / int(d["n"].sum()) if d["n"].sum() else None,
            "gagnants_par_tirage_gagnant": d["n"].sum() / len(gagnants) if len(gagnants) else None,
            "un_seul": float((gagnants["n"] == 1).mean()) if len(gagnants) else None,
            "serie_en_cours": en_cours,
            "dernier_gain": dernier_gain.strftime("%Y-%m-%d") if dernier_gain is not None else None,
            "record": record,
            "record_du": d["date"].iloc[meilleur[0]].strftime("%Y-%m-%d") if meilleur else None,
            "record_au": d["date"].iloc[meilleur[1]].strftime("%Y-%m-%d") if meilleur else None,
        }
    return reponse


def stats_gains() -> dict:
    """Loto : tirages principaux seulement (le second tirage n'a pas de jackpot)."""
    df = pd.read_csv(CSV, sep=";", encoding="utf-8-sig", dtype=str).fillna("")
    return _gains(df[df["tirage"] == "1"], ("Depuis oct. 2008", PIVOT), "Depuis 1976")


def stats_gains_euromillions() -> dict:
    """Euromillions : gagnants du jackpot, toute l'Europe confondue ; 12 étoiles depuis le 27/09/2016."""
    df = pd.read_csv(euromillions.CSV, sep=";", encoding="utf-8-sig", dtype=str).fillna("")
    return _gains(df, ("Depuis sept. 2016", pd.Timestamp(euromillions.ETOILES_12)), "Depuis 2004")


import reseau_gagnant

JOURS_TIRAGE = {"loto": (0, 2, 5), "euromillions": (1, 4)}  # lundi, mercredi, samedi / mardi, vendredi
JOURS_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def _millions(texte: str) -> float:
    """« 29,3 M€ » -> 29.3 ; NaN si la cagnotte n'est pas en M€."""
    m = re.search(r"(\d[\d\s]*(?:,\d+)?)\s*M€", texte or "")
    return float(m.group(1).replace(" ", "").replace(",", ".")) if m else float("nan")


def _semaine(nom: str, df: pd.DataFrame, debut: pd.Timestamp, aujourdhui: dt.date) -> dict:
    """Cette semaine est-elle plus ou moins propice qu'une autre à un gagnant du jackpot ?

    On compare, dans l'historique, les fenêtres de tirages de même longueur qui ont suivi un tirage
    dans la même situation (cagnotte du même niveau, sans gain), à toutes les fenêtres.
    La cagnotte compte : plus elle est haute, plus il se joue de grilles, donc plus un gagnant est probable.
    """
    d = df[pd.to_datetime(df["date"]) >= debut].copy()
    d["date"] = pd.to_datetime(d["date"])
    d = d.sort_values("date").reset_index(drop=True)
    d["J"] = d["jackpot"].map(_millions).ffill().bfill()
    d["n"] = d["gagnants"].str.extract(r"^(\d+)")[0].fillna("0").astype(int)
    gain, cagnotte = (d["n"] > 0).to_numpy(), d["J"].to_numpy()
    dernier = d.iloc[-1]
    derniere_date = dernier["date"].date()

    # Tirages restant cette semaine (jusqu'à dimanche) ; si aucun, ceux de la semaine suivante.
    def a_venir(du: dt.date) -> list[dt.date]:
        dimanche = du + dt.timedelta(days=6 - du.weekday())
        jours = [du + dt.timedelta(days=k) for k in range((dimanche - du).days + 1)]
        return [j for j in jours if j.weekday() in JOURS_TIRAGE[nom] and j > derniere_date]
    dates = a_venir(aujourdhui)
    cette_semaine = bool(dates)
    if not dates:
        lundi_suivant = aujourdhui + dt.timedelta(days=7 - aujourdhui.weekday())
        dates = a_venir(lundi_suivant)
    n = len(dates)

    # Cagnotte au prochain tirage : au moins celle du dernier tirage s'il n'y a pas eu de gagnant,
    # sinon retour à la cagnotte de départ habituelle.
    apres_gain = d["J"].shift(-1)[pd.Series(gain)].dropna()
    depart = float(apres_gain.median()) if len(apres_gain) else float(np.nanmin(cagnotte))
    prochaine = depart if gain[-1] else float(cagnotte[-1])

    # Trois tranches de cagnotte, à effectifs égaux, avec la part de tirages qui ont eu un gagnant.
    bornes = np.quantile(cagnotte, [1 / 3, 2 / 3])
    tranche = np.digitize(cagnotte, bornes)
    tranches = []
    for k in range(3):
        m = tranche == k
        tranches.append({"de": float(cagnotte[m].min()), "a": float(cagnotte[m].max()),
                         "taux": float(gain[m].mean()), "tirages": int(m.sum())})
    actuelle = int(np.digitize([prochaine], bornes)[0])

    # Fenêtres de n tirages : y a-t-il eu au moins un gagnant ?
    total = len(d) - n
    issue = np.array([gain[i + 1:i + 1 + n].any() for i in range(total)])
    base = float(issue.mean())
    if gain[-1]:
        masque = gain[:total]
    else:
        masque = (~gain[:total]) & (tranche[:total] == tranche[-1])
    echantillon = int(masque.sum())
    cond = float(issue[masque].mean()) if echantillon else base
    ratio = cond / base if base else 1.0
    verdict = "propice" if ratio >= 1.15 else "peu propice" if ratio <= 0.87 else "dans la moyenne"
    return {"jeu": nom, "tirages_semaine": [x.isoformat() for x in dates],
            "jours": [JOURS_FR[x.weekday()] for x in dates], "cette_semaine": cette_semaine, "n": n,
            "dernier_tirage": derniere_date.isoformat(), "dernier_gain": bool(gain[-1]),
            "cagnotte_dernier": float(cagnotte[-1]), "cagnotte_prochaine": prochaine, "tranches": tranches,
            "tranche_actuelle": actuelle, "taux_conditionnel": cond, "taux_base": base, "echantillon": echantillon,
            "ratio": ratio, "verdict": verdict, "reseau": reseau_gagnant.estimer(nom, d, dates, prochaine), "reseau_prochain": reseau_gagnant.estimer(nom, d, dates[:1], prochaine), "depuis": d["date"].iloc[0].strftime("%Y-%m-%d"), "tirages": len(d)}


def semaine_propice() -> dict:
    aujourdhui = dt.date.today()
    loto = pd.read_csv(CSV, sep=";", encoding="utf-8-sig", dtype=str).fillna("")
    em = pd.read_csv(euromillions.CSV, sep=";", encoding="utf-8-sig", dtype=str).fillna("")
    return {"aujourdhui": aujourdhui.isoformat(),
            "loto": _semaine("loto", loto[loto["tirage"] == "1"], PIVOT, aujourdhui),
            "euromillions": _semaine("euromillions", em, pd.Timestamp(euromillions.ETOILES_12), aujourdhui)}


def apprentissage_en_retard() -> bool:
    """Vrai si un tirage principal est plus récent que la mémoire d'apprentissage."""
    if not apprentissage.MEMOIRE.exists():
        return True
    memoire = json.loads(apprentissage.MEMOIRE.read_text(encoding="utf-8"))
    df = pd.read_csv(CSV, sep=";", encoding="utf-8-sig", dtype=str)
    return df.loc[df["numero_chance"].notna(), "date"].max() > memoire["dernier_tirage"]


def tirages_recents_euromillions(n: int = 400) -> dict:
    """Derniers tirages de l'Euromillions (du plus ancien au plus récent), avec le nombre de gagnants du jackpot."""
    lignes = []
    for tir in euromillions.lire()[-n:]:
        m = re.match(r"(\d+)", tir["gagnants"])
        lignes.append({"date": tir["date"], "boules": euromillions.boules(tir), "etoiles": euromillions.etoiles(tir),
                       "gagnants": int(m.group(1)) if m else 0})
    return {"tirages": lignes}


def donnees_euromillions() -> dict:
    """Résumé de l'Euromillions : derniers tirages, fréquences et apprentissage."""
    tirs = euromillions.lire()
    f = euromillions.frequences(tirs)
    memoire = euromillions.SORTIE / "apprentissage.json"
    appr = json.loads(memoire.read_text(encoding="utf-8")) if memoire.exists() else None
    if appr:
        appr = {k: appr[k] for k in ("historique", "poids", "bilan", "projection", "dernier_tirage")} | {
            "reseau": {k: appr["reseau"][k] for k in ("par_tirage", "grille", "graines", "structure")},
            "poids_appris": appr["poids_appris"]["par_tirage"]}
    derniers = [{"date": t["date"], "boules": euromillions.boules(t), "etoiles": euromillions.etoiles(t),
                 "jackpot": t["jackpot"], "gagnants": t["gagnants"]} for t in tirs[-30:][::-1]]
    # Pour les graphiques 3D : numéros sortis ensemble, et sorties de chaque numéro par année.
    paires = Counter(p for t in tirs for p in combinations(sorted(euromillions.boules(t)), 2))
    par_an: dict[int, Counter] = {}
    for t in tirs:
        par_an.setdefault(int(t["date"][:4]), Counter()).update(euromillions.boules(t))
    # Les 12 étoiles n'existent que depuis le 27/09/2016 : on ne compte qu'à partir de là.
    par_an_et: dict[int, Counter] = {}
    for t in tirs:
        if t["date"] >= euromillions.ETOILES_12:
            par_an_et.setdefault(int(t["date"][:4]), Counter()).update(euromillions.etoiles(t))
    paires_et = Counter(tuple(sorted(euromillions.etoiles(t))) for t in tirs if t["date"] >= euromillions.ETOILES_12)
    return {"tirages": len(tirs), "du": tirs[0]["date"], "au": tirs[-1]["date"],
            "paires_etoiles": [[a, b, n] for (a, b), n in paires_et.most_common()],
            "par_annee_etoiles": [{"annee": y, "comptes": [c[n] for n in range(1, 13)]} for y, c in sorted(par_an_et.items())],
            "paires": [[a, b, n] for (a, b), n in paires.items()],
            "par_annee": [{"annee": y, "comptes": [c[n] for n in range(1, 51)]} for y, c in sorted(par_an.items())],
            "derniers": derniers, "frequences": f, "apprentissage": appr,
            "chance_gain": euromillions.CHANCE_SUCCES}


def univers_euromillions(debut: str, genre: str) -> dict:
    """Données de la sphère « Univers » : numéros (1-50) ou étoiles (1-12) sur une période."""
    etoiles = genre == "etoiles"
    # Les 12 étoiles n'existent que depuis le 27/09/2016.
    borne = max(debut, euromillions.ETOILES_12) if etoiles else debut
    tirs = [t for t in euromillions.lire() if t["date"] >= borne]
    if not tirs:
        raise ValueError("Aucun tirage pour cette période.")
    tirage = euromillions.etoiles if etoiles else euromillions.boules
    n = 12 if etoiles else 50
    comptes, paires, derniers = Counter(), Counter(), {}
    for t in tirs:
        sortis = tirage(t)
        comptes.update(sortis)
        paires.update(combinations(sorted(sortis), 2))
        for x in sortis:
            derniers[x] = t["date"]
    return {"genre": "etoiles" if etoiles else "boules", "n": n, "tirages": len(tirs),
            "du": tirs[0]["date"], "au": tirs[-1]["date"],
            "boules": [{"numero": i, "apparitions": comptes[i], "pct_tirages": round(100 * comptes[i] / len(tirs), 2)}
                       for i in range(1, n + 1)],
            "paires": [[a, b, c] for (a, b), c in paires.items()], "derniers": derniers}


def euromillions_en_retard() -> bool:
    memoire = euromillions.SORTIE / "apprentissage.json"
    if not memoire.exists():
        return True
    return euromillions.lire()[-1]["date"] > json.loads(memoire.read_text(encoding="utf-8"))["dernier_tirage"]


class Gestionnaire(BaseHTTPRequestHandler):
    def envoyer(self, code: int, corps: bytes, type_mime: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", f"{type_mime}; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corps)

    def json(self, donnees: dict, code: int = 200) -> None:
        self.envoyer(code, json.dumps(donnees, ensure_ascii=False).encode(), "application/json")

    def hote_local(self) -> bool:
        """Refuse les requêtes visant un autre nom d'hôte (DNS rebinding)."""
        port = self.server.server_address[1]
        if self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return True
        self.json({"erreur": "Hôte refusé."}, 403)
        return False

    def do_GET(self) -> None:
        if not self.hote_local():
            return
        url = urlparse(self.path)
        params = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            if url.path == "/":
                self.envoyer(200, PAGE.read_bytes(), "text/html")
            elif url.path == "/api/frequences":
                debut = params.get("debut", "1996-01-01")
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", debut):
                    raise ValueError("Date invalide.")
                self.json(frequences(debut))
            elif url.path == "/api/grilles":
                self.json(comparer_grilles.comparer())
            elif url.path == "/api/simulation":
                self.json(simulation_grilles.simuler())
            elif url.path == "/api/reseau":
                if not apprentissage.MEMOIRE.exists():
                    self.json({"erreur": "Lancez d'abord : py -X utf8 apprentissage.py"}, 503)
                else:
                    self.envoyer(200, apprentissage.MEMOIRE.read_bytes(), "application/json")
            elif url.path == "/api/euromillions":
                self.json(donnees_euromillions())
            elif url.path == "/api/euromillions-univers":
                debut = params.get("debut", "2004-01-01")
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", debut) or params.get("type", "boules") not in ("boules", "etoiles"):
                    raise ValueError("Paramètre invalide.")
                self.json(univers_euromillions(debut, params.get("type", "boules")))
            elif url.path == "/api/grilles-euromillions":
                self.json(comparer_euromillions.comparer())
            elif url.path == "/api/semaine":
                self.json(semaine_propice())
            elif url.path == "/api/stats-gains":
                self.json(stats_gains())
            elif url.path == "/api/stats-gains-euromillions":
                self.json(stats_gains_euromillions())
            elif url.path == "/api/euromillions-recents":
                self.json(tirages_recents_euromillions())
            elif url.path == "/api/tirages-recents":
                self.json(tirages_recents())
            elif url.path == "/api/historique":
                self.json(historique())
            elif url.path == "/api/tirages":
                self.json(tirages(params.get("annee", "")))
            else:
                self.json({"erreur": "Page inconnue."}, 404)
        except FileNotFoundError:
            self.json({"erreur": "Historique absent : cliquez sur « Mettre à jour »."}, 503)
        except ValueError as e:
            self.json({"erreur": str(e)}, 400)

    def do_POST(self) -> None:
        if not self.hote_local():
            return
        # L'en-tête personnalisé empêche un autre site de déclencher la mise à jour.
        if self.path != "/api/maj" or self.headers.get("X-Loto") != "1":
            self.json({"erreur": "Requête refusée."}, 403)
            return
        if not VERROU_MAJ.acquire(blocking=False):
            self.json({"erreur": "Une mise à jour est déjà en cours."}, 409)
            return
        try:
            journal = io.StringIO()
            with contextlib.redirect_stdout(journal):
                collecte_loto.collecter(CSV)
            if apprentissage_en_retard():
                with contextlib.redirect_stdout(io.StringIO()):
                    apprentissage.main()  # réapprend avec les nouveaux tirages
            try:  # l'Euromillions ne doit pas bloquer la mise à jour du Loto
                with contextlib.redirect_stdout(io.StringIO()):
                    collecte_euromillions.collecter(euromillions.CSV)
                    if euromillions_en_retard():
                        euromillions.main()
            except (OSError, ValueError):
                pass
            resume = next((l for l in journal.getvalue().splitlines() if " tirages (" in l), "")
            self.json({"message": resume.split(" -> ")[0]})
        except (OSError, ValueError) as e:
            self.json({"erreur": f"Mise à jour impossible : {e}"}, 502)
        finally:
            VERROU_MAJ.release()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--ouvrir", action="store_true", help="Ouvre le navigateur")
    args = parser.parse_args()
    # Sous Windows, la réutilisation d'adresse laisserait deux serveurs écouter le
    # même port, et l'ancien continuerait de répondre.
    ThreadingHTTPServer.allow_reuse_address = False
    try:
        serveur = ThreadingHTTPServer(("127.0.0.1", args.port), Gestionnaire)
    except OSError:
        raise SystemExit(f"Le port {args.port} est déjà utilisé : fermez l'autre fenêtre Loto.")
    adresse = f"http://127.0.0.1:{args.port}/"
    print(f"Interface Loto : {adresse}  (Ctrl+C pour arrêter)")
    if args.ouvrir:
        webbrowser.open(adresse)
    with contextlib.suppress(KeyboardInterrupt):
        serveur.serve_forever()
