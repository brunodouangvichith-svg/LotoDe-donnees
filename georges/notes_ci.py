"""Une note comptable par valeur, sans IA : repères, ratios par exercice, alertes et solidité comptable, calculés à partir du dossier.
Lit georges/dossiers/<TICKER>.md, écrit georges/notes/<TICKER>.md et georges/notes/README.md (tableau trié par solidité).
Usage : python notes_ci.py [TICKER ...]. Informatif, pas un conseil financier. Données Yahoo Finance, non auditées."""
import os, re, sys, time
from comptable import comptable, reperes
import secteur

ICI = os.path.dirname(os.path.abspath(__file__))
SRC, OUT = os.path.join(ICI, "dossiers"), os.path.join(ICI, "notes")
RANG = {"fragile": 0, "à surveiller": 1, "solide": 2}  # les plus risquées d'abord

def note(src, fichier=""):
    titre = src.splitlines()[0].lstrip("# ").strip()
    miseajour = (re.search(r"Mis à jour le ([\d/]+)", src) or [0, "?"])[1]
    _, md, solidite = comptable(src)
    nb = len(re.findall(r"^- (?!aucune alerte)", md.split("## Alertes comptables")[-1].split("Règles")[0], re.M))
    texte = (f"# Note comptable : {titre}\n\n*Calculée par programme, sans IA, à partir du dossier du {miseajour}. Informatif, pas un conseil financier. "
             f"Données Yahoo Finance non auditées, en devise locale.*\n\n**Solidité comptable : {solidite}**\n\n## Repères\n\n"
             + "\n".join(f"- {x}" for x in reperes(src) or ["Aucun chiffre disponible."]) + f"\n\n{md}\n" + (f"\n{secteur.comparer(src, fichier)[1]}\n" if fichier and secteur.comparer(src, fichier)[1] else ""))
    return titre, solidite, nb, texte

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    cibles = [t.replace("^", "") + ".md" for t in sys.argv[1:]] or sorted(f for f in os.listdir(SRC) if f.endswith(".md") and f != "README.md")
    lignes = []
    for f in cibles:
        try:
            titre, solidite, nb, texte = note(open(os.path.join(SRC, f), encoding="utf-8").read(), f)
        except Exception as e:  # un dossier mal formé n'arrête pas les autres
            print(f"{f} : échec ({str(e)[:80]})"); continue
        open(os.path.join(OUT, f), "w", encoding="utf-8").write(texte)
        lignes.append((RANG.get(solidite, 3), f, titre, solidite, nb))
    if not sys.argv[1:]:  # l'index n'est reconstruit que sur une passe complète
        idx = ["| Valeur | Solidité comptable | Alertes |", "|---|---|---|"] + [f"| [{t}]({f}) | {s} | {n} |" for _, f, t, s, n in sorted(lignes)]
        open(os.path.join(OUT, "README.md"), "w", encoding="utf-8").write(
            f"# Notes comptables : {time.strftime('%Y-%m-%d')}\n\n*Calculées sans IA à partir des dossiers. Règles et limites dans chaque note. Informatif, pas un conseil financier. {len(lignes)} valeurs.*\n\n" + "\n".join(idx) + "\n")
    print(len(lignes), "notes écrites")
