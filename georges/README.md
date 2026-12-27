# Georges : collecte de données publiques

Projet distinct des tirages du Loto. Ce dossier ne contient que des **données** et le code qui les collecte. L'analyse, les règles, les modèles et les connaissances de Georges restent sur une machine locale et ne sont pas publiés ici.

| Donnée | Fichier | Rythme | Workflow |
|---|---|---|---|
| Liste des actions Euronext et contrôle de couverture | `euronext.json`, `data/couverture.md` | chaque lundi | `georges-donnees.yml` |
| Un dossier économique par valeur (états financiers, résultats trimestriels, actualités, extraits web) | `dossiers/` | chaque lundi | `georges-donnees.yml` |
| Historique des prix de chaque valeur | `prix/` | jours de semaine à 18 h 30 UTC | `georges-prix.yml` |
| Publications récentes sur l'analyse financière et technique, les normes et la réglementation | `data/veille_savoir.*` | chaque dimanche | `georges-savoir.yml` |
| Nouvelles lois et contraintes pour l'entreprise (gestion, stratégie, contrats), tri par mots-clés de flux officiels | `data/veille_juridique.*` | chaque jour à 6 h 30 UTC | `georges-juridique.yml` |

Sources : Yahoo Finance (cours et états financiers, devise locale, parfois différés ou incomplets) et DuckDuckGo (actualités, extraits) ; vie-publique.fr, service-public.gouv.fr, economie.gouv.fr, CNIL, Office des publications de l'UE et Journal officiel (données ouvertes DILA : lois, ordonnances, décrets numérotés et arrêtés liés à un thème) (veille juridique, à vérifier sur le texte source : ce n'est pas un avis juridique).
**Informatif : ce n'est pas un conseil financier.** Aucun ordre n'est passé.
