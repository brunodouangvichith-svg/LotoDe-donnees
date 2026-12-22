"""Calcul comptable sans IA à partir d'un dossier Markdown de Georges : ratios par exercice, alertes, solidité comptable.
Une seule source : copie identique dans le dépôt GitHub (georges/comptable.py) et dans le projet local. Informatif, pas un conseil financier."""
import re


def num(v):
    try: return float(v.replace(",", ""))
    except ValueError: return None

def lire(src):
    """Tableau des états financiers du dossier -> (années, {libellé: [valeur ou None par année]}, secteur). Sans les ratios que le dossier recalcule."""
    secteur = (re.search(r"^- Secteur : (.+)$", src, re.M) or [0, ""])[1]
    bloc = src.split("## États financiers", 1)[-1].split("## Actualités", 1)[0].split("Ratios calculés")[0]
    annees, d = [], {}
    for l in bloc.splitlines():
        c = [x.strip() for x in l.strip().strip("|").split("|")]
        if not l.startswith("|") or c[0].startswith("---"): continue
        if c[0] == "(millions)": annees = c[1:]
        elif annees and len(c) == len(annees) + 1: d[c[0]] = [num(x) for x in c[1:]]
    return annees, d, secteur

def comptable(src):
    """Ratios par exercice, alertes et solidité comptable, calculés sans IA. Retourne (texte pour le modèle, section Markdown, solidité)."""
    annees, d, secteur = lire(src)
    n = len(annees)
    if not n:
        return "SOLIDITÉ COMPTABLE : non évaluable (données insuffisantes)\n\nAucun état financier dans le dossier.", "## Ratios et alertes\n\nNon disponibles : aucun état financier pour ce titre (indice, crypto ou société non couverte).", "non évaluable (données insuffisantes)"
    v = lambda nom, i: d.get(nom, [None] * n)[i] if i < n else None
    div = lambda a, b: None if a is None or b in (None, 0) else a / b
    banque = secteur == "Financial Services"  # liquidité, endettement et goodwill n'y ont pas le même sens
    def dnette(i):
        x = v("Dette nette", i)
        if x is None and v("Dette brute", i) is not None and v("Trésorerie", i) is not None: x = v("Dette brute", i) - v("Trésorerie", i)
        return x
    R = {"Marge opérationnelle": lambda i: div(v("Résultat opérationnel", i), v("Chiffre d'affaires", i)),
         "Marge nette": lambda i: div(v("Résultat net", i), v("Chiffre d'affaires", i)),
         "ROE": lambda i: div(v("Résultat net", i), v("Capitaux propres", i)),
         }
    if not banque:
        R.update({"Autonomie financière (capitaux propres / actif)": lambda i: div(v("Capitaux propres", i), v("Total actif", i)),
                  "Conversion (flux d'exploitation / résultat net)": lambda i: div(v("Flux d'exploitation", i), v("Résultat net", i)),
                  "Free cash flow / résultat net": lambda i: div(v("Free cash flow", i), v("Résultat net", i)),
                  "Liquidité générale": lambda i: div(v("Actif courant", i), v("Passif courant", i)),
                  "Dette nette / EBITDA": lambda i: div(dnette(i), v("EBITDA", i)),
                  "Goodwill / capitaux propres": lambda i: div(v("Goodwill", i), v("Capitaux propres", i))})
    fmt = lambda nom, x: "n/d" if x is None else f"{x:.1%}" if nom in ("Marge opérationnelle", "Marge nette", "ROE", "Autonomie financière (capitaux propres / actif)", "Goodwill / capitaux propres") else f"{x:.2f}"
    ratios = {nom: [f(i) for i in range(n)] for nom, f in R.items()}
    ca = d.get("Chiffre d'affaires", [])
    A = []
    if len(ca) >= 3 and None not in ca[:3] and ca[0] < ca[1] < ca[2]: A.append("chiffre d'affaires en baisse deux exercices de suite")
    mo = ratios["Marge opérationnelle"]
    if len(mo) >= 3 and mo[0] is not None and mo[-1] is not None and mo[0] < mo[-1] - 0.03: A.append(f"marge opérationnelle en recul de {(mo[-1] - mo[0]) * 100:.1f} points sur la période")
    if (v("Résultat net", 0) or 0) < 0: A.append("résultat net négatif au dernier exercice")
    if (v("Capitaux propres", 0) or 1) < 0: A.append("capitaux propres négatifs")
    rn = d.get("Résultat net", [])
    if len(rn) > 1 and rn[0] is not None and rn[1] and rn[1] > 0 and rn[0] / rn[1] - 1 < -0.15: A.append(f"résultat net en baisse de {abs(rn[0] / rn[1] - 1):.0%} sur un an")
    d0, d1 = dnette(0), dnette(1)
    if not banque and d0 is not None and d1 and d1 > 0 and d0 / d1 - 1 > 0.5: A.append(f"dette nette en hausse de {d0 / d1 - 1:.0%} sur un an")
    if not banque and (v("Free cash flow", 0) or 0) < 0: A.append("free cash flow négatif au dernier exercice")
    cv = ratios.get("Conversion (flux d'exploitation / résultat net)", [])
    if len(cv) >= 2 and all(x is not None and x < 0.8 and (v("Résultat net", i) or 0) > 0 for i, x in enumerate(cv[:2])): A.append("flux d'exploitation inférieur à 80 % du résultat net deux exercices de suite")
    if not banque:
        if (ratios["Liquidité générale"][0] or 9) < 1: A.append(f"liquidité générale sous 1 ({ratios['Liquidité générale'][0]:.2f})")
        if (ratios["Dette nette / EBITDA"][0] or 0) > 3 and (v("EBITDA", 0) or 0) > 0: A.append(f"dette nette supérieure à 3 fois l'EBITDA ({ratios['Dette nette / EBITDA'][0]:.2f})")
        if (ratios["Goodwill / capitaux propres"][0] or 0) > 0.5: A.append(f"goodwill supérieur à la moitié des capitaux propres ({ratios['Goodwill / capitaux propres'][0]:.0%})")
    cles = sum(v(k, 0) is not None for k in ("Chiffre d'affaires", "Résultat net", "Capitaux propres"))
    solidite = "non évaluable (données insuffisantes)" if cles < 2 else "solide" if len(A) <= 1 else "à surveiller" if len(A) <= 3 else "fragile"
    chiffres = [f"| (millions) | {' | '.join(annees)} |", "|---|" + "---|" * n] + [f"| {k} | {' | '.join('n/d' if x is None else f'{x:,.0f}' for x in xs)} |" for k, xs in d.items()]
    rat = [f"| Ratio | {' | '.join(annees)} |", "|---|" + "---|" * n] + [f"| {k} | {' | '.join(fmt(k, x) for x in xs)} |" for k, xs in ratios.items()]
    note_banque = "\n\nAutonomie financière, trésorerie, liquidité, endettement et goodwill ne sont pas évalués : ils n'ont pas le même sens pour un établissement financier." if banque else ""
    al = "\n".join(f"- {a}" for a in A) if A else "- aucune alerte sur les règles appliquées"
    pour_modele = f"SOLIDITÉ COMPTABLE : {solidite}\n\nCHIFFRES :\n" + "\n".join(chiffres) + "\n\nRATIOS CALCULÉS :\n" + "\n".join(rat) + f"\n\nALERTES :\n{al}"
    md = "## Ratios (calculés par programme, sans IA)\n\n" + "\n".join(rat) + note_banque + f"\n\n## Alertes comptables\n\n{al}\n\nRègles : CA en baisse 2 ans, résultat net en baisse de plus de 15 % ou dette nette en hausse de plus de 50 % sur un an, marge opérationnelle en recul de plus de 3 points, résultat net ou free cash flow négatif, capitaux propres négatifs, conversion en trésorerie sous 80 %, liquidité sous 1, dette nette au-delà de 3 EBITDA, goodwill au-delà de 50 % des capitaux propres. Seuils usuels, non validés par backtest."
    return pour_modele, md, solidite


def reperes(src):
    """Quelques repères en phrases, tirés des seuls chiffres du dossier (sans IA)."""
    annees, d, secteur = lire(src)
    L = []
    fiche = lambda nom: (re.search(rf"^- {nom} : (.+)$", src, re.M) or [0, ""])[1]
    if secteur: L.append(f"Secteur : {secteur}" + (f", industrie : {fiche('Industrie')}" if fiche("Industrie") else "") + (f", pays : {fiche('Pays')}" if fiche("Pays") else "") + ".")
    def serie(nom, label):
        xs = d.get(nom)
        if xs and xs[0] is not None:
            var = f" ({xs[0] / xs[1] - 1:+.1%} sur un an)".replace(".", ",") if len(xs) > 1 and xs[1] else ""
            L.append(f"{label} {annees[0]} : {xs[0]:,.0f}".replace(",", " ") + f" millions{var}.")
    for nom in ("Chiffre d'affaires", "Résultat net") + (() if secteur == "Financial Services" else ("EBITDA", "Dette nette", "Free cash flow")):
        serie(nom, nom)
    return L
