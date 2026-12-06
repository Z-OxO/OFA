"""Tests de la METHODE (J5), sur donnees synthetiques dont on connait la verite.

La SPEC l'exige : un effet plante doit etre retrouve, et un effet qui ne vient que du niveau des
joueurs doit etre rejete. Ces deux tests ne touchent aucune vraie partie : ils testent
l'estimateur, pas les donnees. Le pendant sur vraies donnees est le controle negatif du criblage.
"""

import json
import random
from pathlib import Path

import duckdb
import pytest

from ofa import analyze
from ofa.config import Config

CFG = Config(
    data_dir=Path("/nonexistent"),
    rate=1.0,
    concurrency=1,
    contact="x",
    timeout=1.0,
    max_consecutive_errors=1,
)


def _table(con, rows):
    """Une table de sujets synthetique : les 5 colonnes que l'estimateur regarde."""
    con.execute("""
        create table subjects (
            game_id varchar, public_id varchar, tier_rating integer, b integer, y double
        )
    """)
    con.executemany("insert into subjects values (?, ?, ?, ?, ?)", rows)


def _mesure(con, draws=400):
    return analyze.measure(
        con,
        comportement="b = 1",
        resultat="y",
        grappe="public_id",
        strates=("tier_rating",),
        draws=draws,
    )


def test_effet_plante_retrouve():
    """Effet vrai = +0,10, pose sur un bruit et sur un effet de niveau trois fois plus gros."""
    rng = random.Random(1)
    rows = []
    for j in range(1200):  # des joueurs, pas des lignes : 1200 joueurs x ~3 parties
        tier = 1 + j % 4
        for g in range(3):
            b = 1 if rng.random() < 0.5 else 0
            y = 0.3 * tier + 0.10 * b + rng.gauss(0, 0.2)
            rows.append((f"g{g}", f"p{j}", tier, b, y))
    con = duckdb.connect()
    _table(con, rows)
    r = _mesure(con)
    assert r["n"] == len(rows)
    assert r["joueurs"] == 1200  # la grappe est le joueur, pas la ligne
    assert r["ic95"][0] < 0.10 < r["ic95"][1], r
    assert r["ic95"][0] > 0, r  # et l'effet est bien detecte comme non nul
    assert abs(r["effet"] - 0.10) < 0.02, r


def test_effet_du_seul_niveau_rejete():
    """Le comportement n'agit PAS : seul le niveau agit, et il pousse aussi au comportement.

    C'est le piege central de la SPEC ("les bons joueurs font beaucoup de choses en meme temps").
    Sans stratification, l'ecart brut est enorme ; avec, l'estimateur doit rendre zero.
    """
    rng = random.Random(2)
    rows = []
    for j in range(1200):
        tier = 1 + j % 4
        for g in range(3):
            b = 1 if rng.random() < 0.15 + 0.25 * tier else 0  # les bons le font plus
            y = 0.5 * tier + rng.gauss(0, 0.2)  # mais y ne depend QUE du niveau
            rows.append((f"g{g}", f"p{j}", tier, b, y))
    con = duckdb.connect()
    _table(con, rows)

    brut = con.execute(
        "select avg(y) filter (where b = 1) - avg(y) filter (where b = 0) from subjects"
    ).fetchone()[0]
    assert brut > 0.4, brut  # le test a des dents : l'association naive est massive

    r = _mesure(con)
    assert r["ic95"][0] <= 0 <= r["ic95"][1], r  # ... et l'estimateur la rejette
    assert abs(r["effet"]) < 0.03, r


def test_grappe_sur_le_joueur_elargit_l_intervalle():
    """Un meme joueur dans 10 parties n'apporte pas 10 observations independantes.

    Le comportement est une HABITUDE (constante chez un joueur) et le joueur a son propre niveau :
    c'est la situation reelle, et celle ou compter des lignes mentirait. Memes donnees, meme
    effet : seule la grappe change, et l'IC doit s'elargir quand on tire des joueurs entiers.
    (Si le comportement variait au hasard A L'INTERIEUR de chaque joueur, l'effet du joueur
    s'annulerait dans la grappe et l'IC se resserrerait : mesure faite, direction inverse.)
    """
    rng = random.Random(3)
    rows = []
    for j in range(200):
        biais = rng.gauss(0, 0.5)  # l'effet propre du joueur, partage par ses 10 parties
        b = 1 if rng.random() < 0.5 else 0  # son habitude, la meme dans les 10
        for g in range(10):
            rows.append((f"g{g}", f"p{j}", 1, b, 0.1 * b + biais + rng.gauss(0, 0.1)))
    con = duckdb.connect()
    _table(con, rows)

    par_joueur = _mesure(con)
    con.execute("alter table subjects add column ligne varchar")
    con.execute("update subjects set ligne = public_id || game_id")
    par_ligne = analyze.measure(
        con, comportement="b = 1", resultat="y", grappe="ligne", strates=("tier_rating",), draws=400
    )
    largeur = lambda r: r["ic95"][1] - r["ic95"][0]  # noqa: E731
    assert largeur(par_joueur) > largeur(par_ligne), (par_joueur, par_ligne)


def test_strate_sans_les_deux_bras_est_ecartee():
    """Une strate ou personne n'a le comportement n'apporte aucune comparaison."""
    rows = [("g", f"p{i}", 1, i % 2, 1.0 + (i % 2)) for i in range(400)]
    rows += [("g", f"q{i}", 2, 0, 50.0) for i in range(400)]  # tier 2 : un seul bras
    con = duckdb.connect()
    _table(con, rows)
    r = _mesure(con)
    assert r["strates"] == 1, r
    assert abs(r["effet"] - 1.0) < 0.001, r  # la strate muette ne tire pas l'effet vers 50


def test_fenetre_hors_multiple_de_dix_refusee():
    """L'etat n'est echantillonne qu'aux multiples de 10 ticks : le reste joint le vide."""
    with pytest.raises(SystemExit):
        analyze.build_subjects(None, t0=202, t1=1800, population="true", sample="tout")


def test_deuxieme_lecture_de_confirmation_refusee(tmp_path):
    """Une hypothese = une lecture. La regle est dans le code, pas dans la bonne volonte."""
    (tmp_path / "findings").mkdir()
    (tmp_path / "findings" / "reads.jsonl").write_text(
        json.dumps({"hypothese": "h1", "quand": "2026-11-22T10:00:00+0100", "sha_prereg": "abc"})
        + "\n"
    )
    spec = analyze.Spec(
        id="h1",
        enonce="peu importe",
        comportement="b = 1",
        resultat="rank_pct",
        sens_attendu="-",
        t0=210,
        t1=1800,
        controle="t0",
        population="true",
    )
    with pytest.raises(SystemExit, match="REFUSE"):
        analyze.confirm(CFG, tmp_path, spec, draws=10)
    assert len(analyze.reads(tmp_path)) == 1  # et rien n'a ete ajoute au journal


def test_benjamini_hochberg():
    # Cas classique : 4 p-valeurs, m/rang applique puis rendu monotone.
    assert [round(x, 4) for x in analyze.bh([0.01, 0.02, 0.03, 0.04])] == [0.04, 0.04, 0.04, 0.04]
    assert [round(x, 4) for x in analyze.bh([0.001, 0.5])] == [0.002, 0.5]
    assert analyze.bh([0.6]) == [0.6]


def test_deux_mesures_identiques_rendent_le_meme_chiffre():
    """La meme commande doit rendre le meme nombre. Deux fois, ca n'a pas ete le cas.

    1. `ntile` et le rang final tranchaient leurs ex aequo dans l'ordre de lecture des Parquet ;
    2. `random()` dans une requete parallelisee ne consomme pas sa graine dans un ordre stable.
    Resultat mesure avant correction : -0,05504 / -0,05298 / -0,05285 pour la meme commande.
    """
    rng = random.Random(7)
    rows = []
    for j in range(600):
        tier = 1 + j % 4
        for g in range(2):
            b = 1 if rng.random() < 0.5 else 0
            # Beaucoup d'ex aequo exacts, comme le rating a 1500 et les rangs partages.
            rows.append((f"g{g}", f"p{j}", tier, b, float(rng.randint(0, 3))))
    con = duckdb.connect()
    _table(con, rows)
    a = _mesure(con)
    b = _mesure(con)
    # A 1e-9 pres, et pas au bit pres : DuckDB somme les doubles en parallele, donc l'ordre des
    # additions varie et le dernier chiffre de la mantisse avec lui (mesure : 1e-16 d'ecart). Ce
    # qu'on exige, c'est qu'aucun CHOIX du code ne depende d'un ordre de lecture.
    assert abs(a["effet"] - b["effet"]) < 1e-9, (a["effet"], b["effet"])
    assert abs(a["ic95"][0] - b["ic95"][0]) < 1e-9, (a["ic95"], b["ic95"])
    assert abs(a["ic95"][1] - b["ic95"][1]) < 1e-9, (a["ic95"], b["ic95"])
    assert a["p"] == b["p"]
    assert a["strates"] == b["strates"] and a["joueurs"] == b["joueurs"]


def test_vue_attacks_pourcentage_sur_une_vraie_sequence():
    """Les evenements de cy8VwckqV3, joueur 1, ticks 320-520 : il joue a 15 % tout du long.

    Trois pieges a la fois : chaque attaque sur la terre neutre FUSIONNE avec la precedente (le
    depart emporte le reste de l'ancienne), deux departs tombent apres le meme echantillon (le
    stock est deja entame), et un debarquement n'engage pas de troupes au moment ou il arrive.
    """
    con = duckdb.connect()
    con.execute("""create table events (game_id varchar, tick integer, kind varchar, a integer,
        b integer, troops bigint, front integer, tile bigint, flag boolean)""")
    con.execute("""create table player_ticks (game_id varchar, tick integer, small_id integer,
        troops bigint, tiles integer, gold bigint)""")
    con.execute("create table players (game_id varchar, small_id integer, player_type varchar)")
    g = "cy8VwckqV3"
    ev = [
        (327, "attack_end", 1, 0, 508, 53, None, False),
        (327, "attack_start", 1, 0, 10542, 34, None, None),
        (352, "attack_end", 1, 0, 3814, 48, None, False),
        (352, "attack_start", 1, 0, 14457, 40, None, None),
        (511, "attack_end", 1, 0, 1533, 70, None, False),
        (511, "attack_start", 1, 0, 22297, 51, None, None),
        (514, "attack_end", 1, 0, 21457, 51, None, False),
        (514, "attack_start", 1, 0, 39155, 45, None, None),
        (516, "attack_end", 1, 0, 38755, 46, None, False),
        (516, "attack_start", 1, 0, 54054, 41, None, None),
        (518, "attack_start", 1, 2, 9000, 12, 777, None),  # debarquement sur le joueur 2
    ]
    con.executemany("insert into events values (?, ?, ?, ?, ?, ?, ?, ?, ?)", [(g, *e) for e in ev])
    con.executemany(
        "insert into player_ticks values (?, ?, ?, ?, ?, ?)",
        [
            (g, 320, 1, 64331, 758, 11800),
            (g, 350, 1, 71623, 1127, 14800),
            (g, 510, 1, 139094, 3981, 30800),
            (g, 510, 2, 40000, 900, 5000),
        ],
    )
    con.executemany("insert into players values (?, ?, ?)", [(g, 1, "HUMAN"), (g, 2, "HUMAN")])
    con.execute(analyze.ATTACKS_SQL)
    r = {
        t: row
        for t, *row in con.execute(
            "select tick, fusion, troupes_nouvelles, pct, fin_tick, fin_par_fusion, rapport_force"
            " from attacks order by tick"
        ).fetchall()
    }
    assert r[327][:2] == [True, 10034]  # 10 542 au depart, dont 508 reportes
    for t in (327, 352, 511, 514, 516):
        assert 14.5 < r[t][2] < 15.7, (t, r[t][2])  # 15 % au curseur, rafales comprises
    assert r[327][3:5] == [352, True]  # finie par fusion dans la suivante, pas abandonnee
    assert r[518][2] is None  # par la mer : troupes parties au lancement du bateau
    assert r[518][5] == 9000 / 40000


@pytest.mark.parametrize("habitude", [False, True])
def test_variance_analytique_concorde_avec_le_bootstrap(habitude):
    """B (ADR-0014) : l'ecart-type par linearisation doit retrouver celui du bootstrap.

    Deux cas : des comportements tires partie par partie (grappes presque independantes), et une
    HABITUDE de joueur avec son propre niveau, ou la grappe compte vraiment. Si les deux methodes
    s'ecartaient de plus de 15 %, la linearisation ne serait pas un remplacant.
    """
    rng = random.Random(11 if habitude else 12)
    rows = []
    for j in range(600):
        tier = 1 + j % 4
        biais = rng.gauss(0, 0.4) if habitude else 0.0
        b_joueur = 1 if rng.random() < 0.4 else 0
        for g in range(5):
            b = b_joueur if habitude else (1 if rng.random() < 0.4 else 0)
            rows.append(
                (f"g{g}", f"p{j}", tier, b, 0.3 * tier + 0.05 * b + biais + rng.gauss(0, 0.3))
            )
    con = duckdb.connect()
    _table(con, rows)
    boot = _mesure(con, draws=2000)  # laisse `cs` et `ok` en place
    ana = analyze.variance_analytique(con, boot["effet"])
    ratio = ana["ecart_type"] / boot["ecart_type"]
    assert 0.85 < ratio < 1.15, (ratio, ana, boot)
    assert (ana["ic95"][0] > 0) == (boot["ic95"][0] > 0)  # meme verdict sur le zero


def _r(effet, lo, hi):
    return {"effet": effet, "ic95": [lo, hi]}


def test_niveau_exige_la_situation_a_mi_fenetre():
    """ADR-0016 : un effet qui ne survit pas a situation egale plafonne en C, quoi qu'il arrive.

    C'est le cas de la premiere fiche relue (attaque-plus-faible-ouverture-ffa) : confirmee,
    coherente par tranche, par map et chez un meme joueur, et pourtant pas un conseil de jeu.
    """
    conf = {"echantillon_suffisant": True, **_r(-0.11, -0.113, -0.107)}
    rob = [_r(-0.10, -0.11, -0.09)]
    tranches = maps = [_r(-0.1, -0.2, -0.01)]
    intra = _r(-0.09, -0.093, -0.089)
    tout_ok = _r(-0.05, -0.07, -0.03) | {"borne_basse": _r(-0.03, -0.04, -0.02)}
    sans_borne = _r(-0.05, -0.07, -0.03) | {"borne_basse": _r(-0.003, -0.017, 0.012)}
    assert analyze._niveau(conf, rob, tranches, maps, intra, sans_borne)[0] == "B"
    assert analyze._niveau(conf, rob, tranches, maps, intra, tout_ok)[0] == "A"
    assert analyze._niveau(conf, rob, tranches, maps, intra, _r(-0.01, -0.028, 0.003))[0] == "C"
    assert analyze._niveau(conf, rob, tranches, maps, intra, _r(0.02, 0.01, 0.03))[0] == "C"
    # le joueur contre lui-meme doit exclure zero, pas seulement avoir le bon signe
    assert analyze._niveau(conf, rob, tranches, maps, _r(-0.02, -0.05, 0.01), tout_ok)[0] == "B"
