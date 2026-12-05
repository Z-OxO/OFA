"""Reconstruit le journal `resim` d'index.sqlite a partir de data/resim (incident du 2026-11-24).

Le processus principal de la re-sim est mort le 24/11 sur `database is locked` (le backfill
tenait l'index), mais les workers ont fini leurs lots jusqu'au 01/12 : les Parquet existent, le
journal ne les connait pas, et une reprise rejouerait ~45 600 parties. Une partie n'est ecrite
que si son statut est `ok` (resim.py, `if status == "ok"`), donc sa presence dans les QUATRE
tables vaut validation. Les lignes existantes ne sont pas touchees (INSERT OR IGNORE).
Inconnus, laisses NULL : wall_s, rss_kb, hashes_*.

    uv run --with "duckdb<2" python scratch/rebuild_journal.py [--apply]
"""

import sys

import duckdb

from ofa import index
from ofa.config import load

DETAIL = "journal reconstruit le 2026-12-05 depuis data/resim (plantage du 2026-11-24)"

cfg = load()
con = duckdb.connect()
r = cfg.data_dir / "resim"
parts = " union all ".join(
    f"select game_id, count(*) n, '{t}' t from read_parquet('{r}/{t}/**/*.parquet') group by 1"
    for t in ("players", "events", "player_ticks", "borders")
)
rows = con.execute(f"""
    with t as ({parts}),
    complet as (select game_id, sum(n) n from t group by 1 having count(distinct t) = 4)
    select c.game_id, g.git_commit, g.month, g.num_turns, c.n
    from complet c
    join read_parquet('{cfg.data_dir}/parquet/games/**/*.parquet') g using (game_id)
""").fetchall()
partiel = con.execute(f"""
    select count(distinct game_id) from read_parquet('{r}/players/**/*.parquet')
""").fetchone()[0] - len(rows)

conn = index.connect(cfg.index_db)
conn.executescript(index.RESIM_SCHEMA)
avant = dict(conn.execute("select status, count(*) from resim group by 1").fetchall())
connus = {g for (g,) in conn.execute("select game_id from resim")}
nouveaux = [x for x in rows if x[0] not in connus]
print(f"parties completes dans data/resim : {len(rows)} (incompletes ou sans games : {partiel})")
print(f"journal avant : {avant}")
print(f"a inserer : {len(nouveaux)}")

if "--apply" in sys.argv:
    with conn:
        conn.executemany(
            "INSERT OR IGNORE INTO resim (game_id, status, detail, git_commit, month, ticks, "
            "rows_written, at) VALUES (?, 'ok', ?, ?, ?, ?, ?, datetime('now'))",
            [(g, DETAIL, c, m, t, n) for g, c, m, t, n in nouveaux],
        )
    apres = dict(conn.execute("select status, count(*) from resim group by 1").fetchall())
    print(f"journal apres : {apres}")
conn.close()
