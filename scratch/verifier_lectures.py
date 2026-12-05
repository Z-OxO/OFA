"""Verification d'integrite de deux lectures de confirmation (incident du 2026-12-05).

`ville-tot-ffa` et `alliance-milieu-ffa` ont ecrit leur lecture pendant qu'un criblage
parallele ecrasait les fichiers temporaires de duckdb (meme repertoire, memes noms). Une
corruption silencieuse est peu probable, mais on ne peut pas l'exclure.

Decision de l'utilisateur, avec une regle fixee AVANT le recalcul : chaque hypothese est
recalculee UNE fois, seule sur la machine, avec le meme code, la meme pre-inscription et le meme
nombre de tirages. Si les chiffres sont identiques (a 1e-9 pres : duckdb somme les doubles en
parallele), la lecture d'origine est gardee. S'ils different, la lecture propre la remplace et
l'incident est note. Aucun choix d'analyse ne change, donc ce n'est pas une seconde chance.

Le resultat va dans findings/integrite.jsonl. findings/reads.jsonl n'est JAMAIS modifie ici.

    uv run python scratch/verifier_lectures.py
"""

import json
import time
from pathlib import Path

from ofa import analyze
from ofa.config import load

ROOT = Path(__file__).resolve().parent.parent
# transports-milieu-ffa : meme situation, vue apres coup (00h06-00h17, le criblage finit a 00h13).
# Ajoutee avec l accord de l utilisateur, meme regle.
IDS = ("ville-tot-ffa", "alliance-milieu-ffa", "transports-milieu-ffa")
TOL = 1e-9

cfg = load(ROOT)
journal = ROOT / "findings" / "integrite.jsonl"
deja = (
    {json.loads(x)["hypothese"] for x in journal.read_text().splitlines()}
    if journal.exists()
    else set()
)
lectures = {r["hypothese"]: r for r in analyze.reads(ROOT)}

for hid in IDS:
    if hid in deja:
        raise SystemExit(f"{hid} deja verifiee : une seule verification par lecture")
    orig = lectures[hid]
    spec = analyze.load_spec(ROOT, hid)
    if spec.sha != orig["sha_prereg"]:
        raise SystemExit(f"{hid} : la pre-inscription a change depuis la lecture")
    r = analyze.run(cfg, spec, sample="confirmation", draws=1000)
    ecarts = {
        "effet": abs(r["effet"] - orig["effet"]),
        "ic95_bas": abs(r["ic95"][0] - orig["ic95"][0]),
        "ic95_haut": abs(r["ic95"][1] - orig["ic95"][1]),
    }
    identique = (
        all(e < TOL for e in ecarts.values())
        and r["p"] == orig["p"]
        and (r["n"], r["joueurs"], r["grappes"], r["parties"])
        == (orig["n"], orig["joueurs"], orig["grappes"], orig["parties"])
    )
    ligne = {
        "hypothese": hid,
        "quand": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "sha_prereg": spec.sha,
        "lecture_origine": orig["quand"],
        "identique": identique,
        "decision": "lecture d'origine gardee" if identique else "lecture propre retenue",
        "ecarts": ecarts,
        "propre": {k: r[k] for k in ("n", "joueurs", "grappes", "parties", "effet", "ic95", "p")},
    }
    with journal.open("a") as f:
        f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
    print(json.dumps(ligne, ensure_ascii=False))
