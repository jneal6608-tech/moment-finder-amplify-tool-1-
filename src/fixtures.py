"""Record/replay store for transcripts and Claude responses, so tests and evals re-run offline for $0.

MF_FIXTURES=record  fetch live and save to MF_FIXTURES_DIR
MF_FIXTURES=replay  only read from MF_FIXTURES_DIR; a missing fixture is an error (no network, no spend)
unset               normal live run (on the Apify platform)
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path


class Fixtures:
    def __init__(self, root: str | Path, mode: str):
        if mode not in ("record", "replay"):
            raise ValueError("MF_FIXTURES must be 'record' or 'replay'")
        self.root, self.mode = Path(root), mode

    def _path(self, kind: str, key: str) -> Path:
        return self.root / kind / f"{re.sub(r'[^A-Za-z0-9_.-]', '_', key)}.json"

    def get(self, kind: str, key: str) -> dict | None:
        p = self._path(kind, key)
        return json.loads(p.read_text()) if p.exists() else None

    def put(self, kind: str, key: str, data: dict) -> None:
        p = self._path(kind, key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False, indent=1))

    @classmethod
    def from_env(cls) -> Fixtures | None:
        mode = os.environ.get("MF_FIXTURES", "").strip().lower()
        return cls(os.environ.get("MF_FIXTURES_DIR", "fixtures"), mode) if mode else None
