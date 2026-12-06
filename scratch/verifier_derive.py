"""ADR-0014 : la couche derivee ne change aucun chiffre de la table de sujets.

Compare, pour chaque fenetre x population x echantillon, l'ancienne requete unique (lue dans un
commit de reference), le nouveau calcul direct (BASE_SQL + FINAL_SQL) et la lecture de la couche
derivee. Difference symetrique ligne a ligne sur les colonnes de l'ancienne table : 0 attendu.

    uv run python scratch/verifier_derive.py [commit_de_reference] [rapide]

`rapide` (serveur, ~5 min par calcul lent) : FFA, exploration, ]210,1800] et ]1800,6000],
ancienne requete contre couche seulement.
"""

import ast
import subprocess
import sys
from pathlib import Path

from ofa import analyze
from ofa.config import CONFIRMATION_START, load

ROOT = Path(__file__).resolve().parent.parent
REF = sys.argv[1] if len(sys.argv) > 1 else "eaedd56"
RAPIDE = "rapide" in sys.argv[2:]
src = subprocess.run(
    ["git", "show", f"{REF}:ofa/analyze.py"], cwd=ROOT, capture_output=True, text=True, check=True
).stdout
OLD = next(
    n.value.value
    for n in ast.parse(src).body
    if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "SUBJECTS_SQL"
)
cfg = load(ROOT)
print([r["etat"] for r in analyze.derive(cfg)])
cut = f"'{CONFIRMATION_START}'::timestamptz"
samples = {"exploration": f"start < {cut}", "confirmation": f"start >= {cut}", "tout": "true"}
windows, pops = analyze.WINDOWS, ("mode = 'Free For All'", "mode = 'Team'")
if RAPIDE:
    windows, pops = [(210, 1800), (1800, 6000)], ("mode = 'Free For All'",)
    samples = {"exploration": samples["exploration"]}
ecarts = 0
for t0, t1 in windows:
    for pop in pops:
        for name, where in samples.items():
            con = analyze.connect(cfg)
            con.execute(OLD.format(t0=t0, t1=t1, population=pop, sample=where))
            con.execute("alter table subjects rename to ancien")
            cols = ", ".join(c[0] for c in con.execute("describe ancien").fetchall())
            res = []
            # None = calcul direct, sinon couche derivee
            for data_dir in (cfg.data_dir,) if RAPIDE else (None, cfg.data_dir):
                analyze.build_subjects(
                    con, t0=t0, t1=t1, population=pop, sample=name, data_dir=data_dir
                )
                d = con.execute(f"""
                    select (select count(*) from (select {cols} from ancien
                                except all select {cols} from subjects)),
                           (select count(*) from (select {cols} from subjects
                                except all select {cols} from ancien)),
                           (select count(*) from ancien)
                """).fetchone()
                res.append(d)
                ecarts += d[0] + d[1]
            con.close()
            print(
                f"]{t0},{t1}] {pop:22} {name:12} lignes={res[0][2]:>6}"
                f" ecarts={[r[:2] for r in res]}"
            )
print("AUCUN ECART" if ecarts == 0 else f"ECARTS : {ecarts}")
sys.exit(1 if ecarts else 0)
