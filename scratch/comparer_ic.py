"""B (ADR-0014) : intervalle analytique contre bootstrap, sur les 12 hypotheses, EXPLORATION seule.

Pour chaque pre-inscription : l'effet, l'ecart-type du bootstrap (1 000 tirages, la methode de
l'ADR-0012), celui de la linearisation, et les temps. Puis la linearisation avec la PARTIE comme
grappe : le rang est a somme nulle dans une partie, et la grappe par joueur l'ignore. Aucune
lecture de confirmation : l'echantillon reserve n'est jamais construit ici.

    uv run python scratch/comparer_ic.py > scratch/comparer_ic.json
"""

import json
import sys
import time
from pathlib import Path

from ofa import analyze
from ofa.config import load

ROOT = Path(__file__).resolve().parent.parent
cfg = load(ROOT)
out = []
for f in sorted((ROOT / "findings" / "prereg").glob("*.yaml")):
    spec = analyze.load_spec(ROOT, f.stem)
    con = analyze.connect(cfg)
    t = time.monotonic()
    analyze.build_subjects(
        con,
        t0=spec.t0,
        t1=spec.t1,
        population=spec.population,
        sample="exploration",
        data_dir=cfg.data_dir,
    )
    t_sujets = time.monotonic() - t
    args = dict(
        comportement=spec.comportement, resultat=spec.resultat, strates=spec.strates_completes
    )
    t = time.monotonic()
    boot = analyze.measure(con, grappe=spec.grappe, draws=1000, **args)
    t_boot = time.monotonic() - t
    t = time.monotonic()
    ana = analyze.variance_analytique(con, boot["effet"])
    t_ana = time.monotonic() - t
    # la partie comme grappe : point seul (draws=0), puis la linearisation sur ces grappes
    analyze.measure(con, grappe="game_id", draws=0, **args)
    partie = analyze.variance_analytique(con, boot["effet"])
    con.close()
    ligne = {
        "hypothese": spec.id,
        "grappe_prereg": spec.grappe,
        "effet": boot["effet"],
        "sd_bootstrap": boot["ecart_type"],
        "sd_analytique": ana["ecart_type"],
        "ratio": ana["ecart_type"] / boot["ecart_type"] if boot["ecart_type"] else None,
        "ic_bootstrap": boot["ic95"],
        "ic_analytique": ana["ic95"],
        "sd_grappe_partie": partie["ecart_type"],
        "ic_grappe_partie": partie["ic95"],
        "secondes": {
            "sujets": round(t_sujets, 1),
            "bootstrap": round(t_boot, 1),
            "analytique": round(t_ana, 2),
        },
    }
    out.append(ligne)
    print(json.dumps(ligne, ensure_ascii=False), file=sys.stderr)
print(json.dumps(out, ensure_ascii=False, indent=1))
