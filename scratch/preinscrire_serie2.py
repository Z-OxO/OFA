# ruff: noqa: E501  (table de definitions SQL : couper les lignes les rendrait illisibles)
"""Deuxieme serie de pre-inscriptions du guide FFA, generee depuis le criblage (2026-12-06).

Regle de selection, fixee AVANT de regarder la moindre confirmation, et appliquee telle quelle a
findings/screen-<phase>-mode-free-for-all.json (exploration seule) :
- mesure : rang final parmi les humains (`rank_pct`), le resultat principal du guide ;
- effet |e| >= 0,015 et IC 95 % hors de zero ;
- bras d'au moins 2 000 joueurs, et au moins 2 % de la population de chaque cote ;
- une DECISION du joueur : exclus les candidats qui mesurent la reussite elle-meme ;
- pas deja pre-inscrit (premiere serie).
Le sens attendu est celui de l'exploration. Chaque hypothese recoit une definition alternative
plus stricte, et une fenetre de robustesse (ouverture ]210,3000], milieu ]1800,4500],
fin ]6000,9000]).

    uv run python scratch/preinscrire_serie2.py          # ecrit findings/prereg/*.yaml
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PHASES = {
    "ouverture": (210, 1800, 210, 3000),
    "milieu": (1800, 6000, 1800, 4500),
    "fin": (6000, 12000, 6000, 9000),
}
SEUIL, BRAS_MIN, PART_MIN = 0.015, 2000, 0.02

# Mesurent la reussite, pas un choix : un joueur qui gagne s'etend et conquiert.
EXCLUS = {"expansion_rapide", "beaucoup_de_conquetes", "troupes_denses", "garde_son_or"}
# Deja pre-inscrits (premiere serie), par (candidat, phase).
DEJA = {
    ("ville_tot", "ouverture"),
    ("un_port", "ouverture"),
    ("un_navire", "ouverture"),
    ("demande_une_alliance", "ouverture"),
    ("demande_une_alliance", "milieu"),
    ("trahit", "ouverture"),
    ("trahit", "milieu"),
    ("des_transports", "milieu"),
    ("des_defenses", "ouverture"),
    ("attaque_un_humain_tot", "ouverture"),
    ("beaucoup_attaques_humains", "ouverture"),
}

Q = "quantile_cont({c}, {q}) over ()"
# candidat -> (description pour l'enonce, definition alternative plus stricte, tick d'exemple)
DESC = {
    "beaucoup_attaques_humains": (
        "lancer plus d'attaques sur des joueurs (humains, nations ou bots) que la mediane",
        f"atk_human > {Q.format(c='atk_human', q=0.75)}",
        "",
    ),
    "attaque_un_humain_tot": (
        "attaquer un joueur (humain, nation ou bot) avant la mediane des joueurs",
        f"first_atk_human_tick is not null and first_atk_human_tick <= {Q.format(c='first_atk_human_tick', q=0.25)}",
        "first_atk_human_tick",
    ),
    "engage_ses_troupes": (
        "engager dans ses attaques plus de troupes, rapportees a son armee, que la mediane",
        f"atk_troops * 1.0 / nullif(troops0, 0) > {Q.format(c='atk_troops * 1.0 / nullif(troops0, 0)', q=0.75)}",
        "",
    ),
    "beaucoup_de_villes": (
        "construire plus de villes que la mediane",
        f"built_city > {Q.format(c='built_city', q=0.75)}",
        "",
    ),
    "ville_tot": (
        "construire sa premiere ville avant la mediane des joueurs",
        f"first_city_tick is not null and first_city_tick <= {Q.format(c='first_city_tick', q=0.25)}",
        "first_city_tick",
    ),
    "un_port": ("construire au moins un port", "built_port >= 2", ""),
    "une_usine": ("construire au moins une usine", "built_factory >= 2", ""),
    "des_defenses": (
        "construire plus de postes de defense que la mediane",
        f"built_defense > {Q.format(c='built_defense', q=0.75)}",
        "",
    ),
    "demande_une_alliance": ("demander au moins une alliance", "ally_req >= 2", "first_ally_tick"),
    "obtient_une_alliance": ("obtenir au moins une alliance", "ally_ok >= 2", ""),
    "trahit": ("rompre au moins une alliance", "betrayals >= 1 and ally_ok >= 1", ""),
    "un_navire": ("construire au moins un navire de guerre", "built_warship >= 2", ""),
    "des_transports": (
        "lancer plus de transports que la mediane",
        f"built_transport > {Q.format(c='built_transport', q=0.75)}",
        "",
    ),
    "une_bombe": ("construire au moins une bombe", "built_bomb >= 2", ""),
    "attaque_legere": (
        "attaquer avec un pourcentage de troupes median dans le quart le plus bas",
        f"pct_med <= {Q.format(c='pct_med', q=0.10)}",
        "",
    ),
    "attaque_lourde": (
        "attaquer avec un pourcentage de troupes median dans le quart le plus haut",
        f"pct_med >= {Q.format(c='pct_med', q=0.90)}",
        "",
    ),
    "frappe_lourde_sur_humain": (
        "frapper les humains avec un pourcentage de troupes dans le quart le plus haut",
        f"pct_med_humain >= {Q.format(c='pct_med_humain', q=0.90)}",
        "",
    ),
    "attaque_de_vrais_humains": (
        "lancer plus d'attaques sur de vrais humains que la mediane",
        f"atk_vrai_humain > {Q.format(c='atk_vrai_humain', q=0.75)}",
        "",
    ),
    "vrai_humain_tot": (
        "attaquer un vrai humain avant la mediane des joueurs",
        f"first_atk_vrai_humain_tick is not null and first_atk_vrai_humain_tick <= {Q.format(c='first_atk_vrai_humain_tick', q=0.25)}",
        "first_atk_vrai_humain_tick",
    ),
    "mange_les_bots": (
        "lancer plus d'attaques sur les bots que la mediane",
        f"atk_bot > {Q.format(c='atk_bot', q=0.75)}",
        "",
    ),
    "bot_tot": (
        "attaquer un bot avant la mediane des joueurs",
        f"first_atk_bot_tick is not null and first_atk_bot_tick <= {Q.format(c='first_atk_bot_tick', q=0.25)}",
        "first_atk_bot_tick",
    ),
    "attaque_une_nation": ("attaquer au moins une nation", "atk_nation >= 2", ""),
    "attaque_plus_faible": (
        "viser des humains plus faibles que soi (rapport de force median >= 1)",
        "rapport_force_med >= 1.5",
        "",
    ),
    "se_retire": ("ordonner au moins une retraite", "retraites >= 2", ""),
    "relance_ses_attaques": (
        "relancer ses attaques en cours plus souvent que la mediane",
        f"relances > {Q.format(c='relances', q=0.75)}",
        "",
    ),
    "debarque": ("debarquer au moins une fois par la mer", "debarquements >= 2", ""),
    "port_tot": (
        "construire son premier port avant la mediane des joueurs",
        f"first_port_tick is not null and first_port_tick <= {Q.format(c='first_port_tick', q=0.25)}",
        "first_port_tick",
    ),
    "usine_tot": (
        "construire sa premiere usine avant la mediane des joueurs",
        f"first_factory_tick is not null and first_factory_tick <= {Q.format(c='first_factory_tick', q=0.25)}",
        "first_factory_tick",
    ),
    "defense_tot": (
        "construire son premier poste de defense avant la mediane des joueurs",
        f"first_defense_tick is not null and first_defense_tick <= {Q.format(c='first_defense_tick', q=0.25)}",
        "first_defense_tick",
    ),
    "un_silo": ("construire au moins un silo a missiles", "built_silo >= 2", ""),
    "un_sam": ("construire au moins une batterie SAM", "built_sam >= 2", ""),
    "commerce": (
        "gagner plus d'or par le commerce que la mediane",
        f"trade_gain > {Q.format(c='trade_gain', q=0.75)}",
        "",
    ),
    "piraterie": (
        "gagner de l'or par la piraterie",
        f"piracy_gain > 0 and piracy_gain >= {Q.format(c='piracy_gain', q=0.95)}",
        "",
    ),
    "territoire_compact": (
        "garder un territoire plus compact que la mediane",
        f"compact1 > {Q.format(c='compact1', q=0.75)}",
        "",
    ),
    "front_maritime": (
        "avoir une part de frontiere maritime plus grande que la mediane",
        f"border_sea1 * 1.0 / nullif(border1, 0) > {Q.format(c='border_sea1 * 1.0 / nullif(border1, 0)', q=0.75)}",
        "",
    ),
    "plusieurs_allies": ("avoir au moins deux allies", "allies1 >= 3", ""),
    "donne": ("faire au moins un don", "donations >= 2", ""),
}


def main() -> None:
    import sys

    sys.path.insert(0, str(ROOT))
    from ofa.analyze import CANDIDATES

    ecrites, ecartees = [], []
    for phase, (t0, t1, t0a, t1a) in PHASES.items():
        rows = json.loads(
            (ROOT / "findings" / f"screen-{phase}-mode-free-for-all.json").read_text()
        )
        for r in rows:
            c = r["candidat"]
            if r["resultat"] != "rank_pct" or c.startswith("controle_negatif"):
                continue
            n, bras = r["n"], r.get("n_comportement") or 0
            raison = None
            if c in EXCLUS:
                raison = "mesure la reussite"
            elif (c, phase) in DEJA:
                raison = "deja pre-inscrit"
            elif r["effet"] is None or r["ic95"][0] is None or r["ic95"][0] <= 0 <= r["ic95"][1]:
                raison = "effet nul"
            elif abs(r["effet"]) < SEUIL:
                raison = f"effet {r['effet']:+.4f} sous {SEUIL}"
            elif bras < BRAS_MIN or bras < PART_MIN * n or n - bras < PART_MIN * n:
                raison = f"bras {bras}/{n}"
            if raison:
                ecartees.append((phase, c, raison))
                continue
            desc, alt, tick = DESC[c]
            hid = f"{c.replace('_', '-')}-{phase}-ffa"
            sens = "-" if r["effet"] < 0 else "+"
            verbe = "un meilleur" if sens == "-" else "un moins bon"
            yaml = f"""# Pre-inscrite le 2026-12-06, AVANT toute mesure sur l'echantillon de confirmation.
# Deuxieme serie, generee par scratch/preinscrire_serie2.py depuis le criblage (exploration seule).
# Protocole : docs/SPEC.md § Rigueur, docs/adr/0012-moteur-analyse.md, docs/adr/0015.
id: {hid}
enonce: >
  En FFA, {desc} entre le tick {t0} et le tick {t1} va avec {verbe} classement final parmi les humains, a niveau, etat {"de depart" if CANDIDATES[c][1] == "t0" else "a la fin de la fenetre"} et contexte egaux.
population: "mode = 'Free For All'"
comportement: "{CANDIDATES[c][0]}"
comportement_alt: "{alt}"
resultat: rank_pct
sens_attendu: "{sens}"
t0: {t0}
t1: {t1}
t0_alt: {t0a}
t1_alt: {t1a}
controle: {CANDIDATES[c][1]}
grappe: public_id
tick_exemple: {tick or t1}
n_min: 300
joueurs_min: 100
# Criblage : {r["effet"]:+.4f} [{r["ic95"][0]:+.4f} ; {r["ic95"][1]:+.4f}], bras {bras}/{n}.
"""
            path = ROOT / "findings" / "prereg" / f"{hid}.yaml"
            if path.exists():
                raise SystemExit(f"{hid} existe deja : une pre-inscription ne se reecrit pas")
            path.write_text(yaml)
            ecrites.append((hid, r["effet"]))
    for hid, e in ecrites:
        print(f"ECRITE   {hid:42} {e:+.4f}")
    for phase, c, raison in ecartees:
        print(f"ecartee  {c:28} {phase:9} {raison}")
    print(f"\n{len(ecrites)} pre-inscriptions ecrites, {len(ecartees)} ecartees")


if __name__ == "__main__":
    main()
