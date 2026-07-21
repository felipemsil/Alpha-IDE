"""
core/session.py — Histórico de execuções persistido em JSON.
"""

import json
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass, asdict


@dataclass
class RunEntry:
    timestamp:    str
    filename:     str
    mode:         str    # "local" | "remote"
    host:         str    # vazio se local
    duration_s:   float
    return_code:  int
    lines_output: int
    preview:      str    # primeiras linhas do output


class SessionHistory:
    MAX_ENTRIES = 50

    def __init__(self, project_dir: Path):
        self._path = project_dir / ".sessions.json"
        self._entries: list[RunEntry] = []
        self._load()

    def _load(self):
        if self._path.exists():
            try:
                data = json.loads(self._path.read_text(encoding="utf-8"))
                self._entries = [RunEntry(**e) for e in data]
            except Exception:
                self._entries = []

    def _save(self):
        try:
            self._path.write_text(
                json.dumps([asdict(e) for e in self._entries], indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def add(self, entry: RunEntry):
        self._entries.insert(0, entry)
        self._entries = self._entries[: self.MAX_ENTRIES]
        self._save()

    @property
    def entries(self) -> list[RunEntry]:
        return list(self._entries)

    def clear(self):
        self._entries = []
        self._save()
