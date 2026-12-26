"""Étape 1 : contrôle de couverture de la liste Euronext. Compare, par place, les lignes d'actions connues de Yahoo à celles retenues, et, si
georges/data/euronext_officiel.csv existe (export de la liste officielle depuis live.euronext.com, à déposer à la main), liste les symboles officiels absents de la liste.
Écrit georges/data/couverture.md. Informatif, pas un conseil financier. Ne bloque jamais le run."""
import csv, json, os, sys, time
from yfinance import EquityQuery as Q, screen
import liste_euronext as L

ICI = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ICI, "data")
SUFFIXE = {"Paris": ".PA", "Amsterdam": ".AS", "Bruxelles": ".BR", "Lisbonne": ".LS", "Milan": ".MI", "Oslo": ".OL", "Dublin": ".IR"}

def total_yahoo(ex):
    try: return screen(Q("eq", ["exchange", ex]), size=1).get("total")
    except Exception: return None

def officiel():
    p = os.path.join(DATA, "euronext_officiel.csv")
    if not os.path.exists(p): return None
    txt = open(p, encoding="utf-8-sig", errors="replace").read()
    dial = csv.Sniffer().sniff(txt[:2000], delimiters=";,\t")
    return list(csv.DictReader(txt.splitlines(), dialect=dial))

if __name__ == "__main__":
    liste = json.load(open(os.path.join(ICI, "euronext.json")))
    md = [f"# Couverture de la liste Euronext : {time.strftime('%Y-%m-%d')}", "", "*Informatif, pas un conseil financier. Les lignes Yahoo comprennent aussi obligations, ETP et lignes périmées : l'écart est normal.*", "",
          "| Place | Lignes d'actions chez Yahoo | Retenues | Part |", "|---|---|---|---|"]
    for ex, nom in L.BOURSES.items():
        y, k = total_yahoo(ex), liste["par_bourse"].get(nom, 0)
        md.append(f"| {nom} | {y if y is not None else 'n/d'} | {k} | {f'{k / y:.0%}' if y else 'n/d'} |")
    md += ["", "Milan : Yahoo y range des milliers de certificats et produits structurés parmi les « actions », d'où une part très faible ; la liste lit les 2 000 premières lignes par place, triées par capitalisation.",
           "", f"Total retenu : {len(liste['tickers'])} valeurs (liste du {liste['date']}). Euronext annonce environ 1 800 à 1 900 émetteurs, sans détail par place : la liste officielle est la seule référence exacte."]
    off = officiel()
    if off:
        racines = {t.split(".")[0].upper() for t in liste["tickers"]}
        cle = next((c for c in off[0] if c and c.strip().lower() in ("symbol", "symbole", "ticker")), None)
        if cle:
            manque = sorted({r[cle].strip().upper() for r in off if r.get(cle)} - racines)
            md += ["", f"## Liste officielle : {len(off)} lignes, {len(manque)} symboles absents de notre liste", "", ", ".join(manque[:300]) or "aucun",
                   "", "*Rapprochement par symbole sans suffixe de place : un même symbole peut exister sur deux places, et Yahoo peut le nommer autrement.*"]
        else:
            md += ["", "Fichier officiel présent, mais aucune colonne « Symbol » : rapprochement impossible."]
    else:
        md += ["", "Aucune liste officielle déposée (`georges/data/euronext_officiel.csv`) : pas de rapprochement exact."]
    os.makedirs(DATA, exist_ok=True)
    open(os.path.join(DATA, "couverture.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))
