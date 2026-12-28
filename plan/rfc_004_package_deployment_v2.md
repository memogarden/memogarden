# RFC-004: Package Structure & Deployment

**Version:** 2.0  
**Status:** Draft  
**Author:** MemoGarden Project  
**Created:** 2026-01-30  
**Updated:** 2026-02-02

> **Amendment (2026-12-26, offline-first stance).** The ratified
> offline-first stance (`notes/offline-first-stance.md`; server
> directive from the sysinfo incident 2026-12-23) layers this RFC:
>
> 1. **§6 (systemd unit templates)** — `After=`/`Wants=`
>    `network-online.target` express boot-time ordering only: the
>    service MUST start and serve loopback with no network at all (the
>    travel crash-loop class, OF-01/P0). The online posture returns
>    only on a stable connection; degraded/offline periods queue work
>    locally (provider timers, drains) and catch up opportunistically.
> 2. **§5.1 config + container image (`MEMOGARDEN_BIND_ADDRESS`)** —
>    the bind surface is re-anchored by the ruled structural split
>    (2026-12-26): the core binds loopback only; non-loopback binds
>    belong to the separate LAN proxy; direct `0.0.0.0` binds by the
>    core process are superseded (including the Docker image ENV
>    default).

> **Amendment (2026-12-28, satellite handshake spec v0.3).** The §12.2
> provider registration schema gains a `type` field —
> `type: server | satellite | app`, optional, default `server`
> (backward compatible with every registered provider today). A
> `type: satellite` registration gates attestation + TLS-leaf minting
> at approval (the loopback satellite's identity material) per the
> protocol spec of record,
> `plan/satellite_handshake_specification_v0_3.md` §4.

## Abstract

This RFC specifies the package structure for MemoGarden's codebase and how development artifacts map to deployed systems. MemoGarden uses explicit command verbs (`serve`, `run`, `deploy`) to determine configuration sources and file locations, with operator-declared resource profiles controlling runtime behavior.

## Motivation

RFC-001 defines security architecture but does not specify:
- How source code is organized in the repository
- How Python packages are structured and distributed
- Where files live after installation per command verb
- How resource profiles affect configuration
- Schema deployment and access patterns

This RFC fills those gaps, enabling consistent development and deployment practices.

**Related:** RFC-007 covers runtime operations; RFC-006 specifies error handling and diagnostics. This document focuses on static structure.

---

## 1. Package Architecture

### 1.1 Core Principles

1. **Unified System Package**: Soil and Core are layers within one system, not separate products
2. **Minimal Dependencies**: the core runs on a small, deliberately chosen set of Python packages — stdlib-first, every dependency audited
3. **Verb-Based Deployment**: Command verb determines config location and defaults
4. **Schema Bundling**: Schemas distributed as package resources, not separate files
5. **Clear Boundaries**: Each package has well-defined responsibility and dependencies

> **Implementation experience (2026-11 review).** The goal and the profile
> schematic stand as written: user install and device (system) install,
> sized by resource profiles — `embedded` targets the Raspberry Pi. What
> the first production deployments taught:
>
> - **User install is proven.** The live deployment is §6.2 realized by a
>   setup script; the verb layer is pending (§2.1 note), not the design.
> - **Resource caps are mandatory, not optional.** Process limits belong
>   to systemd cgroup controls configured per profile (§5.2); the
>   2026-11-12 OOM incident falsified in-process self-limiting
>   (RFC-007 §3.1 amended accordingly).
> - **The deployment is a unit pair** — the server plus a scheduled ingest
>   companion (§6.3); §12.2's heartbeat realized at unit level.
> - **One data root, one resolver.** The data directory resolves from a
>   single authoritative source (env/config), never from CWD fallback: a
>   CWD-vs-WorkingDirectory split-brain occurred 2026-11-05 and was fixed
>   by explicit pinning.

### 1.2 Package Hierarchy

```
memogarden-system     (core functionality)
    ↓ depends on
memogarden-api        (HTTP interface)
    ↓ used by
applications          (budget app, etc.)
```

---

## 2. Development Structure

### 2.1 Repository Layout

MemoGarden uses a multi-repo structure with several separate Git repositories
(listed in the workspace `AGENTS.md`; the three below predate the others):

**memogarden (Root Repository)** - Planning, scripts, meta-configuration
```
/memogarden/                          # Git root: https://github.com/memogarden/memogarden
│
├── plan/                              # RFC documents, PRDs, implementation plans
├── scripts/                           # Development automation
├── docs/                              # Technical documentation
└── .claude/                           # AI agent configuration
```

**memogarden-system (Core Package)** - System functionality
```
/memogarden-system/                   # Git root: https://github.com/memogarden/memogarden-system
├── pyproject.toml                    # Package configuration
├── system/                            # Import as "system"
│   ├── __init__.py
│   ├── soil/                          # Immutable record layer
│   │   ├── __init__.py
│   │   ├── items.py                   # Item CRUD operations
│   │   ├── relations.py               # SystemRelation operations
│   │   └── database.py                # Soil DB connection
│   ├── core/                          # Mutable belief layer
│   │   ├── __init__.py
│   │   ├── entities.py                # Entity CRUD operations
│   │   ├── relations.py               # UserRelation operations
│   │   ├── context.py                 # ContextFrame operations
│   │   └── database.py                # Core DB connection
│   ├── host/                          # OS interface abstraction
│   │   ├── __init__.py
│   │   ├── environment.py             # Path resolution
│   │   ├── filesystem.py              # File operations
│   │   ├── supervision.py             # Readiness signaling
│   │   └── time.py                    # Time utilities
│   ├── schemas/                       # Bundled schemas (copied during build)
│   │   ├── sql/
│   │   │   │   ├── soil.sql
│   │   │   │   └── core.sql
│   │   │   └── types/
│   │   │       ├── items/
│   │   │       └── entities/
│   │   ├── schemas.py                # Schema access utilities
│   │   └── utils/                    # Shared utilities
│   │       ├── __init__.py
│   │       ├── uid.py                # UUID generation
│   │       ├── hashing.py            # Hash chain utilities
│   │       └── validation.py         # JSON Schema validation
â"‚   â"”â"€â"€ tests/
â"”â"€â"€ scripts/                           # Build automation (e.g., copy-schemas.sh)
```

**memogarden-api (API Package)** - HTTP interface
```
/memogarden-api/                      # Git root: https://github.com/memogarden/memogarden-api
â"œâ"€â"€ pyproject.toml                    # Package configuration
â"œâ"€â"€ api/                               # Import as "api"
â"‚   â"œâ"€â"€ __init__.py
â"‚   â"œâ"€â"€ main.py                      # Flask app factory
â"‚   â"œâ"€â"€ v1/                          # API version 1
â"‚   â"‚   â"œâ"€â"€ soil/                    # Soil endpoints
â"‚   â"‚   â"‚   â"œâ"€â"€ items.py
â"‚   â"‚   â"‚   â"”â"€â"€ relations.py
â"‚   â"‚   â"”â"€â"€ core/                    # Core endpoints
â"‚   â"‚       â"œâ"€â"€ entities.py
â"‚   â"‚       â"œâ"€â"€ relations.py
â"‚   â"‚       â"”â"€â"€ context.py
â"‚   â"œâ"€â"€ middleware/                  # Auth, validation
â"‚   â"”â"€â"€ schemas/                     # Request/response schemas
â"”â"€â"€ tests/
```

**memogarden-client (Client SDK)** - Python SDK and `memogarden` CLI
```
/memogarden-client/                   # Git root: https://github.com/memogarden/memogarden-client
├── pyproject.toml                    # Package configuration;
│                                     #   [tool.poetry.scripts] memogarden = "mg_client.cli:main"
├── mg_client/                         # Import as "mg_client"
│   ├── client.py                     # MemoGardenClient / SyncMemoGardenClient
│   ├── auth.py                       # API-key authentication (mg_sk_ keys, Bearer)
│   ├── semantic.py                   # Semantic API (/mg) verb wrappers
│   ├── providers.py                  # Provider registry API (/api/v1/providers) wrapper
│   └── cli.py                        # `memogarden` CLI (verb-first grammar)
└── tests/
```

**Command surfaces:** the `memogarden` name has two distinct surfaces. Domain
verbs (`memogarden register provider`, …) live in **memogarden-client** and
talk to a running server over its API — the CLI is a client like any other.
Server-lifecycle verbs (`memogarden serve|run|deploy`, §3.1) resolve to the
server package's venv (the systemd unit invokes them); they are not part of
the client SDK. The client CLI is placed on PATH by
`scripts/install-cli.sh` (`install`/`uninstall`/`status`; default method
`uv tool install --editable` — no versioning, always current with the
checkout — with a symlink-into-`~/.local/bin` fallback). Server-lifecycle
verbs have no entry point yet; when introduced they will share the
`memogarden` name via verb routing (bare `serve|run|deploy|repair` → server,
`<verb> <noun>` → client), replacing the retired `memogarden-wrapper.sh`.

**Note:** Schemas are bundled into `memogarden-system` during build via `scripts/copy-schemas.sh`. They are not a separate directory in the root repository.

### 2.2 Import Patterns

```python
# Within system package
from system.soil import Item, SystemRelation, Soil
from system.core import Entity, UserRelation, Core
from system.host.environment import get_data_dir, resolve_context
from system.schemas import get_sql_schema, get_type_schema

# From API package
from system.soil import Item, Soil
from system.core import Entity, Core

# From provider package
from system.soil import Item, Soil
from system.host.environment import get_data_dir
```

### 2.3 Package Dependencies

Dependency discipline is the invariant: minimal, audited sets;
stdlib-first in the core; providers never import the API — they meet the
system only through the runtime contract (§12.2).

```
memogarden-system:
  - Python >=3.9
  - minimal audited dependencies (stdlib-first)

memogarden-api:
  - memogarden-system, memogarden-utils
  - server framework + auth/validation libraries

<provider>:
  - runtime contract (§12.2), memogarden-utils
  - provider-specific dependencies
```

Concrete package selections are implementation detail, not invariant;
the shipped sets live in each repo's `pyproject.toml`.

---

## 3. Deployment Mapping

### 3.1 Command Verbs and Configuration Sources

MemoGarden uses explicit command verbs to determine configuration locations:

| Verb | Config Source | Use Case |
|------|--------------|----------|
| `serve` | `/etc/memogarden/config.toml` | System daemon (systemd-managed) |
| `run` | `~/.config/memogarden/config.toml` | User process (development, personal use) |
| `deploy` | Environment variables or `/config/config.toml` | Container (orchestrator-managed) |

**Override:** All verbs accept `--config <path>` to override default location.

### 3.2 Installation Locations by Verb

#### serve (System Daemon)

| Component | Installation Path | Method |
|-----------|-------------------|--------|
| Binary | `/opt/memogarden/bin/memogarden` | Copied by installer |
| Python packages | `/opt/memogarden/venv/lib/python3.x/site-packages/` | venv + pip |
| Databases | `/var/lib/memogarden/soil.db`, `core.db` | Auto-created on init |
| Config | `/etc/memogarden/config.toml` | Created by installer |
| Logs | `/var/log/memogarden/` | Created by installer |
| systemd units | `/etc/systemd/system/memogarden.service` | Copied by installer |
| Runtime state | `/run/memogarden/` | Created by systemd |

**Start command:** `systemctl start memogarden`

#### run (User Process)

| Component | Installation Path | Method |
|-----------|-------------------|--------|
| Binary | `~/.local/bin/memogarden` | Copied by installer |
| Python packages | `~/.local/lib/python3.x/site-packages/` | pip install --user |
| Databases | `~/.local/share/memogarden/soil.db`, `core.db` | Auto-created on init |
| Config | `~/.config/memogarden/config.toml` | Created on first run |
| Logs | `~/.local/state/memogarden/logs/` | Created on first run |
| systemd units | `~/.config/systemd/user/memogarden.service` | Optional |

**Start command:** `memogarden run` or `systemctl --user start memogarden`

#### deploy (Container)

| Component | Installation Path | Method |
|-----------|-------------------|--------|
| Binary | `/usr/local/bin/memogarden` | Copied in Dockerfile |
| Python packages | `/usr/local/lib/python3.x/site-packages/` | pip in Dockerfile |
| Databases | `/data/soil.db`, `core.db` | Volume mount from host |
| Config | `/config/config.toml` or env vars | ConfigMap or env |
| Logs | stdout | Captured by container runtime |

**Start command:** Container entrypoint defaults to `memogarden deploy`

### 3.3 Schema Deployment

Schemas are **bundled into the `memogarden-system` Python package** during build:

```
Source:     /memogarden/schemas/
            ├── sql/
            └── types/

Build:      Copy into package during `python -m build`

Installed:  /opt/memogarden/venv/lib/python3.x/site-packages/system/schemas/
            ├── sql/
            └── types/

Access:     Via importlib.resources in system.schemas module
```

**No separate schema installation required.** Schemas travel with the package.

---

## 4. Path Resolution

### 4.1 Context Resolution

Contexts are determined by command verb, not auto-detection:

```python
def resolve_context(verb: str, config_override: Optional[Path] = None) -> RuntimeContext:
    """
    Map verb to resource locations.
    
    Args:
        verb: Command verb (serve, run, deploy)
        config_override: Optional explicit config path
        
    Returns:
        RuntimeContext with paths, signal method, and defaults
    """
    
    if config_override:
        return RuntimeContext.from_config(config_override)
    
    if verb == "serve":
        return RuntimeContext(
            verb="serve",
            data_dir=Path("/var/lib/memogarden"),
            config_dir=Path("/etc/memogarden"),
            log_dir=Path("/var/log/memogarden"),
            signal_method="systemd"
        )
    
    elif verb == "run":
        return RuntimeContext(
            verb="run",
            data_dir=Path.home() / ".local/share/memogarden",
            config_dir=Path.home() / ".config/memogarden",
            log_dir=Path.home() / ".local/state/memogarden/logs",
            signal_method="stdout"
        )
    
    elif verb == "deploy":
        return RuntimeContext(
            verb="deploy",
            data_dir=Path("/data"),
            config_dir=Path("/config"),
            log_dir=None,  # stdout only
            signal_method="none"  # orchestrator probes /health
        )
```

### 4.2 Path Resolution API

```python
# system/host/environment.py

def get_data_dir(context: RuntimeContext) -> Path:
    """Return data directory for given context."""
    return context.data_dir

def get_db_path(context: RuntimeContext, db_name: str) -> Path:
    """
    Return database file path.
    
    Args:
        context: Runtime context from resolve_context()
        db_name: Database name ('soil' or 'core')
        
    Returns:
        Path to database file
    """
    return context.data_dir / f"{db_name}.db"

def get_config_path(context: RuntimeContext) -> Path:
    """Return config file path."""
    return context.config_dir / "config.toml"

def get_log_dir(context: RuntimeContext) -> Optional[Path]:
    """Return log directory path (None for container)."""
    return context.log_dir
```

---

## 5. Configuration

### 5.1 Config File Format

```toml
# /etc/memogarden/config.toml (serve)
# or ~/.config/memogarden/config.toml (run)

[runtime]
# Resource profile: explicit operator choice
# Options: "embedded" | "standard"
resource_profile = "standard"

# Individual overrides (optional)
# Defaults derived from resource_profile, but can be overridden:
# max_view_entries = 1000          # embedded: 100, standard: 1000
# max_search_results = 100         # embedded: 20, standard: 100
# fossilization_threshold = 0.90   # embedded: 0.80, standard: 0.90
# wal_checkpoint_interval = 60     # embedded: 300, standard: 60
# log_level = "info"               # embedded: "warning", standard: "info"

[paths]
# Path overrides (optional, defaults from verb context)
# data_dir = "/var/lib/memogarden"
# config_dir = "/etc/memogarden"
# log_dir = "/var/log/memogarden"

[network]
bind_address = "127.0.0.1"
bind_port = 8080

[security]
encryption = "disabled"  # "disabled" | "optional" | "required"
# key_file = "/etc/memogarden/encryption.key"  # If encryption enabled
```

### 5.2 Resource Profiles

Resource profiles control operational parameters. Profiles are **operator-declared**, not hardware-detected.

**embedded:**
- Target: Raspberry Pi, embedded systems, low-power hardware (<2GB RAM)
- Characteristics:
  - `max_view_entries`: 100
  - `max_search_results`: 20
  - `fossilization_threshold`: 0.80 (80% capacity)
  - `wal_checkpoint_interval`: 300 seconds
  - `log_level`: "warning"

**standard (default):**
- Target: Laptops, desktops, servers, containers (≥2GB RAM)
- Characteristics:
  - `max_view_entries`: 1000
  - `max_search_results`: 100
  - `fossilization_threshold`: 0.90 (90% capacity)
  - `wal_checkpoint_interval`: 60 seconds
  - `log_level`: "info"

**Setting:** Declared in `config.toml` or via `--resource-profile` flag. Individual parameters can be overridden.

**Enforcement points.** Profile parameters bind at two levels. *Process
resource controls* (memory ceilings, CPU weight) belong to the systemd
unit — per-profile drop-ins or the templates of §6 — because the operating
system, not the process, must own survivability: an over-limit process is
throttled, killed, and retried cleanly, where in-process self-limiting
that fails to anticipate a spike takes the whole machine into swap
(2026-11-12 incident). *Application tunables* (view sizes, checkpoint
intervals, log level) flow through configuration as above. The `embedded`
profile is expected to always carry explicit process caps.

### 5.3 Container Configuration via Environment

Container deployments prefer environment variables over config files:

| Variable | Purpose | Example |
|----------|---------|---------|
| `MEMOGARDEN_RESOURCE_PROFILE` | Set resource profile | `standard` |
| `MEMOGARDEN_BIND_ADDRESS` | Override bind address | `0.0.0.0` |
| `MEMOGARDEN_BIND_PORT` | Override bind port | `8080` |
| `MEMOGARDEN_LOG_LEVEL` | Override log level | `info` |
| `MEMOGARDEN_ENCRYPTION` | Encryption mode | `disabled` |
| `MEMOGARDEN_VERB` | Deployment verb context | `run` |
| `MEMOGARDEN_DATA_DIR` | Data root (explicit pin) | `/var/lib/memogarden` |
| `MEMOGARDEN_PROVIDER_ROOTS` | Provider code origin pins (§12.2) | colon-separated paths |
| `MEMOGARDEN_BIND` | Combined bind address:port (as-built spelling) | `127.0.0.1:8600` |

Environment variables take precedence over config file values. Originally
scoped to containers, this layer is the general transport for unit-based
deployments (systemd `Environment=` / `EnvironmentFile=`) and is what ships
today; `MEMOGARDEN_BIND` (combined) is the as-built form of the
`BIND_ADDRESS`/`BIND_PORT` pair above. Port convention: the server binds
**8600** — 8080 belongs to the OAuth consent callback server, 5000 to the
dev server.

---

## 6. systemd Unit Templates

### 6.1 System Service Unit

Created at `/etc/systemd/system/memogarden.service` by `memogarden install`:

```ini
[Unit]
Description=MemoGarden Personal Information System
Documentation=https://docs.memogarden.org
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=memogarden
Group=memogarden

# Resource profile read from /etc/memogarden/config.toml
ExecStart=/opt/memogarden/bin/memogarden serve

# Working directory
WorkingDirectory=/var/lib/memogarden

# Restart policy
Restart=on-failure
RestartSec=5s

# Hardening
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/lib/memogarden /var/log/memogarden

# Logging
StandardOutput=journal
StandardError=journal
SyslogIdentifier=memogarden

[Install]
WantedBy=multi-user.target
```

**Note:** Resource limits (MemoryMax, CPUQuota) are NOT specified in the unit file. They are applied at runtime based on `resource_profile` in config.toml if needed. See RFC-007 for details.

### 6.2 User Service Unit

Created at `~/.config/systemd/user/memogarden.service` by `memogarden install --user`:

```ini
[Unit]
Description=MemoGarden Personal Information System (User)
Documentation=https://docs.memogarden.org

[Service]
Type=simple

# Resource profile read from ~/.config/memogarden/config.toml
ExecStart=%h/.local/bin/memogarden serve

# Working directory
WorkingDirectory=%h/.local/share/memogarden

# Restart policy
Restart=on-failure
RestartSec=5s

[Install]
WantedBy=default.target
```

**Lingering semantics.** A user install is session-scoped: it starts at
login and stops at logout, and enables lingering only by explicit operator
decision. This — more than file locations — is the boundary between the
two install modes: a device install is survived-by-design
(`multi-user.target`, lingered daemon user); a user install belongs to the
session it serves.

### 6.3 Ingest Companion Units (timer + oneshot)

The provider runtime (§12.2) runs in-server; its scheduled heartbeat is a
*unit pair* alongside the server, not a separate daemon:

```ini
# ~/.config/systemd/user/memogarden-ingest.timer
#   (or /etc/systemd/system/ for device installs)
[Timer]
OnCalendar=hourly
AccuracySec=5min
Persistent=false
Unit=memogarden-ingest.service

# .../memogarden-ingest.service  (oneshot)
[Service]
Type=oneshot
TimeoutStartSec=30min
# Triggers the server's provider-run endpoint with a restricted-
# capability key (RFC-013 E3); the server does the work in-process.
ExecStart=/usr/bin/curl -sf -X POST -H "X-API-Key: ${MEMOGARDEN_API_KEY}" ...
```

Resource caps apply to **both** units — the ingest oneshot is the
memory-heavy one — configured per profile (§5.2) as drop-ins.

---

## 7. Package Distribution

### 7.1 Build Process

```bash
# Build memogarden-system
cd /path/to/memogarden-system
./scripts/copy-schemas.sh  # Copy schemas into package
python -m build
ls dist/  # memogarden_system-0.1.0-py3-none-any.whl

# Build memogarden-api
cd /path/to/memogarden-api
python -m build
ls dist/  # memogarden_api-0.1.0-py3-none-any.whl
```

### 7.2 Distribution Methods

| Method | Use Case | Command |
|--------|----------|---------|
| **PyPI** | Public release | `pip install memogarden-system` |
| **Private PyPI** | Organization-internal | `pip install --index-url=<url> memogarden-system` |
| **Wheel file** | Air-gapped systems | `pip install memogarden_system-0.1.0-py3-none-any.whl` |
| **Git** | Development | `pip install git+https://github.com/memogarden/memogarden-system.git` |

### 7.3 Version Management

```toml
# memogarden-system/pyproject.toml
[project]
name = "memogarden-system"
version = "0.1.0"  # Semantic versioning

# memogarden-api/pyproject.toml
[project]
name = "memogarden-api"
version = "0.1.0"
dependencies = [
    "memogarden-system>=0.1.0,<0.2.0"  # Pin to compatible minor version
]
```

---

## 8. Installation Overview

**Detailed installation procedures are specified in RFC-007 §2.** This section provides a brief summary of what gets installed.

### 8.1 System Installation

```bash
sudo memogarden install [--resource-profile {embedded|standard|auto}]
```

Creates:
- Binary at `/opt/memogarden/bin/memogarden`
- Config at `/etc/memogarden/config.toml`
- systemd unit at `/etc/systemd/system/memogarden.service`
- Directories: `/var/lib/memogarden/`, `/var/log/memogarden/`
- Service user `memogarden:memogarden`

### 8.2 User Installation

```bash
memogarden install --user [--resource-profile {embedded|standard|auto}]
```

Creates:
- Binary at `~/.local/bin/memogarden`
- Config at `~/.config/memogarden/config.toml`
- systemd unit at `~/.config/systemd/user/memogarden.service` (optional)
- Directories: `~/.local/share/memogarden/`, `~/.local/state/memogarden/logs/`
- Desktop entry at `~/.local/share/applications/memogarden.desktop` (optional)

### 8.3 Container Build

Dockerfile example:

```dockerfile
FROM python:3.11-slim

# Install MemoGarden
COPY memogarden /usr/local/bin/memogarden
RUN chmod +x /usr/local/bin/memogarden && \
    pip install memogarden-system memogarden-api

# Data volumes
VOLUME ["/data", "/config"]

# Container defaults
ENV MEMOGARDEN_BIND_ADDRESS=0.0.0.0
ENV MEMOGARDEN_BIND_PORT=8080
ENV MEMOGARDEN_RESOURCE_PROFILE=standard

# Health check
HEALTHCHECK --interval=30s --timeout=3s \
    CMD curl -f http://localhost:8080/health || exit 1

# Entry point
ENTRYPOINT ["/usr/local/bin/memogarden"]
CMD ["deploy"]
```

---

## 9. Testing Strategy

### 9.1 Unit Tests

```python
# memogarden-system/tests/test_host/test_environment.py

import pytest
from system.host.environment import resolve_context, get_db_path

def test_resolve_context_serve():
    ctx = resolve_context("serve")
    assert ctx.data_dir == Path("/var/lib/memogarden")
    assert ctx.config_dir == Path("/etc/memogarden")
    assert ctx.signal_method == "systemd"

def test_resolve_context_run():
    ctx = resolve_context("run")
    assert ctx.data_dir == Path.home() / ".local/share/memogarden"
    assert ctx.signal_method == "stdout"

def test_get_db_path():
    ctx = resolve_context("serve")
    path = get_db_path(ctx, "soil")
    assert path == Path("/var/lib/memogarden/soil.db")
```

### 9.2 Integration Tests

```python
# memogarden-system/tests/test_integration/test_soil_init.py

import tempfile
from pathlib import Path
from system.soil import Soil
from system.host.environment import RuntimeContext

def test_soil_init_creates_database():
    with tempfile.TemporaryDirectory() as tmpdir:
        ctx = RuntimeContext(
            verb="test",
            data_dir=Path(tmpdir),
            config_dir=Path(tmpdir),
            log_dir=None,
            signal_method="none"
        )
        
        db_path = ctx.data_dir / "soil.db"
        soil = Soil(db_path=db_path)
        
        assert db_path.exists()
        assert soil.conn is not None
```

### 9.3 Verb-Specific Tests

Tests should verify correct behavior for each verb:

```python
@pytest.mark.parametrize("verb,expected_signal", [
    ("serve", "systemd"),
    ("run", "stdout"),
    ("deploy", "none"),
])
def test_context_resolution_per_verb(verb, expected_signal):
    ctx = resolve_context(verb)
    assert ctx.signal_method == expected_signal
```

---

## 10. Migration Path

### 10.1 From v1.0 Structure

v1.0 had profile auto-detection and less explicit verb mapping. Migration:

1. **Update `system.host.environment`** to use verb-based resolution
2. **Remove hardware detection** from profile logic
3. **Update config.toml** to include explicit `resource_profile` parameter
4. **Update systemd units** to use verb commands (`memogarden serve`)
5. **Test installation** on each verb type
6. **Update documentation** (README, installation guides)

### 10.2 Backward Compatibility

Old configs without `resource_profile` default to `standard`:

```python
def load_config(path: Path) -> Config:
    """Load config with backward compatibility."""
    config = toml.load(path)
    
    if "runtime" not in config:
        config["runtime"] = {}
    
    if "resource_profile" not in config["runtime"]:
        # Legacy config: default to standard
        config["runtime"]["resource_profile"] = "standard"
    
    return Config(**config)
```

---

## 11. Open Questions

1. **Multi-package versioning**: Should memogarden-system and memogarden-api share version numbers or evolve independently?
   - **Recommendation:** Independent versions, with API declaring compatible system version range

2. **Schema versioning**: How to handle schema evolution across package versions?
   - **Deferred:** Will address in Schema Migration RFC (future work)

3. **Provider registration**: Should providers be discovered via entry points or explicit configuration?
   - **Resolved (2026-11-05):** Neither — registration is an API resource backed by a
     server-side registry, and providers execute in-process in the server. See §12.2
     (supersedes the entry-point discovery sketch previously in §12.2).

4. **Wheel bundling**: Should we provide meta-packages that install system + api together?
   - **Recommendation:** Yes, create `memogarden` meta-package for convenience

5. **Offline installation**: What's the recommended process for air-gapped environments?
   - **Answered:** Wheel file distribution (Section 7.2)

---

## 12. Future Work

### 12.1 Schema Migrations

Alembic-style migration system:

```
system/schemas/migrations/
├── 001_initial.sql
├── 002_add_fidelity.sql
└── 003_add_context_frames.sql
```

### 12.2 Provider Registration (supersedes entry-point discovery)

Providers execute **inside the server process** — the process that owns the
databases per the PRD's client-server process model. They are not sidecar
processes and never open the SQLite files directly. Registration is an **API
resource**, not a config file or a packaging entry point.

**Registry:** `providers` table in core.db — an infrastructure table alongside
`api_keys`, explicitly outside the entity/delta machinery (deployment config,
not user state). Columns: name, module, class, interval, enabled, description,
config JSON, plus server-owned bookkeeping (registered_at, last_run_at,
last_status, next_due_at).

**Endpoints** (auth: existing JWT / API-key middleware; API keys travel
via the `X-API-Key` header per docs/api.md — Bearer-for-API-keys is
undecided, memogarden-api issue #19):

| Endpoint | Meaning |
|----------|---------|
| `POST /api/v1/providers` | Register a provider |
| `GET /api/v1/providers` | List providers with status |
| `GET /api/v1/providers/{name}` | Single provider status |
| `PATCH /api/v1/providers/{name}` | Enable/disable, update config/interval |
| `POST /api/v1/providers/run` | Run all due providers (heartbeat entry point; 202 + triggered run ids) |
| `POST /api/v1/providers/{name}/run` | Trigger a run (async: 202 + run id; single-flight lock per provider) |

**Execution:** systemd timers remain the heartbeat (per the PRD process model,
scheduled ingestion runs as user timers). A timer pokes the run endpoint; the
server decides due-ness from each provider's `interval` against `last_run_at`
and executes due providers in-process. Provider credentials stay in HACM; the
registry stores references only.

**CLI:** `memogarden register provider` (memogarden-client) is a thin
authenticated client of these endpoints, using the verb-first grammar that
mirrors RFC-005 semantic verbs (`memogarden <verb> <noun> …`).

**Registration request schema** (`POST /api/v1/providers`):

```json
{
  "name": "gmail",                         // required; slug ^[a-z][a-z0-9_-]{0,63}$
  "module": "gmail_importer.provider",     // required; importable Python module
  "class": "GmailProvider",                // required; conforms to Provider Protocol (PRD)
  "interval": 3600,                        // optional; seconds between runs, >= 60 (default 3600)
  "enabled": true,                         // optional; default true
  "description": "Gmail inbox ingestion",  // optional; human-readable
  "config": { }                            // optional; provider-specific JSON object
}
```

Constraints:

- `config` is opaque to the server (PRD: Core does not know provider-specific
  schemas). It MUST contain **references, not secrets** — credential material
  stays in HACM; file paths (`~`-form allowed) are expanded with the server
  process's HOME, which is mode-dependent per §3.2 (`run` vs `serve`).
- At registration the server imports `module`, verifies `class` conforms to
  the Provider Protocol, and derives `capabilities` (e.g.
  `["sync", "create_relations"]`). A provider module that fails to import at
  server startup degrades to disabled + diagnostic and never blocks startup
  (PRD always-available-startup).
- Registering an already-registered `name` returns **409 Conflict**; changes
  go through `PATCH`.

**Origin pin (the arbitrary-code boundary):** registration executes
`importlib` — without limits, an API-key holder could load any module on
the server's `sys.path` as the server user. The server therefore accepts
only modules whose origin resolves under an allowlisted **provider root**
(2026-11-05, api PR #14):

- Roots: `MEMOGARDEN_PROVIDER_ROOTS` (os.pathsep-separated) overrides;
  default `$MEMOGARDEN_DATA_DIR/providers` when the data dir is pinned;
  nothing configured = unpinned (development mode).
- A **plugin-dir loader** loads `<root>/<name>.py` or
  `<root>/<name>/__init__.py` by bare module name — dropping a provider
  file into a root and registering it needs no venv work. Installed
  providers (Poetry path-dep checkouts, e.g. the future
  `memogarden-gmail-provider`) import normally with their checkout under
  a configured root.
- Realpath both sides (symlinked editable installs); namespace packages
  rejected. Execution re-checks the origin at run time — tightening the
  roots between registration and run fails the run, it never executes.
- This is activation control, **not** a sandbox: the operator decides
  what code exists in the roots. Genuinely untrusted providers would
  need process-level isolation, deliberately out of scope.

**Response (201)** echoes the request fields plus server-assigned ones:
`capabilities`, `registered_at`, `last_run_at`, `last_status`, `next_due_at`.

### 12.3 Multi-Platform Binary Distribution

- Pre-built binaries for Linux (x86_64, ARM)
- macOS packages (.pkg, Homebrew)
- Windows installers (.msi, chocolatey)

---

## References

- RFC-001 v5: Security & Operations Architecture
- RFC-002 v5: Relation Time Horizon & Fossilization
- RFC-003 v5: Context Capture Mechanism
- RFC-006 v1: Error Handling & Diagnostics
- RFC-007 v2: Runtime Operations (this document's companion)
- PRD v0.10.0: MemoGarden Personal Information System
- Python Packaging User Guide: https://packaging.python.org/

---

## Revision History

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2026-01-30 | Initial draft |
| 2.0 | 2026-02-02 | **Major revision**: Verb-based deployment, explicit resource profiles, removed hardware detection, added systemd unit templates, clarified config structure |
| 2.1 | 2026-11-05 | Provider registration resolved: server-side registry + API-resource registration + in-process execution (§12.2, supersedes entry-point discovery); added memogarden-client repo and `memogarden` CLI entry point to §2.1; documented client vs server command surfaces |
| 2.2 | 2026-11-05 | §12.2 origin pin: registration activates operator-placed code only (provider roots, plugin-dir loader, runtime re-check); auth transport note (X-API-Key canonical, Bearer-for-API-keys undecided) |
| 2.3 | 2026-11-21 | Schematic review after first production deployments — goal and profile architecture unchanged: §5.2 enforcement points (systemd cgroup controls per profile; in-process self-limiting demoted), §5.3 canonical env-var set as shipped + port convention, §6 lingering semantics + §6.3 ingest companion units, §1.1 dependency-principle wording, implementation-experience note. |
| 2.4 | 2026-12-28 | §12.2 registration schema gains `type: server \| satellite \| app` (optional, default `server`); a `type: satellite` registration gates attestation + TLS-leaf minting at approval (satellite handshake spec v0.3 §4) |

---

**Status:** Draft  
**Next Steps:**
1. Review and approve verb-based deployment model
2. Review resource profile declarations (embedded/standard)
3. Implement `system.host.environment.resolve_context()`
4. Update build scripts for schema bundling
5. Test installation on all verbs
6. See RFC-007 for runtime operations and installation procedures

---

**END OF RFC**
