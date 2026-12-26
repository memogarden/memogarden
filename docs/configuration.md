# MemoGarden Configuration Reference

**Last Updated:** 2026-11-05
**Version:** RFC-004 v2

Complete reference for MemoGarden environment variables and configuration.

## Environment Variables

### Path Variables (RFC-004 Section 5.3)

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `MEMOGARDEN_SOIL_DB` | Path | `{data_dir}/soil.db` | Soil database file path |
| `MEMOGARDEN_CORE_DB` | Path | `{data_dir}/core.db` | Core database file path |
| `MEMOGARDEN_DATA_DIR` | Path | (verb-based) | Shared data directory |
| `MEMOGARDEN_CONFIG_DIR` | Path | (verb-based) | Configuration directory |
| `MEMOGARDEN_LOG_DIR` | Path | (verb-based) | Log directory |

**Verb-Based Defaults:**

| Verb | `MEMOGARDEN_DATA_DIR` | `MEMOGARDEN_CONFIG_DIR` | `MEMOGARDEN_LOG_DIR` |
|------|----------------------|------------------------|---------------------|
| `serve` | `/var/lib/memogarden` | `/etc/memogarden` | `/var/log/memogarden` |
| `run` | `~/.local/share/memogarden` | `~/.config/memogarden` | `~/.local/state/memogarden/logs` |
| `deploy` | `/data` | `/config` | (stdout only) |

### Runtime Variables (RFC-004 Section 5.3)

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `MEMOGARDEN_VERB` | String | `run` | Deployment verb: `serve`, `run`, or `deploy` |
| `MEMOGARDEN_CONFIG` | Path | (verb-based) | Explicit config file path override |
| `MEMOGARDEN_RESOURCE_PROFILE` | String | `standard` | Resource profile: `embedded` or `standard` |
| `MEMOGARDEN_LOG_LEVEL` | String | (profile) | Logging level: `debug`, `info`, `warning`, `error` |

### Scope Variables (RFC-011)

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `MEMOGARDEN_SCOPE_ENFORCEMENT` | — | **retired 2026-12-26** | **RETIRED (PL-3 code-default flip): scope enforcement is ALWAYS ON.** The env variable is ignored (one startup warning if still set). Enforcement gates API-key requests by the key's active scope per RFC-011 §4.5/§4.9: fact get/query, entity get/query, search (pre-match), explore, the event stream (suppress), and all write gates (amend / relabel / edit / forget / commit_artifact / relation verbs / track). JWT operator sessions are never filtered; providers are never gated (they label at creation per operator policy). Scope minting and scope-policy edits are operator-gated. A launch-time disable flag is deliberately deferred (footgun prevention, operator ruling 2026-12-26) |
| `MEMOGARDEN_DERIVE_INHERIT_SCOPE` | Flag | `on` | SG-9: an unlabeled fact declaring `metadata.derived_from` (a source fact's uuid) inherits that source's current scope labels at creation. Anything but `0` / `false` / `no` / `off` means on. Runs with the enforcement switch off too; under enforcement, a fact added through the API keeps only the inherited labels its requester holds a live grant for |

### Search Variables (api#95)

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `MEMOGARDEN_SEARCH_MODEL_DIR` | Path | `~/memogarden/memogarden-search` | memogarden-search checkout (daemon + index builder); `MEMOGARDEN_TRIAGE_MODEL_DIR` is a legacy alias. Set it for the API and the daemon alike, or their index paths diverge |
| `MEMOGARDEN_EMBED_SOCK` | Path | `~/.local/share/memogarden/triage-model/embed.sock` | Unix socket of the semantic embed daemon (memogarden-search) |
| `MEMOGARDEN_SEARCH_CACHE` | Path | `<MEMOGARDEN_SEARCH_MODEL_DIR>/cache` | Where the semantic index artifacts live; shared with the daemon and the index builder. The API reads only the watermark in `index_state.json` there, to report how far the index is behind |

### Network Variables (RFC-004 Section 5.3)

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `MEMOGARDEN_BIND_ADDRESS` | IP | `127.0.0.1` | Bind address for API server |
| `MEMOGARDEN_BIND_PORT` | Port | `8080` | Bind port for API server |

### Security Variables (RFC-004 Section 5.3)

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `MEMOGARDEN_ENCRYPTION` | String | `disabled` | Encryption mode: `disabled`, `optional`, `required` |

The JWT signing secret is **not** an environment variable: set `security.jwt_secret_key` in the TOML config file. API keys are database records managed via `POST /api-keys/` (prefix `mg_sk_`), not environment variables.

### Gunicorn / Service Variables (user-session units)

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `MEMOGARDEN_BIND` | Host:Port | `127.0.0.1:5000` | gunicorn bind (gunicorn.conf.py reads this, not TOML) |
| `MEMOGARDEN_WORKERS` | Int | `2` | gunicorn workers (user-session unit sets `1`) |
| `MEMOGARDEN_PID_FILE` | Path | `/var/run/memogarden/memogarden.pid` | appliance default; user-session overrides to `/run/user/<uid>/memogarden/` |
| `MEMOGARDEN_ACCESS_LOG` | Path | `/var/log/memogarden/access.log` | appliance default; user-session overrides to `~/.local/state/memogarden/logs/` |
| `MEMOGARDEN_ERROR_LOG` | Path | `/var/log/memogarden/error.log` | appliance default; user-session overrides likewise |
| `MEMOGARDEN_TIMEOUT` / `MEMOGARDEN_GRACEFUL_TIMEOUT` | Int | `30` / `10` | worker timeouts |

The installed user-session unit (`scripts/install-user-service.sh`) sets
`MEMOGARDEN_BIND=127.0.0.1:8600` (8600, not the dev server's 5000 nor the
OAuth callback's 8080) and injects the API key for its heartbeat from
`$REPO_ROOT/.env` via `EnvironmentFile`.

### Provider / Ingestion Config

Registered providers live in the `providers` core.db table (registered via
`memogarden register provider` or `POST /api/v1/providers`); per-provider
config JSON is passed to the provider constructor at run time. The gmail
provider's config keys (account, hacm_path, passphrase_file,
sync_state_path, excluded_ids_path, soil_path, batch_limit) are documented
in [memogarden-gmail-provider](https://github.com/memogarden/memogarden-gmail-provider).

### Docling Document Ingestion (trial 2026-11-26)

The `memogarden-docling-ingest.timer` run
(`providers/docling-extractor/ingest_documents.py`, api venv) reads:

| Env var | Default | Meaning |
|---|---|---|
| `DOCLING_WATCH_DIR` | `~/Documents` | directory scanned for new PDFs |
| `DOCLING_DONE_DIR` | `<watch>/ingested` | mirror directory files are moved to once ingested (skipped by the scan) |
| `DOCLING_SOCK` | `$XDG_RUNTIME_DIR/memogarden-docling/docling.sock` | the worker socket |
| `DOCLING_MAX_CONTENT_CHARS` | `400000` | Artifact `content` cap (`extraction.truncated` set) |
| `MEMOGARDEN_ATTACHMENT_STORE` | `~/.local/share/memogarden/attachments` | content-addressed store root |
| `MEMOGARDEN_DATA_DIR` | (RFC-004 resolution) | pins soil.db/core.db resolution — set by the unit |

The worker unit (`memogarden-docling.service`) additionally sets
`HF_HOME=~/.local/share/memogarden/docling/model-cache` (model weights),
`OMP_NUM_THREADS=8`, and `CUDA_VISIBLE_DEVICES=` (empty — deliberate; the
MX150 is visible to torch but pip torch has no sm_61 kernels). The worker
itself reads `DOCLING_IDLE_EXIT_S` (default 900).

### Precedence Order (RFC-004)

Environment variables take precedence over TOML configuration:

```
Environment Variable > TOML Config > Built-in Default
```

---

## TOML Configuration

### Configuration File Location

By deployment verb:

| Verb | Config Location |
|------|-----------------|
| `serve` | `/etc/memogarden/config.toml` |
| `run` | `~/.config/memogarden/config.toml` |
| `deploy` | `/config/config.toml` |

### Configuration Sections

#### `[runtime]` Section

Runtime parameters and resource profile (RFC-004 Section 5.1):

```toml
[runtime]
resource_profile = "standard"  # "embedded" | "standard"

# Optional: Override individual profile settings
max_view_entries = 1000
max_search_results = 100
fossilization_threshold = 0.90
wal_checkpoint_interval = 60
log_level = "info"
```

**Resource Profile Defaults:**

**embedded** (Raspberry Pi, low-power systems):
- `max_view_entries`: 100
- `max_search_results`: 20
- `fossilization_threshold`: 0.80
- `wal_checkpoint_interval`: 300
- `log_level`: "warning"

**standard** (servers, workstations):
- `max_view_entries`: 1000
- `max_search_results`: 100
- `fossilization_threshold`: 0.90
- `wal_checkpoint_interval`: 60
- `log_level`: "info"

#### `[paths]` Section

Optional path overrides (RFC-004 Section 5.1):

```toml
[paths]
data_dir = "/var/lib/memogarden"
config_dir = "/etc/memogarden"
log_dir = "/var/log/memogarden"
```

#### `[network]` Section

Network configuration:

```toml
[network]
bind_address = "127.0.0.1"
bind_port = 8080
```

#### `[security]` Section

Security settings:

```toml
[security]
encryption = "disabled"
jwt_secret_key = "change-me-in-production"
jwt_expiry_days = 30
```

#### `[api]` Section

API-specific settings:

```toml
[api]
api_v1_prefix = "/api/v1"
cors_origins = ["http://localhost:3000"]
```

#### `[platform]` Section

The unified platform surface (client-platform specification v0.1 §3.1/§8/§11;
RFC-019 §11) — one origin (:7400 class) serving hosted apps under
`/apps/<slug>/`, BFF auth (`/auth/session`, `mg_app_session` cookie), and
instance plumbing (`/-/health`). Guards apply only to the platform listener;
the legacy lane is unaffected.

```toml
[platform]
# Instance identity flag (RFC-019 §3.1): "none" = local password lane only;
# "accounts.memogarden.net" = IdP lanes (advertised via /-/health; endpoints
# land with the IdP phase). Advertised by GET /-/health — clients MUST learn
# it from there rather than assuming.
identity_mode = "none"
# Port of the platform listener; requests with this SERVER_PORT get
# platform-surface treatment (Host allowlist, reserved-path router).
port = 7400
# Extra public hostnames the Host allowlist accepts (webapp mode over the
# tunnel); loopback set {127.0.0.1, localhost, *.memogarden.localhost} is
# always allowed. Any other Host fails closed (spec §11.3).
hostnames = []
# Display name in the /-/health advertisement (default: hostname).
instance_name = "my-memogarden"
# Installed-app root: each immediate subdirectory containing
# memogarden.app.yaml is a hosted app (spec §4).
apps_dir = "~/.local/share/memogarden/apps"
```

Environment overrides: `MEMOGARDEN_IDENTITY_MODE`, `MEMOGARDEN_APPS_DIR`.

---

## Environment Variable Examples

### Example 1: Development Setup

```bash
# Set data directory to current directory
export MEMOGARDEN_DATA_DIR=$(pwd)/data

# Use embedded profile for testing
export MEMOGARDEN_RESOURCE_PROFILE=embedded

# Enable debug logging
export MEMOGARDEN_LOG_LEVEL=debug

# Run server
./scripts/run.sh
```

### Example 2: Production with Custom Paths

```bash
# Use SSD for data
export MEMOGARDEN_DATA_DIR=/mnt/ssd/memogarden

# Bind to all interfaces
export MEMOGARDEN_BIND_ADDRESS=0.0.0.0
export MEMOGARDEN_BIND_PORT=8080

# Use standard profile
export MEMOGARDEN_RESOURCE_PROFILE=standard

# Start service
sudo systemctl start memogarden
```

### Example 3: Container Deployment

```bash
docker run -d \
  -v /mnt/data:/data \
  -e MEMOGARDEN_RESOURCE_PROFILE=standard \
  -e MEMOGARDEN_BIND_ADDRESS=0.0.0.0 \
  -p 8080:8080 \
  memogarden:latest
```

### Example 4: Override Specific Database Paths

```bash
# Separate databases on different disks
export MEMOGARDEN_SOIL_DB=/mnt/fast/ssd/soil.db
export MEMOGARDEN_CORE_DB=/mnt/slow/hdd/core.db

# Run application
./scripts/run.sh
```

---

## Configuration Validation

### Check Current Configuration

```bash
# View configuration
cat /etc/memogarden/config.toml

# Check environment variables
env | grep MEMOGARDEN
```

### Test Configuration

```bash
# Run with debug logging
export MEMOGARDEN_LOG_LEVEL=debug
./scripts/run.sh
```

### Validate Paths

```bash
# Check database paths
python3 -c "
from system.host.environment import get_db_path
print('Soil:', get_db_path('soil'))
print('Core:', get_db_path('core'))
"
```

---

## Common Configuration Patterns

### Pattern 1: Multi-Home Setup

```bash
# Server 1 (Home)
export MEMOGARDEN_BIND_ADDRESS=192.168.1.10
export MEMOGARDEN_DATA_DIR=/home/server1

# Server 2 (Office)
export MEMOGARDEN_BIND_ADDRESS=10.0.0.10
export MEMOGARDEN_DATA_DIR=/office/server2
```

### Pattern 2: Development vs Production

```bash
# Development
export MEMOGARDEN_RESOURCE_PROFILE=standard
export MEMOGARDEN_LOG_LEVEL=debug
export MEMOGARDEN_BIND_ADDRESS=127.0.0.1

# Production
export MEMOGARDEN_RESOURCE_PROFILE=embedded
export MEMOGARDEN_LOG_LEVEL=warning
export MEMOGARDEN_BIND_ADDRESS=0.0.0.0
```

### Pattern 3: Testing with Clean State

```bash
# Use temporary directory for testing
export MEMOGARDEN_DATA_DIR=/tmp/memogarden-test
rm -rf $MEMOGARDEN_DATA_DIR
mkdir -p $MEMOGARDEN_DATA_DIR
./scripts/run.sh
```

---

## Troubleshooting Configuration

### Issue: Configuration Not Applied

**Symptoms:** Settings in config.toml ignored

**Solutions:**
1. Check environment variables take precedence
   ```bash
   env | grep MEMOGARDEN
   ```
2. Verify config file location matches verb
   ```bash
   # For 'serve' verb
   cat /etc/memogarden/config.toml
   ```
3. Check TOML syntax
   ```bash
   python3 -c "import tomllib; tomllib.load(open('/etc/memogarden/config.toml', 'rb'))"
   ```

### Issue: Database Path Wrong

**Symptoms:** Database not found or created in wrong location

**Solutions:**
1. Check `MEMOGARDEN_DATA_DIR`
2. Check explicit `MEMOGARDEN_*_DB` variables
3. Verify path resolution order

### Issue: Port Already in Use

**Symptoms:** "Address already in use" error

**Solutions:**
1. Set different port:
   ```bash
   export MEMOGARDEN_BIND_PORT=8081
   ```
2. Or find and kill process using port:
   ```bash
   sudo lsof -i :8080
   ```

---

## See Also

- [Deployment Guide](deployment.md)
- [Quickstart Guide](quickstart.md)
- [API Reference](api.md)
- RFC-004 v2: Package Structure & Deployment
