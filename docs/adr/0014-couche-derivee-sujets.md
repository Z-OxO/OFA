# ADR-0014 — Une couche dérivée pour la table de sujets

- Date : 2026-12-06
- Statut : accepté (J5, guide FFA)

## Contexte

Sur les 47 576 parties re-simulées, une passe d'analyse (`explore`, `confirm`, une robustesse)
coûte **7 à 11 minutes** sur le serveur. Le guide FFA en demande quelques centaines, soit ~3 jours
de machine. La passe se partage entre deux postes (profil au portable, 8 threads) :

- **la construction de la table de sujets** (4,5 s sur 513 parties) : à chaque passe, elle relit
  toute la re-sim (~1 Md de lignes de `player_ticks`, ~4,3 Md de `borders`, tous les événements),
  et rejoue les fenêtres de la vue `attacks` (2,3 s à elle seule). Les Parquet ne sont pas triés
  par tick, donc duckdb ne peut sauter aucun bloc ;
- **le bootstrap** (1,6 s) : 139 605 grappes × 1 000 tirages = 139,6 M de lignes de tirage, à
  chaque mesure (traité à part, voir « B » plus bas).

Le matériel n'y changerait presque rien. duckdb 2.0.1, compilé avec AVX, contre 1.5.6 (la version
du serveur, sans AVX), mesuré sur la même passe au portable : **×1,3** (construction 3,35 s contre
4,51 s, bootstrap 1,25 s contre 1,59 s, effet identique à la 6e décimale).

## Décision

La table de sujets se construit en deux temps :

1. **`BASE_SQL`** : tout ce qui ne dépend que de (partie, joueur, fenêtre). C'est la partie chère.
   `ofa analyze derive` la calcule **une fois par fenêtre** pour toutes les parties, dans
   `data/derived/subjects/<t0>_<t1>.parquet`, avec une empreinte (`.empreinte`) de la requête et
   de chaque fichier lu (chemin, taille, date).
2. **`FINAL_SQL`** : ce qui dépend de la population analysée (les quartiles `tier_*`, la médiane de
   pression). Il tourne à chaque passe, mais seulement sur les lignes retenues.

`build_subjects` lit la couche si son empreinte est à jour. Sinon il calcule en direct, comme
avant, et le dit sur stderr. Les fenêtres précalculées sont les trois phases plus les fenêtres de
robustesse des pré-inscriptions (`WINDOWS`). Toute autre fenêtre se calcule en direct.

`data/derived/` ne vit ni sous `data/parquet/` (que `normalize` échange en bloc) ni sous
`data/resim/` (incrémental, propriété de `resim`). Il se reconstruit en entier, et son empreinte
dit quand le faire : après une campagne de re-sim, un `rating` ou une normalisation.

Le cache de l'exploration seule (commit 29e0132) disparaît : la couche le remplace.

## Ce que la couche n'est pas

Elle couvre **toutes** les parties, confirmation comprise. C'est une couche de données, comme
`data/resim`, qui contient déjà ces parties : aucun effet n'y est calculé. La garde de la
confirmation reste le journal des lectures (`findings/reads.jsonl`), et une lecture passe toujours
par `confirm`. Le commentaire du cache, qui parlait d'une « lecture hors du journal », allait trop
loin : une copie des données n'est pas une lecture.

## Vérification

`scratch/verifier_derive.py` compare, ligne à ligne, l'ancienne requête unique (commit eaedd56),
le nouveau calcul direct et la couche, pour 5 fenêtres × 2 modes × 3 échantillons. Au portable :
**aucun écart sur les 30 combinaisons**. Construction FFA ]210, 1800] : 4,45 s en direct, 0,10 s
depuis la couche (**×45**). À refaire sur le serveur après le premier `derive`.

## Conséquences

- Une colonne de plus dans `subjects` : `atk_in_raw` (attaques subies, nulle sans attaque). La
  médiane de pression porte sur la valeur brute, comme avant le découpage.
- Ajouter une variable au criblage, c'est modifier `BASE_SQL`. L'empreinte change, donc la couche
  est périmée jusqu'au prochain `derive` : une passe ne lit jamais une couche qui ne correspond
  pas à son code.
- B, le bootstrap, est l'autre moitié du temps. Il fera l'objet d'une décision à part : un
  intervalle analytique, à valider contre le bootstrap avant de changer la méthode de l'ADR-0012.
