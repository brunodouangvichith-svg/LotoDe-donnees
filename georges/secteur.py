"""Comparaison au secteur, sans IA : médiane de chaque ratio sur les dossiers GitHub de la même industrie (sinon du même secteur).
Les médianes viennent des seuls dossiers publiés ; normes comptables et exercices ne sont pas harmonisés. Informatif, pas un conseil financier."""
import functools, os, re, statistics
import comptable

SRC, MIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dossiers"), 5  # taille minimale du groupe de comparaison (hors la société)
PCT = ("Marge opérationnelle", "Marge nette", "ROE", "Autonomie financière")
RATIOS = PCT + ("Liquidité générale", "Dette nette / EBITDA")

def derniers(src):
    """Ratios du dernier exercice (mêmes définitions que comptable.py) + secteur et industrie ; None sans états financiers."""
    annees, d, secteur = comptable.lire(src)
    if not annees: return None
    v = lambda nom: (d.get(nom) or [None])[0]
    div = lambda a, b: None if a is None or b in (None, 0) else a / b
    dn = v("Dette nette")
    if dn is None and v("Dette brute") is not None and v("Trésorerie") is not None: dn = v("Dette brute") - v("Trésorerie")
    banque = secteur == "Financial Services"  # liquidité, endettement et autonomie n'y ont pas le même sens
    r = {"Marge opérationnelle": div(v("Résultat opérationnel"), v("Chiffre d'affaires")), "Marge nette": div(v("Résultat net"), v("Chiffre d'affaires")),
         "ROE": div(v("Résultat net"), v("Capitaux propres"))}
    if not banque:
        r.update({"Autonomie financière": div(v("Capitaux propres"), v("Total actif")), "Liquidité générale": div(v("Actif courant"), v("Passif courant")),
                  "Dette nette / EBITDA": div(dn, v("EBITDA")) if (v("EBITDA") or 0) > 0 else None})  # un EBITDA négatif ne se divise pas
    ind = (re.search(r"^- Industrie : (.+)$", src, re.M) or [0, ""])[1]
    return {"secteur": secteur, "industrie": ind, "ratios": r, "exercice": annees[0]}

@functools.cache
def univers():
    out = {}
    for f in os.listdir(SRC) if os.path.isdir(SRC) else []:
        if f.endswith(".md") and f != "README.md":
            try: x = derniers(open(os.path.join(SRC, f), encoding="utf-8").read())
            except OSError: continue
            if x: out[f] = x
    return out

def comparer(src, fichier):
    """(texte pour le modèle, section Markdown) ; deux chaînes vides si la société ou son groupe est inconnu."""
    me = derniers(src)
    if not me: return "", ""
    autres = [x for f, x in univers().items() if f != fichier]
    lignes, texte = [], []
    for nom in RATIOS:
        val = me["ratios"].get(nom)
        if val is None: continue
        for niveau in ("industrie", "secteur"):
            cle = me[niveau]
            vals = [x["ratios"][nom] for x in autres if cle and x[niveau] == cle and x["ratios"].get(nom) is not None]
            if len(vals) >= MIN: break
        else: continue
        med, n = statistics.median(vals), len(vals) + 1
        rang = 1 + sum(x > val for x in vals)
        fmt = (lambda x: f"{x:.1%}") if nom in PCT else (lambda x: f"{round(x, 2) or 0:.2f}")  # évite « -0.00 »
        pos = "au-dessus de la médiane" if val > med else "en dessous de la médiane" if val < med else "égale à la médiane"
        groupe = f"{cle} ({niveau}, {len(vals)} autres sociétés)"
        lignes.append(f"| {nom} | {fmt(val)} | {fmt(med)} | {pos} | {rang}e sur {n} | {groupe} |")
        texte.append(f"{nom} {me['exercice']} : {fmt(val)} ; médiane du groupe {fmt(med)} ; {pos} ; rang {rang} sur {n} (1 = valeur la plus élevée) ; groupe : {groupe}")
    if not lignes: return "", ""
    md = ("## Comparaison au secteur (calculée par programme, sans IA)\n\n"
          f"| Ratio ({me['exercice']}) | Société | Médiane du groupe | Position | Rang (1 = plus élevé) | Groupe de comparaison |\n|---|---|---|---|---|---|\n" + "\n".join(lignes)
          + f"\n\nMédianes calculées sur les dossiers GitHub d'autres sociétés cotées sur Euronext : normes comptables et dates d'exercice non harmonisées, groupes parfois petits. Informatif, pas un conseil financier.")
    return "COMPARAISON AU SECTEUR (médianes calculées par programme sur des sociétés du dossier GitHub ; ne cite que ces chiffres) :\n" + "\n".join(texte), md

if __name__ == "__main__":
    u = univers(); print(len(u), "sociétés avec états financiers")
    for f in ("AALB.AS.md", "BNP.PA.md", "UCB.BR.md"):
        t, md = comparer(open(os.path.join(SRC, f), encoding="utf-8").read(), f)
        print(f, "\n", md or "(aucune comparaison)", "\n")
