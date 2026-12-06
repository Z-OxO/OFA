# Relecture stats-reviewer — attaque-plus-faible-ouverture-ffa (2026-12-06)

**Verdict : RÉTROGRADÉE en niveau C.** L'association est réelle et répliquée (confirmation −0,110
[−0,113 ; −0,107] ; robustesses −0,106 et −0,098 ; joueur contre lui-même −0,092), mais ce n'est
pas un conseil de jeu de niveau A.

Contre-examen du relecteur sur les 513 parties du portable (direction, à reconfirmer au serveur) :

1. **L'état à t0 ne contrôle rien en ouverture.** Au tick 210, `tiles0` vaut 52 pour la moitié
   centrale des joueurs, `troops0` = 27 692 pour au moins 90 %, et corr(tiles0, rank_pct) = −0,003.
   `tier_state0` découpe des ex æquo. Le contrôle réel se réduit au rating, à la taille et au commit.
2. **Le comportement mesure surtout la force.** `rapport_force` a l'armée de l'attaquant au
   numérateur. Placebo sans choix (« armée au-dessus de la médiane au moment des attaques ») :
   −0,117 [−0,131 ; −0,105], le même effet. Stratifier sur `tiles1` (borne basse, en partie
   médiateur) : −0,035.
3. **Le choix ne produit rien à opportunité égale.** Stratifier sur le meilleur rapport disponible
   (armée / voisin humain le plus faible) : −0,053. Choisir le voisin le plus faible, chez les
   joueurs qui avaient au moins deux voisins humains : −0,010 [−0,028 ; +0,003].
4. **Le contraste change le sens.** « ≥ 1 » contre « aucune attaque sur un humain » : −0,052 ;
   « < 1 » contre « aucune » : +0,051. La moitié de l'effet dit « attaquer plus fort que soi coûte ».
5. **Les critères du niveau A (`_niveau`) ne peuvent pas voir ce biais** : une confusion qui
   change d'une partie à l'autre passe le signe par tranche, par map et chez un même joueur.

Écartés par le relecteur : les reports de fusion (−0,098 sans fusion), la redondance avec le
nombre d'attaques (−0,104), la survie à t1 (qui pousse vers zéro).

**Énoncé honnête (niveau C, descriptif)** : « En FFA, entre 0:21 et 3:00, les joueurs dont les
attaques sur des humains partent avec plus de troupes que leur cible finissent mieux classés
(environ −0,11 de rang normalisé), et ceux qui attaquent des humains plus forts qu'eux finissent
moins bien que ceux qui n'en attaquent aucun. Cet écart reflète surtout la situation (grosse
armée, voisins affaiblis) : à opportunité égale, choisir le voisin le plus faible plutôt qu'un
autre ne s'accompagne d'aucun gain mesurable. »

Non vérifié : 4 exemples sur 5 (absents des données du portable).
