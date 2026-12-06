# ADR-0015 — Un intervalle analytique pour le criblage, le bootstrap pour tout ce qui se publie

- Date : 2026-12-06
- Statut : accepté (décision de l'utilisateur, guide FFA)
- Amende : ADR-0012, pour le seul criblage

## Contexte

Une fois la table de sujets précalculée (ADR-0014), le bootstrap de l'ADR-0012 est devenu le
goulot. 139 605 grappes × 1 000 tirages font 139,6 M de lignes de tirage par mesure, soit **18 à
262 s** par mesure au serveur. Le criblage du guide FFA compte 47 candidats × 4 mesures × 3 phases :
**~8 h**, même à 200 tirages.

## La mesure qui fonde la décision

`variance_analytique` linéarise l'estimateur stratifié (poids ATT) et prend une variance robuste
par grappe : une passe sur les cellules, au lieu de grappes × tirages. `scratch/comparer_ic.py` l'a
confrontée au bootstrap (1 000 tirages) sur les 13 pré-inscriptions, exploration seule, 47 576
parties (`findings/methode/comparer_ic-2026-12-06.json`) :

| | valeur |
| --- | --- |
| écart-type analytique / bootstrap | **0,959 à 1,048** sur les 13 |
| temps | **0,09 à 0,26 s**, contre 18 à 262 s |
| effets recalculés depuis la couche dérivée | identiques aux explorations commitées (12/12 ; le rodage n'a jamais été refait sur les nouvelles données) |

S'y ajoutent les tests synthétiques (`test_variance_analytique_concorde_avec_le_bootstrap` :
0,994 et 0,986) et le contrôle négatif du criblage au portable avec l'analytique : 0 placebo non
nul sur 24.

Le seul écart vu en route (0,68 pour alliance-milieu-ffa, au portable sur 513 parties) venait du
petit échantillon : sur 47 576 parties, la même hypothèse donne 0,986. Le cas limite connu de la
linéarisation reste celui des strates pauvres en témoins.

## Décision

- **Criblage** : intervalle analytique (`methode: analytique` dans chaque ligne). Le criblage
  classe des candidats et ne publie aucune p-valeur. Une erreur d'intervalle de 5 % n'y change
  pas l'ordre des candidats.
- **Explorations, confirmations, robustesses, fiches** : le bootstrap de l'ADR-0012, inchangé.
  Les lectures publiables gardent la méthode avec laquelle les 12 premières ont été faites.

## Conséquences

- Le criblage passe d'environ 8 h à quelques minutes au serveur. Au portable : 192 mesures en 11 s.
- L'option `--draws` ne sert plus au criblage.
- Le même outil donne, pour presque rien, l'intervalle avec la PARTIE comme grappe. Sur les 13
  hypothèses, le rapport partie/joueur va de 0,79 à 1,28. Seule `attaque-humain-tot-ffa` s'élargit
  (×1,28), et sa fiche devra le dire. Choisir la grappe d'une future pré-inscription est une
  décision à part, que cet ADR ne prend pas.
