"""Accord intents / evenements re-simules : peut-on calculer les comportements du J5 sans re-sim ?

Pour chaque humain et chaque phase du J5, on compte la meme chose des deux cotes :
- cote INTENTS (le record de l'API, sans moteur) : ce que le joueur a ORDONNE ;
- cote EVENTS (la re-sim) : ce que le moteur a EXECUTE.
Puis, par variable : rapport des sommes, Spearman des doses, et accord sur la definition
binaire des pre-inscriptions (>= 1, ou > mediane) avec son kappa.
Les resultats (survie, rang) sont compares de la meme facon : record (`killed_at`, `final_tiles`)
contre re-sim.

    uv run python scratch/accord_intents.py [data_dir]     # sortie JSON sur stdout
"""

import json
import sys
from pathlib import Path

import duckdb

DATA = Path(sys.argv[1] if len(sys.argv) > 1 else "data")
PHASES = {"ouverture": (210, 1800), "milieu": (1800, 6000), "fin": (6000, 12000)}

# variable -> (filtre intents, filtre events). Memes noms que ofa/analyze.py.
# `atk_human` y vaut « attaque un joueur » des deux cotes : b <> 0 inclut nations et bots, et
# other_id est un PlayerID du moteur, non nul des que la cible n'est pas la terre neutre.
COUNTS = {
    "atk_human": ("type = 'attack' and other_id is not null", "kind = 'attack_start' and b <> 0"),
    "atk_neutral": ("type = 'attack' and other_id is null", "kind = 'attack_start' and b = 0"),
    "built_city": (
        "type = 'build_unit' and unit = 'City'",
        "kind = 'unit_built' and unit_type = 'City'",
    ),
    "built_port": (
        "type = 'build_unit' and unit = 'Port'",
        "kind = 'unit_built' and unit_type = 'Port'",
    ),
    "built_factory": (
        "type = 'build_unit' and unit = 'Factory'",
        "kind = 'unit_built' and unit_type = 'Factory'",
    ),
    "built_defense": (
        "type = 'build_unit' and unit = 'Defense Post'",
        "kind = 'unit_built' and unit_type = 'Defense Post'",
    ),
    "built_warship": (
        "type = 'build_unit' and unit = 'Warship'",
        "kind = 'unit_built' and unit_type = 'Warship'",
    ),
    "built_transport": ("type = 'boat'", "kind = 'unit_built' and unit_type = 'Transport'"),
    "built_bomb": (
        "type = 'build_unit' and unit in ('Atom Bomb', 'Hydrogen Bomb', 'MIRV')",
        "kind = 'unit_built' and unit_type in ('Atom Bomb', 'Hydrogen Bomb', 'MIRV')",
    ),
    "ally_req": ("type = 'allianceRequest'", "kind = 'alliance_request'"),
    "betrayals": ("type = 'breakAlliance'", "kind = 'alliance_broken'"),
    "donations": ("type in ('donate_troops', 'donate_gold')", "kind = 'donate'"),
}
FIRSTS = {
    "first_atk_human_tick": COUNTS["atk_human"],
    "first_city_tick": COUNTS["built_city"],
    "first_ally_tick": COUNTS["ally_req"],
}


def view(con, name, rel):
    con.execute(f"create view {name} as select * from read_parquet('{DATA / rel}/**/*.parquet')")


def features(con, t0, t1):
    ci = ", ".join(f"count(*) filter (where {i}) as i_{k}" for k, (i, _) in COUNTS.items())
    ce = ", ".join(f"count(*) filter (where {e}) as e_{k}" for k, (_, e) in COUNTS.items())
    fi = ", ".join(f"min(tick) filter (where {i}) as i_{k}" for k, (i, _) in FIRSTS.items())
    fe = ", ".join(f"min(tick) filter (where {e}) as e_{k}" for k, (_, e) in FIRSTS.items())
    con.execute(f"""
        create or replace table f as
        with h as (
            select p.game_id, p.small_id, p.client_id from players p
            join games g using (game_id)
            where p.player_type = 'HUMAN' and g.num_turns >= {t1}
        ),
        i as (select game_id, client_id, {ci}, {fi} from intents
              where tick > {t0} and tick <= {t1} group by 1, 2),
        e as (select game_id, a as small_id, {ce}, {fe} from events
              where tick > {t0} and tick <= {t1} group by 1, 2)
        select h.game_id, h.client_id,
            i.* exclude (game_id, client_id), e.* exclude (game_id, small_id)
        from h left join i using (game_id, client_id) left join e using (game_id, small_id)
    """)


def kappa(a, b, both, n):
    """Accord binaire et kappa de Cohen, a = nb de vrais cote intents, b = cote events."""
    po = both / n
    pe = (a / n) * (b / n) + (1 - a / n) * (1 - b / n)
    return round(po, 4), (round((po - pe) / (1 - pe), 4) if pe < 1 else None)


def compare_counts(con):
    out = {}
    for k in COUNTS:
        i, e = f"coalesce(i_{k}, 0)", f"coalesce(e_{k}, 0)"
        n, si, se, rho, ai, ae, agree, bi, be, bagree = con.execute(f"""
            with x as (select {i} as i, {e} as e from f),
            m as (select median(i) mi, median(e) me from x)
            select count(*), sum(i), sum(e), corr(ri, re),
                   count(*) filter (where i >= 1), count(*) filter (where e >= 1),
                   count(*) filter (where (i >= 1) = (e >= 1)),
                   count(*) filter (where i > mi), count(*) filter (where e > me),
                   count(*) filter (where (i > mi) = (e > me))
            from (select *, rank() over (order by i) ri, rank() over (order by e) re from x), m
        """).fetchone()
        po, kap = kappa(ai, ae, agree, n)
        pom, kapm = kappa(bi, be, bagree, n)
        out[k] = {
            "n": n,
            "somme_intents": int(si),
            "somme_events": int(se),
            "ratio_events_sur_intents": round(se / si, 3) if si else None,
            "spearman": round(rho, 4) if rho is not None else None,
            "part_>=1_intents": round(ai / n, 4),
            "part_>=1_events": round(ae / n, 4),
            "accord_>=1": po,
            "kappa_>=1": kap,
            "accord_>mediane": pom,
            "kappa_>mediane": kapm,
        }
    return out


def compare_firsts(con):
    out = {}
    for k in FIRSTS:
        r = con.execute(f"""
            select count(*),
                   count(*) filter (where i_{k} is null and e_{k} is null),
                   count(*) filter (where i_{k} is not null and e_{k} is not null),
                   count(*) filter (where i_{k} is not null and e_{k} is null),
                   count(*) filter (where i_{k} is null and e_{k} is not null),
                   median(e_{k} - i_{k}), quantile_cont(abs(e_{k} - i_{k}), 0.9),
                   corr(i_{k}, e_{k})
            from f
        """).fetchone()
        out[k] = {
            "n": r[0],
            "absent_des_deux": r[1],
            "present_des_deux": r[2],
            "intent_sans_event": r[3],
            "event_sans_intent": r[4],
            "ecart_median_ticks": r[5],
            "ecart_abs_p90_ticks": r[6],
            "pearson": round(r[7], 4) if r[7] is not None else None,
        }
    return out


def compare_outcomes(con):
    """Record contre re-sim : mort (killed_at contre death tick), rang final parmi les humains."""
    r = con.execute("""
        with h as (
            select p.game_id, p.client_id, p.alive_at_end, p.death_position, p.final_tiles,
                   q.killed_at, q.final_tiles as rec_tiles, q.won
            from players p join participants q using (game_id, client_id)
            where p.player_type = 'HUMAN'
        ),
        last as (select game_id, small_id, max(tick) as last_tick from player_ticks group by 1, 2),
        d as (
            select h.*, l.last_tick,
                rank() over (partition by h.game_id order by h.alive_at_end desc,
                    coalesce(h.death_position, 0) asc, h.final_tiles desc) as r_sim,
                rank() over (partition by h.game_id order by (h.killed_at is null) desc,
                    coalesce(h.killed_at, 0) desc, coalesce(h.rec_tiles, 0) desc) as r_rec
            from h join players p using (game_id, client_id)
            join last l on l.game_id = p.game_id and l.small_id = p.small_id
        )
        select count(*),
            count(*) filter (where (killed_at is null) = alive_at_end),
            median(abs(killed_at - last_tick))
                filter (where killed_at is not null and not alive_at_end),
            quantile_cont(abs(killed_at - last_tick), 0.9)
                filter (where killed_at is not null and not alive_at_end),
            corr(r_sim, r_rec),
            count(*) filter (where final_tiles = rec_tiles),
            count(*) filter (where rec_tiles is null), count(*) filter (where killed_at is null)
        from d
    """).fetchone()
    return {
        "humains": r[0],
        "accord_vivant_a_la_fin": round(r[1] / r[0], 4),
        "ecart_median_mort_ticks": r[2],
        "ecart_p90_mort_ticks": r[3],
        "pearson_rang_record_vs_resim": round(r[4], 4) if r[4] is not None else None,
        "final_tiles_identiques": round(r[5] / r[0], 4),
        "rec_tiles_null": r[6],
        "killed_at_null": r[7],
    }


def main():
    con = duckdb.connect()
    for name, rel in [
        ("intents", "parquet/intents"),
        ("games", "parquet/games"),
        ("participants", "parquet/participants"),
        ("events", "resim/events"),
        ("players", "resim/players"),
        ("player_ticks", "resim/player_ticks"),
    ]:
        view(con, name, rel)
    res = {"parties": con.execute("select count(distinct game_id) from players").fetchone()[0]}
    for phase, (t0, t1) in PHASES.items():
        features(con, t0, t1)
        res[phase] = {"doses": compare_counts(con), "premiers": compare_firsts(con)}
    res["resultats"] = compare_outcomes(con)
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
