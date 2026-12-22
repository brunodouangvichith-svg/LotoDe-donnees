# Georges : tri quotidien d'un panier d'actions

Projet distinct des tirages du Loto : tout est dans ce dossier `georges/` et dans le workflow `georges-veille.yml`.

Chaque jour de semaine, `scan_ci.py` trie 126 valeurs (6 de départ et 120 actions Euronext) avec des règles fixes, une simulation de
Monte Carlo et l'espérance de gain après frais, puis écrit `data/scan.json`, `data/scan.md` et `data/actus.md`.

**Informatif : ce n'est pas un conseil financier.** Aucun ordre n'est passé, rien n'est validé par backtest, et les cours viennent
de Yahoo Finance (devise locale, parfois différés). L'analyse par modèle d'IA et les dossiers se font en local et ne sont pas publiés ici.
