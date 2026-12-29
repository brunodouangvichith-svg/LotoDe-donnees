"""Collecte hebdomadaire pour la page « Cycle de Benner » de Georges. Sans IA : pour chaque indicateur de benner_indicateurs.json,
des pages trouvées par recherche web (et ses sources connues), dont seuls de courts extraits chiffrés sont publiés avec leur adresse.
Le choix du chiffre se fait ensuite en local. Écrit georges/benner_collecte.json.
Usage : python benner_ci.py   |   python benner_ci.py --test"""
import json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import extraits_ci as e  # adresses publiques seulement, lecture HTML et PDF

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(ICI, "benner_collecte.json")
PAGES, MORCEAUX, TAILLE = 3, 2, 600  # par indicateur : 3 pages, 2 extraits de 600 caractères par page au plus
MOIS = list(zip("janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(),
                "january february march april may june july august september october november december".split()))

def morceaux(texte, nom, mois):
    """Les passages les plus proches de l'indicateur : chiffrés, avec ses mots ou le mois récent."""
    texte = " ".join(texte.split())
    mots = {m for m in re.findall(r"\w{4,}", nom.lower())} | {n for i in mois for n in MOIS[i - 1]}
    fenetres = []
    for i in range(0, len(texte), TAILLE // 2):
        f = texte[i:i + TAILLE]
        if re.search(r"\d", f):
            fenetres.append((sum(m in f.lower() for m in mots), -i, f))
    garde = []
    for note, i, f in sorted(fenetres, reverse=True):
        if note and all(abs(i - j) >= TAILLE for j, _ in garde):
            garde.append((i, f))
        if len(garde) == MORCEAUX: break
    return " […] ".join(f for _, f in sorted(garde, reverse=True))

def lire(url):
    p, robots = urlsplit(url), RobotFileParser()
    try: robots.parse(e.telecharger(f"{p.scheme}://{p.netloc}/robots.txt")[2].decode("utf-8", "replace").splitlines())
    except Exception: robots.parse([])
    if not robots.can_fetch(e.AGENT, url): return ""
    return e.texte_et_liens(*e.telecharger(url))[0]

def chercher(requete):
    from ddgs import DDGS
    try: return [x.get("href") for x in DDGS().text(requete, max_results=5, region="fr-fr")]
    except Exception: return []  # moteur indisponible : restent les sources connues

def collecter(indicateur, mois, annee, chercher=chercher, lire=lire):
    nom, out = indicateur["nom"], {}
    for url in dict.fromkeys(chercher(f"{nom} {MOIS[mois - 1][0]} {annee}") + indicateur["sources"]):
        try: m = morceaux(lire(url), nom, (mois, (mois - 2) % 12 + 1))
        except Exception: continue  # page injoignable ou refusée
        if m: out[url] = m
        if len(out) == PAGES: break
    return nom, out

def test():
    texte = "Accueil. " * 100 + "Building permits fell to 1.21 million in December 2026. " + "Divers. " * 100
    m = morceaux(texte, "Permis de construire", (12, 11))
    assert "1.21 million in December" in m and len(m) <= MORCEAUX * TAILLE + 5
    assert morceaux("Aucun nombre ici.", "Permis", (12, 11)) == ""
    nom, pages = collecter({"nom": "Permis", "sources": ["https://c"]}, 1, 2027, chercher=lambda q: ["https://a", "https://b"],
                           lire=lambda u: 1 / 0 if u == "https://a" else texte)
    assert list(pages) == ["https://b", "https://c"]
    assert lire.__name__ == "lire" and not e.public("http://127.0.0.1:8765/")
    print("ok")

if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        test(); sys.exit()
    t = time.gmtime()
    liste = json.load(open(os.path.join(ICI, "benner_indicateurs.json"), encoding="utf-8"))
    with ThreadPoolExecutor(6) as ex:
        res = dict(ex.map(lambda i: collecter(i, t.tm_mon, t.tm_year), liste))
    lus = sum(bool(v) for v in res.values())
    if not lus:
        sys.exit("aucune page lue : fichier inchangé")
    json.dump({"date": time.strftime("%Y-%m-%d", t), "indicateurs": res}, open(SORTIE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"{lus} indicateurs avec au moins une page sur {len(liste)}")
