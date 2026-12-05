"""Configuration par variables d'environnement (le même code tourne en local et sur le serveur)."""

import os
from dataclasses import dataclass
from pathlib import Path

API_BASE = "https://api.openfront.io/public"

# L'archive exploitable commence quand publicID devient non nul (ADR-0005).
ARCHIVE_START = "2025-09-12"

# Périmètre d'ingestion : les rankedType partitionnent exactement les parties publiques
# (mesuré : 8348 unranked + 1038 1v1 + 179 2v2 + 0 + 0 = 9565 = total), donc on évite
# le ranked 1v1 sans jamais le télécharger. `special` et Humans Vs Nations ne sont pas
# filtrables depuis la liste (publicGameType en est absent) : ils sont ingérés puis
# exclus à l'analyse.
RANKED_TYPES = ("unranked", "2v2")

# Le niveau (J4, ADR-0010). Pas d'apprentissage et demi-vie mesures sur la seule fenetre
# d'exploration (grille dans l'ADR) : le plateau est large, 0,636 de log-loss a lr0 = 0,2.
RATING_LR0 = 0.2
RATING_HALFLIFE = 20.0
RATING_START = 1500.0
RATING_SCALE = 400.0 / 2.302585092994046  # 400 / ln 10 : theta -> echelle Elo

# La coupure du protocole (SPEC § Rigueur) : l'exploration avant, la confirmation apres, lue
# une seule fois par hypothese. DEPLACER CETTE DATE INVALIDE TOUTE CONFIRMATION PASSEE.
# Mesure au 2026-11-22 : 36 397 parties du perimetre avant, 11 703 apres.
CONFIRMATION_START = "2026-11-20T00:00:00+00:00"


def mem_available_gb() -> int | None:
    """MemAvailable AU MOMENT DE L'APPEL, en Go entiers (CLAUDE.md : pas la RAM installee)."""
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // (1024 * 1024)
    except OSError:
        pass
    return None


def _env_int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


def _env_float(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


@dataclass(frozen=True)
class Config:
    data_dir: Path
    rate: float  # requêtes par seconde, en moyenne lissée
    concurrency: int  # requêtes simultanées
    contact: str  # adresse de contact placée dans le User-Agent
    timeout: float
    max_consecutive_errors: int

    @property
    def user_agent(self) -> str:
        return f"ofa/0.1 (OpenFront Analyzer; contact: {self.contact})"

    @property
    def raw_meta(self) -> Path:
        return self.data_dir / "raw" / "meta"

    @property
    def raw_full(self) -> Path:
        return self.data_dir / "raw" / "full"

    @property
    def state_dir(self) -> Path:
        return self.data_dir / "state"

    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def index_db(self) -> Path:
        return self.data_dir / "state" / "index.sqlite"


def contact_from_environment(root: Path) -> str:
    """OFA_CONTACT, sinon le fichier .ofa-contact (hors git) : jamais écrit dans le code."""
    contact = os.environ.get("OFA_CONTACT", "").strip()
    if contact:
        return contact
    f = root / ".ofa-contact"
    if f.exists():
        return f.read_text().strip()
    raise SystemExit(
        "Contact manquant. Crée .ofa-contact à la racine du projet (une ligne : "
        "l'adresse de contact à mettre dans le User-Agent), ou exporte OFA_CONTACT."
    )


def load(root: Path | None = None) -> Config:
    root = root or Path(__file__).resolve().parent.parent
    data_dir = Path(os.environ.get("OFA_DATA_DIR", root / "data"))
    return Config(
        data_dir=data_dir,
        # 8 req/s pour le rattrapage historique, 1 req/s pour l'incrémental quotidien
        # (OFA_RATE=1) : voir docs/adr/0006-debit.md.
        rate=_env_float("OFA_RATE", 8.0),
        # Le débit atteignable est concurrency / latence, pas le débit configuré :
        # mesuré 4 workers / 0,57 s = 7,0 req/s au lieu de 8. Il faut donc
        # concurrency >= rate x latence, plus une marge (docs/PERF.md).
        concurrency=_env_int("OFA_CONCURRENCY", 6),
        contact=contact_from_environment(root),
        timeout=_env_float("OFA_TIMEOUT", 120.0),
        max_consecutive_errors=_env_int("OFA_MAX_CONSECUTIVE_ERRORS", 3),
    )
