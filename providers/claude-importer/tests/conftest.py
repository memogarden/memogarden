"""Fixtures: a fake ~/.claude/projects tree + a Soil on temp files, and a
drain helper that mimics provider_runtime._execute_run's consumer loop —
create + commit per yielded item, create_relations hook after each
commit — so at-least-once and hook-side-effect semantics are exercised.

No Core db in provider tests: entity lookups are stubbed with a recorded
fake (FakeCore); the runtime's core-side upsert/retire handling is
integration-tested in the api repo (sessions-importer conftest pattern).

All fixture transcripts under tests/fixtures/ are SYNTHETIC — frozen
samples pinning the §3 line grammar, never real transcript content.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from system.soil import Soil
from system.soil.fact import Fact, generate_soil_uuid

from claude_importer.importer import ClaudeImporter

FIXTURES = Path(__file__).parent / "fixtures"

# The synthetic session id shared by main_session.jsonl /
# sidechain_agent.jsonl / append_lines.jsonl.
MAIN_SESSION = "00000000-0000-4000-8000-00000000cafe"
MAIN_PROJECT = "-home-dev-proj"
TAIL_SESSION = "99990000-0000-4000-8000-000000009999"
UNMINTED_SESSION = "dddddddd-0000-4000-8000-00000000dddd"
CAPPED_SESSION = "0badcafe-0000-4000-8000-00000000beef"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def fixture_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


class FakeCore:
    """Entity plane stand-in mirroring core.entity.find_by_data's lookup
    semantics: SUBSET equality per provided field (a query key matches
    any entity whose stored key dict contains every query field) over
    LIVE rows only, >1 match raising the same "ambiguous natural key"
    ValueError. Without the subset semantics this fake could never
    reproduce the main-vs-sidechain ambiguity that bit the live backfill
    (a 2-component main key {source, session} matching sidechain
    children too)."""

    def __init__(self):
        self.entities: dict[str, str] = {}
        self._key_dicts: dict[str, dict] = {}  # kid -> stored key (data)
        self.tombstones: set[str] = set()
        self._n = 0

    @staticmethod
    def _kid(key: dict) -> str:
        return json.dumps(key, sort_keys=True)

    def register(self, key: dict) -> str:
        kid = self._kid(key)
        if kid not in self.entities:
            self._n += 1
            self.entities[kid] = f"core_entity_{self._n:04d}"
        self._key_dicts[kid] = dict(key)
        return self.entities[kid]

    def tombstone(self, key: dict) -> None:
        self.tombstones.add(self._kid(key))

    def uuid_for(self, key: dict) -> str | None:
        hits = [
            kid for kid, stored in self._key_dicts.items()
            if kid not in self.tombstones
            and all(stored.get(field) == value
                    for field, value in key.items())
        ]
        if len(hits) > 1:
            matches = ", ".join(f"{k}={v!r}" for k, v in key.items())
            raise ValueError(
                f"ambiguous natural key: {len(hits)} ConversationLog "
                f"entities match {matches}")
        if not hits:
            return None
        return self.entities[hits[0]]


@pytest.fixture
def projects_root(tmp_path) -> Path:
    root = tmp_path / "projects"
    root.mkdir()
    return root


@pytest.fixture
def fake_core() -> FakeCore:
    return FakeCore()


@pytest.fixture
def soil_db(tmp_path) -> Path:
    return tmp_path / "soil.db"


@pytest.fixture
def provider(projects_root, tmp_path, fake_core, soil_db) -> ClaudeImporter:
    p = ClaudeImporter(config={
        "projects_root": str(projects_root),
        "store_root": str(tmp_path / "attachments"),
        "state_path": str(tmp_path / "claude-sync-state.json"),
    })

    def _factory() -> Soil:
        soil = Soil(soil_db)
        with soil:
            soil.init_schema()  # idempotent (IF NOT EXISTS)
        return soil

    p._soil_factory = _factory
    # No Core db: stub the natural-key lookup the way the runtime's
    # upsert would have satisfied it (entity uuid returned).
    p._find_entity_uuid = lambda entity_type, key: fake_core.uuid_for(key)
    return p


@pytest.fixture
def drain(provider, fake_core):
    """Consume provider.sync() exactly like the runtime: create + commit
    per yielded item, then ask for the next one; the provider's
    create_relations hook runs after each commit (the post-commit
    side-effect lane). Entity upserts register fake core uuids; retires
    tombstone them. Results land on .last (facts/upserts/retires);
    provider.last_summary carries the tick counters of the LAST sync."""

    def _drain(_raise_on: int | None = None) -> SimpleNamespace:
        soil = provider._soil_factory()
        facts: list[Fact] = []
        upserts: list[dict] = []
        retires: list[dict] = []

        def _to_fact(y) -> Fact:
            if isinstance(y, Fact):
                return y
            return Fact(
                uuid=generate_soil_uuid(),
                _type=y["type"],
                realized_at=_now(),
                canonical_at=y.get("canonical_at", _now()),
                data=y.get("data", {}),
                metadata=y.get("metadata", {}),
                integrity_hash=None,
                fidelity="full",
            )

        count = 0
        with soil:
            gen = provider.sync()
            while True:
                try:
                    y = next(gen)
                except StopIteration:
                    break
                count += 1
                if _raise_on is not None and count == _raise_on:
                    gen.close()
                    raise RuntimeError("simulated crash mid-tick")
                if isinstance(y, dict) and y.get("op") == "upsert_entity":
                    fake_core.register(y["key"])
                    upserts.append(y)
                    soil.commit()  # core-first ordering, then soil
                    continue
                if isinstance(y, dict) and y.get("op") == "retire_entity":
                    fake_core.tombstone(y["key"])
                    retires.append(y)
                    soil.commit()
                    continue
                fact = _to_fact(y)
                soil.create_fact(fact)
                soil.commit()  # the runtime commits before resuming
                facts.append(fact)
                provider.create_relations(fact)
        _drain.last = SimpleNamespace(
            facts=facts, upserts=upserts, retires=retires)
        return _drain.last

    _drain.last = SimpleNamespace(facts=[], upserts=[], retires=[])
    return _drain


# ----------------------------------------------------------------- helpers

def by_type(result: SimpleNamespace, fact_type: str) -> list[Fact]:
    return [f for f in result.facts if f._type == fact_type]


def message_by_native(result: SimpleNamespace, native_id: str) -> Fact:
    hits = [f for f in by_type(result, "Message")
            if f.data.get("native_id") == native_id]
    assert len(hits) == 1, f"expected one Message {native_id}, got {len(hits)}"
    return hits[0]


def toolcall_by_native(result: SimpleNamespace, native_id: str) -> Fact:
    hits = [f for f in by_type(result, "ToolCall")
            if f.data.get("native_id") == native_id]
    assert len(hits) == 1, f"expected one ToolCall {native_id}, got {len(hits)}"
    return hits[0]


def install_main_session(projects_root: Path, name: str = "main_session.jsonl",
                         project: str = MAIN_PROJECT,
                         session: str = MAIN_SESSION) -> Path:
    project_dir = projects_root / project
    project_dir.mkdir(parents=True, exist_ok=True)
    path = project_dir / f"{session}.jsonl"
    path.write_bytes(fixture_bytes(name))
    return path


def install_sidechain(projects_root: Path, session: str = MAIN_SESSION,
                      agent: str = "agent-abc123def456",
                      name: str = "sidechain_agent.jsonl",
                      project: str = MAIN_PROJECT,
                      content: bytes | None = None) -> Path:
    subagents = projects_root / project / session / "subagents"
    subagents.mkdir(parents=True, exist_ok=True)
    path = subagents / f"{agent}.jsonl"
    path.write_bytes(content if content is not None else fixture_bytes(name))
    return path


def read_state(provider: ClaudeImporter) -> dict:
    return json.loads(Path(provider.state_path).read_text())


def relations(soil_db: Path, kind: str) -> list[dict]:
    """All stored relations of a kind, read on a fresh connection."""
    from system.soil import Soil

    soil = Soil(soil_db)
    with soil:
        rows = soil._get_connection().execute(
            "SELECT kind, source, source_type, target, target_type "
            "FROM system_relation WHERE kind = ?",
            (kind,),
        ).fetchall()
        return [dict(r) for r in rows]


def live_fact(soil_db: Path, uuid: str) -> dict | None:
    """One item row (uuid, _type, superseded_by), fresh connection."""
    from system.soil import Soil

    soil = Soil(soil_db)
    with soil:
        row = soil._get_connection().execute(
            "SELECT uuid, _type, superseded_by FROM item WHERE uuid = ?",
            (uuid,),
        ).fetchone()
        return dict(row) if row else None


def count_live(soil_db: Path, fact_type: str) -> int:
    """Live (non-superseded) facts of a type, fresh connection."""
    from system.soil import Soil

    soil = Soil(soil_db)
    with soil:
        row = soil._get_connection().execute(
            "SELECT COUNT(*) AS n FROM item WHERE _type = ? "
            "AND superseded_by IS NULL",
            (fact_type,),
        ).fetchone()
        return row["n"]
