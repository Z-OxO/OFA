# ADR-0016 — La situation au moment de la décision, et un niveau de preuve fixé par la relecture

- Date : 2026-12-06
- Statut : accepté (décision de l'utilisateur, après la première relecture du guide FFA)
- Amende : ADR-0012 (critères du niveau A), ADR-0015 (méthode des vérifications d'une fiche)

## Contexte

La première fiche du guide FFA, `attaque-plus-faible-ouverture-ffa`, a été calculée au niveau A :
confirmée, cohérente par tranche de niveau et par map, et chez un même joueur. La relecture de
stats-reviewer l'a rétrogradée en C (`findings/relectures/attaque-plus-faible-ouverture-ffa.md`).
Deux défauts de méthode, qui touchent toutes les fiches :

1. **En ouverture, l'état à t0 = 210 ne contrôle rien.** Presque tous les joueurs ont 52 tuiles
   et 27 692 troupes, et corr(tiles0, rang) = −0,003. « À état de départ égal » y était creux.
2. **Les critères du niveau A ne voient pas une confusion qui change d'une partie à l'autre**
   (grosse armée, voisins affaiblis). Elle passe le signe par tranche, par map et chez un même
   joueur. Pour cette fiche, à opportunité égale, le choix de la cible ne rapporte rien
   (−0,010 [−0,028 ; +0,003]), alors que l'association vaut −0,11.

## Ce que la mesure a dit sur les remèdes génériques

Au portable (513 parties), sur cinq hypothèses, en ajoutant une strate aux strates pré-inscrites :

| contrôle ajouté | attaque-plus-faible | beaucoup-de-villes | engage-ses-troupes | commerce-milieu | defense-tot |
| --- | --- | --- | --- | --- | --- |
| aucun | −0,106 | −0,114 | −0,109 | −0,087 | +0,054 |
| territoire à mi-fenêtre (déciles) | −0,093 | −0,097 | −0,085 | −0,052 | +0,040 |
| armée à mi-fenêtre (déciles) | −0,105 | −0,114 | −0,106 | −0,061 | +0,052 |
| territoire en fin de fenêtre | −0,035 | −0,031 | −0,024 | −0,022 | −0,003 |

À mi-fenêtre, les effets bougent peu. En fin de fenêtre, ils perdent ~70 %. Mais ce contrôle est
trop sévère, parce que ce territoire est en partie l'effet du comportement : c'est une borne basse.
Surtout, **aucun contrôle générique n'aurait attrapé le cas relu**. Il survit même à la borne
basse. Seule une analyse propre à l'hypothèse (l'opportunité disponible) l'a fait tomber.

## Décision

1. **Deux contrôles de situation dans chaque fiche.** `situation_mi_fenetre` ajoute les déciles
   de territoire au tick `tick_milieu(t0, t1)` (1 000 en ouverture). `borne_basse_territoire_final`
   ajoute les déciles de territoire à t1. Ajouts à la couche dérivée : `tiles_mid`, `troops_mid`.
   Ajouts aux strates finales : `tier_mid`, `tier_fin`.
2. **Le code ne calcule qu'un plafond** (`niveau_plafond`) :
   - C si l'effet ne survit pas à mi-fenêtre (signe changé ou IC contenant zéro) ;
   - A seulement s'il survit aussi à la borne basse, avec en plus le joueur contre lui-même à
     taille de partie égale (strates `public_id`, `tier_size`), IC hors de zéro ;
   - B sinon.
3. **Le niveau publié (`niveau_preuve`) est fixé par la relecture de stats-reviewer.** Les
   verdicts vivent dans `findings/relectures/niveaux.json` (niveau, énoncé réécrit, lien vers la
   relecture) et sont réappliqués à chaque régénération. Sans verdict, la fiche dit « en attente
   de relecture ». L'énoncé pré-inscrit reste dans `enonce_preinscrit`.
4. **Les vérifications d'une fiche prennent l'intervalle analytique** (robustesse, tranches,
   maps, joueur contre lui-même, situation). Les lectures d'exploration et de confirmation gardent
   le bootstrap. Une fiche passe de ~12 min 40 à quelques minutes au serveur.
5. **Les limites d'une fiche d'ouverture le disent** : l'état à t0 n'y contrôle rien, et le
   contrôle réel est la situation à mi-fenêtre.

## Conséquences

- Les 82 confirmations restent valides en tant qu'associations. Ce qui change, c'est ce qu'on a
  le droit d'en dire.
- La couche dérivée doit être recalculée (nouvelles colonnes dans `BASE_SQL`).
- La relecture devient le goulot. Elle se fera des effets les plus forts aux plus faibles.
