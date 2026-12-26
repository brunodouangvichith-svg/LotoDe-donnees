"""Écrit historique_site/presse.json (pronostics de presse du Quinté) à partir d'un fichier d'entrée.

Usage : python3 presse_turf.py entree.json
entree = {"date": "AAAA-MM-JJ", "releve": "JJ/MM vers H h", "source": {"nom": ..., "url": ...},
          "titres": [{"nom": ..., "nums": [8 numéros]}]}
Seuls les noms des titres et leurs numéros sont gardés.
"""
import datetime as dt
import json
import sys
from pathlib import Path

e = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
dt.date.fromisoformat(e["date"])
assert e["source"]["url"].startswith("https://")
titres, pts, cit = [], {}, {}
for t in e["titres"]:
    nums = [int(n) for n in t["nums"]]
    if len(nums) != 8 or len(set(nums)) != 8 or not all(1 <= n <= 20 for n in nums):
        print("écarté :", t["nom"], nums)
        continue
    titres.append({"nom": str(t["nom"])[:60], "nums": nums})
    for i, n in enumerate(nums):
        pts[n] = pts.get(n, 0) + 8 - i
        cit[n] = cit.get(n, 0) + 1
assert titres, "aucun titre valable"
synthese = [{"num": n, "points": pts[n], "citations": cit[n]} for n in sorted(pts, key=lambda n: (-pts[n], n))[:8]]
sortie = {"date": e["date"], "releve": str(e["releve"])[:30], "total": len(titres), "synthese": synthese,
          "titres": titres, "sources": [{"nom": str(e["source"]["nom"])[:80], "url": e["source"]["url"]}]}
Path(__file__).with_name("historique_site").joinpath("presse.json").write_text(
    json.dumps(sortie, ensure_ascii=False), encoding="utf-8")
print(len(titres), "titres ;", [h["num"] for h in synthese])
