"""Per-file sync state — the provider's cursor store (README §6).

One JSON file per provider on the flat state-file convention of this host
(``gmail-sync-state.json``, ``rss-feed-state.json``, …): shape
``{"version": 1, "files": {"<abs path>": {cursor…}}, "retired_sessions":
[…]}``. Per-file cursor entries carry ``(inode, size, offset)`` plus
``scanned_at`` and the ``absent_ticks`` retirement counter; the
``retired_sessions`` set enforces the §6 no-resurrection rule (a
retired session whose file reappears is never re-ingested).

Written atomically (.tmp + rename, the rss/gmail convention) and saved
incrementally — after each file's scan completes — so a crash keeps
per-file progress (the advance-only-on-clean rule). A corrupt state file
is renamed aside and replaced with a fresh store: losing cursors is
recoverable (native_id dedup makes the full re-scan idempotent); wedging
the provider is not. Importer-written only.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_STATE_PATH = "~/.local/share/memogarden/claude-sync-state.json"
STATE_VERSION = 1

# Fields every per-file cursor entry carries (README §6 state shape).
_NEW_ENTRY = {
    "inode": None,
    "size": 0,
    "offset": 0,
    "scanned_at": None,
    "absent_ticks": 0,
}


def new_file_entry() -> dict:
    return dict(_NEW_ENTRY)


def fill_entry_defaults(entry: dict) -> dict:
    merged = new_file_entry()
    merged.update(entry)
    return merged


def key_id(key: dict) -> str:
    """Canonical string form of a ConversationLog natural key (the
    retired_sessions set's membership key)."""
    return json.dumps(key, sort_keys=True, separators=(",", ":"))


class SyncStateStore:
    """Load/save the claude-sync-state JSON file."""

    def __init__(self, path: str | os.PathLike = DEFAULT_STATE_PATH):
        self.path = Path(path).expanduser()

    def load(self) -> dict:
        """Read the state, upgrading stored entries with any new default
        fields. A corrupt file is renamed aside and replaced with a fresh
        store (see module docstring)."""
        path = self.path
        if not path.exists():
            return self._fresh()
        try:
            raw = json.loads(path.read_text())
            if not isinstance(raw, dict):
                raise ValueError("state file must be a JSON object")
        except (json.JSONDecodeError, ValueError, OSError) as e:
            backup = path.with_suffix(".corrupt")
            try:
                path.replace(backup)
            except OSError:
                pass
            logger.warning(
                "[claude-importer] state file unreadable (%s); moved to %s",
                e, backup)
            return self._fresh()
        files = raw.get("files") or {}
        state = {
            "version": STATE_VERSION,
            "files": {p: fill_entry_defaults(e) for p, e in files.items()},
            "retired_sessions": [
                k if isinstance(k, str) else key_id(k)
                for k in (raw.get("retired_sessions") or [])
                if isinstance(k, (str, dict))
            ],
        }
        return state

    def save(self, state: dict) -> None:
        """Atomically persist the state (incremental save point)."""
        state["version"] = STATE_VERSION
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2, sort_keys=True))
        tmp.replace(self.path)

    def is_retired(self, state: dict, key: dict) -> bool:
        return key_id(key) in state.get("retired_sessions", [])

    def mark_retired(self, state: dict, key: dict, path_str: str) -> None:
        """Record a retired session: the key joins the no-resurrection set
        and the file's cursor entry is dropped (it will never be tracked
        again)."""
        kid = key_id(key)
        if kid not in state["retired_sessions"]:
            state["retired_sessions"].append(kid)
        state["files"].pop(path_str, None)

    @staticmethod
    def _fresh() -> dict:
        return {
            "version": STATE_VERSION,
            "files": {},
            "retired_sessions": [],
        }
