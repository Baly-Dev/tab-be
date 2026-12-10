"""Helper opzionale: stesso prepend di path usato in cima a seed_dev / bootstrap_db."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = _ROOT / "scripts"


def ensure_repo_root() -> None:
    """Mette ``/app`` e ``/app/scripts`` su ``sys.path`` (idempotente)."""
    for path in (_ROOT, _SCRIPTS):
        entry = str(path)
        if entry not in sys.path:
            sys.path.insert(0, entry)