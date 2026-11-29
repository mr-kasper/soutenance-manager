"""Single source of truth for where uploaded reports live on disk.

Before Member 3's changes, ``main.py`` used ``<backend>/storage/reports`` while
``api/student.py`` and ``api/professor.py`` used the *working-directory relative*
``storage/reports``. Both are identical when uvicorn runs from ``backend/`` (the
Docker setup), so existing ``Report.file_name`` values keep working.

``REPORTS_DIR`` can be overridden (tests point it at ``tmp_path``).
"""

from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_REPORTS_DIR = BACKEND_DIR / "storage" / "reports"


def get_reports_dir() -> Path:
    raw = os.getenv("REPORTS_DIR")
    directory = Path(raw) if raw else DEFAULT_REPORTS_DIR
    directory.mkdir(parents=True, exist_ok=True)
    return directory
