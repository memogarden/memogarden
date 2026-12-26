#!/usr/bin/env bash
# TENTATIVE (memogarden/memogarden#1): this script works on the dev machine
# but the installation procedure is not finalised — fresh-machine install
# has never been rehearsed end to end. Expect churn.
# Install MemoGarden as a user-session systemd service (PRD: Process Model
# and Service Units — user-session mode).
#
# Semantics (deliberate, see PRD):
#   - starts at login, shuts down at logout (WantedBy=default.target)
#   - NO lingering by default; surviving logout is appliance mode's job
#   - no root, no dedicated system user; XDG paths per RFC-004 `run` verb
#
# Usage:
#   install-user-service.sh install [--bind HOST:PORT] [--platform-bind HOST:PORT]
#                                   [--no-platform-bind] [--with-ingest-timer]
#                                   [--ingest-account EMAIL] [--ingest-limit N]
#                                   [--print-only]
#   install-user-service.sh uninstall
#   install-user-service.sh status
#
# The server binds 127.0.0.1:8600 by default — NOT 8080, which belongs to
# the OAuth consent callback server, and NOT 5000, the dev server's port.
#
# Operator env preservation (A2, 2026-12-26): before writing memogarden.service
# the generator reads the EXISTING live unit plus every
# memogarden.service.d/*.conf drop-in and carries each Environment= line it
# does not itself own — or owns with a DIFFERENT value (e.g. an operator-added
# LAN bind slot inside MEMOGARDEN_BINDS) — into
# memogarden.service.d/local-overrides.conf. systemd parses drop-ins after the
# main unit, so preserved values override the generated ones: a reinstall can
# never again silently drop operator env (the 12-23 trap — a reinstall lost
# the hand-added LAN bind + MEMOGARDEN_SCOPE_ENFORCEMENT). Edit or remove
# preserved env in the drop-in, not in the generated unit; other drop-ins
# (e.g. memory-cap.conf) are never touched. MEMOGARDEN_SCOPE_ENFORCEMENT is
# deliberately NOT emitted (retired by the A1 code-default slice — the api
# ignores the flag now); a preserved operator line, if present, still wins.
# Run `install --print-only` to preview the generated unit + drop-in without
# touching the live unit.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"

COMMAND="${1:-install}"
shift || true

BIND="127.0.0.1:8600"
PLATFORM_BIND="127.0.0.1:7400"
WITH_INGEST_TIMER=0
INGEST_ACCOUNT=""
INGEST_LIMIT=10
PRINT_ONLY=0
BIND_EXPLICIT=0

API_DIR="$REPO_ROOT/memogarden-api"
API_VENV="$API_DIR/.venv"
INGEST_VENV="$REPO_ROOT/providers/gmail-importer/.venv"

UNIT_DIR="$HOME/.config/systemd/user"
STATE_DIR="$HOME/.local/state/memogarden/logs"
DATA_DIR="$HOME/.local/share/memogarden"
DROPIN_DIR="$UNIT_DIR/memogarden.service.d"
DROPIN="$DROPIN_DIR/local-overrides.conf"

while [ $# -gt 0 ]; do
    case "$1" in
        --bind) BIND="$2"; BIND_EXPLICIT=1; shift 2 ;;
        --platform-bind) PLATFORM_BIND="$2"; BIND_EXPLICIT=1; shift 2 ;;
        --no-platform-bind) PLATFORM_BIND=""; BIND_EXPLICIT=1; shift ;;
        --with-ingest-timer) WITH_INGEST_TIMER=1; shift ;;
        --ingest-account) INGEST_ACCOUNT="$2"; shift 2 ;;
        --ingest-limit) INGEST_LIMIT="$2"; shift 2 ;;
        --print-only) PRINT_ONLY=1; shift ;;
        *) echo "Unknown option: $1" >&2; exit 2 ;;
    esac
done

# --print-only only makes sense for install
if [ "$PRINT_ONLY" = 1 ] && [ "$COMMAND" != "install" ]; then
    echo "ERROR: --print-only only applies to 'install'" >&2
    exit 2
fi

fail() { echo "ERROR: $*" >&2; exit 1; }
warn() { echo "WARNING: $*" >&2; }

# ---- operator env preservation (A2) -----------------------------------------

# Env keys the generator owns: it emits these lines into memogarden.service
# itself. Echo the value the generator would emit for KEY; non-zero exit means
# the generator does not emit that key at all (so any live line for it is
# operator-added).
generator_owned_value() {
    case "$1" in
        MEMOGARDEN_VERB)           printf '%s' "run" ;;
        MEMOGARDEN_BINDS)          printf '%s' "$BIND,$PLATFORM_BIND" ;;
        MEMOGARDEN_BIND)           printf '%s' "$BIND" ;;
        MEMOGARDEN_PID_FILE)       printf '%s' "%t/memogarden/memogarden.pid" ;;
        MEMOGARDEN_ACCESS_LOG)     printf '%s' "$STATE_DIR/access.log" ;;
        MEMOGARDEN_ERROR_LOG)      printf '%s' "$STATE_DIR/error.log" ;;
        MEMOGARDEN_WORKER_CLASS)   printf '%s' "gthread" ;;
        MEMOGARDEN_WORKERS)        printf '%s' "1" ;;
        MEMOGARDEN_THREADS)        printf '%s' "12" ;;
        MEMOGARDEN_DATA_DIR)       printf '%s' "$DATA_DIR" ;;
        MEMOGARDEN_PROVIDER_ROOTS) printf '%s' "$DATA_DIR/providers:$REPO_ROOT/providers" ;;
        *) return 1 ;;
    esac
}

# Expand the systemd unit specifiers the live unit may use (%h, %t) so values
# written in specifier notation compare equal to the generator's absolute-path
# emissions. Both sides of the comparison go through this.
normalize_specifiers() {
    local v="$1"
    v="${v//%h/$HOME}"
    v="${v//%t/${XDG_RUNTIME_DIR:-/run/user/$(id -u)}}"
    printf '%s' "$v"
}

trim_ws() {
    local s="$1"
    s="${s#"${s%%[![:space:]]*}"}"
    s="${s%"${s##*[![:space:]]}"}"
    printf '%s' "$s"
}

# Preserved operator env: PRESERVE_LINE[key] = raw Environment= line as found,
# PRESERVE_SRC[key] = file it came from.
declare -A PRESERVE_LINE=()
declare -A PRESERVE_SRC=()

# Read the EXISTING live unit (if any) + every memogarden.service.d/*.conf
# drop-in and fill the PRESERVE_* maps. A key is preserved when the generator
# does not emit it at all, or when its current value differs from what the
# generator would emit (specifiers normalized on BOTH sides) — i.e. exactly
# the env the generator would otherwise silently drop. Later sources win,
# mirroring systemd (drop-ins parse after the main unit). Only the single-var
# `Environment=KEY=VALUE` form is parsed; other forms warn and are skipped.
harvest_operator_env() {
    local sources=() f src line rest key value gen n_gen n_cur
    if [ -f "$UNIT_DIR/memogarden.service" ]; then
        sources+=("$UNIT_DIR/memogarden.service")
    fi
    shopt -s nullglob
    for f in "$DROPIN_DIR"/*.conf; do
        sources+=("$f")
    done
    shopt -u nullglob

    for src in "${sources[@]}"; do
        while IFS= read -r line || [ -n "$line" ]; do
            line="$(trim_ws "$line")"
            case "$line" in
                Environment=*) rest="${line#Environment=}" ;;
                *) continue ;;
            esac
            key="$(trim_ws "${rest%%=*}")"
            if [[ ! "$key" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
                warn "unparseable Environment= line in $src (NOT preserved): $line"
                continue
            fi
            if [[ "$rest" == *=* ]]; then
                value="${rest#*=}"
            else
                value=""   # bare `Environment=KEY` sets an empty value
            fi
            if gen="$(generator_owned_value "$key")"; then
                n_gen="$(normalize_specifiers "$gen")"
                n_cur="$(normalize_specifiers "$value")"
                if [ "$n_cur" = "$n_gen" ]; then
                    continue   # generator owns this key, value unchanged
                fi
            fi
            PRESERVE_LINE["$key"]="$line"
            PRESERVE_SRC["$key"]="$src"
        done < "$src"
    done
}

# Short source label for display
preserve_source_label() {
    case "${PRESERVE_SRC[$1]}" in
        */memogarden.service) printf '%s' "live unit" ;;
        *) printf '%s' "${PRESERVE_SRC[$1]##*/}" ;;
    esac
}

# Warn when a preserved MEMOGARDEN_BINDS would shadow an explicit CLI bind
warn_bind_shadowing() {
    if [ -n "${PRESERVE_LINE[MEMOGARDEN_BINDS]:-}" ] && [ "$BIND_EXPLICIT" = 1 ]; then
        warn "MEMOGARDEN_BINDS is preserved in $DROPIN and OVERRIDES this run's --bind/--platform-bind value;"
        warn "edit (or delete the line in) the drop-in to change the effective binds"
    fi
}

# Write the local-overrides drop-in to the file given as $1 (real path or
# print-only temp file). Header carries the pinned convention sentence.
write_local_overrides() {
    local key keys
    {
        printf '# Operator overrides — preserved by install-user-service.sh %s; delete\n' "$(date +%Y-%m-%d)"
        printf '# lines here to drop them.\n'
        printf '#\n'
        printf '# These Environment= values override the matching lines in memogarden.service\n'
        printf '# (systemd parses drop-ins after the main unit). Reinstall keeps them; edit or\n'
        printf '# remove them HERE, not in the generated unit.\n'
        printf '[Service]\n'
        keys="$(printf '%s\n' "${!PRESERVE_LINE[@]}" | sort)"
        while IFS= read -r key; do
            [ -n "$key" ] || continue
            printf '%s\n' "${PRESERVE_LINE[$key]}"
        done <<< "$keys"
    } > "$1"
}

# ---- unit text emitters (shared by real install and --print-only) -----------

emit_memogarden_service() {
    cat <<UNIT
# MemoGarden user-session server. Generated by scripts/install-user-service.sh;
# edits here are overwritten on reinstall — operator env overrides live in
# memogarden.service.d/local-overrides.conf (preserved across reinstalls).
[Unit]
Description=MemoGarden personal server (user session)
After=network.target

[Service]
Type=simple
ExecStart=$API_VENV/bin/gunicorn --config $API_DIR/gunicorn.conf.py --chdir $API_DIR api.main:app
Environment=MEMOGARDEN_VERB=run
# Both binds ride the conf via MEMOGARDEN_BINDS (comma-separated; falls back
# to MEMOGARDEN_BIND, then the default). Do NOT add CLI --bind flags here —
# gunicorn's CLI -b REPLACES the conf-file bind (observed 2026-12-13: a CLI
# platform bind silently removed the legacy 8600 bind).
Environment=MEMOGARDEN_BINDS=$BIND,$PLATFORM_BIND
Environment=MEMOGARDEN_BIND=$BIND
Environment=MEMOGARDEN_PID_FILE=%t/memogarden/memogarden.pid
Environment=MEMOGARDEN_ACCESS_LOG=$STATE_DIR/access.log
Environment=MEMOGARDEN_ERROR_LOG=$STATE_DIR/error.log
Environment=MEMOGARDEN_WORKER_CLASS=gthread
Environment=MEMOGARDEN_WORKERS=1
Environment=MEMOGARDEN_THREADS=12
# Pin the data dir explicitly: gunicorn --chdir overrides WorkingDirectory,
# and without this the resolver's CWD fallback points the server at the
# repo pair while the ingest unit uses $DATA_DIR (split-brain, fixed 2026-11-05).
Environment=MEMOGARDEN_DATA_DIR=$DATA_DIR
Environment=MEMOGARDEN_PROVIDER_ROOTS=$DATA_DIR/providers:$REPO_ROOT/providers
# Scope enforcement is code-default ON (A1); the MEMOGARDEN_SCOPE_ENFORCEMENT
# env flag is retired and deliberately NOT emitted here.
WorkingDirectory=$DATA_DIR
RuntimeDirectory=memogarden
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
UNIT
}

emit_ingest_service() {
    cat <<UNIT
# MemoGarden scheduled email ingestion, single pass:
#   heartbeat   POST /api/v1/providers/run — the server runs every due
#               work item in-process (providers, and every active provider
#               account per RFC-012; gmail = historyId sync of NEW mail
#               PLUS binary attachment extraction, in the provider contract
#               since RFC-012 §4.9 / 2026-11-20 — the standalone CLI pass
#               and the retired progressive backfill "ingest next" remain
#               MANUAL recovery paths only)
[Unit]
Description=MemoGarden scheduled email ingestion

[Service]
Type=oneshot
WorkingDirectory=$DATA_DIR
Environment=MEMOGARDEN_DATA_DIR=$DATA_DIR
EnvironmentFile=$REPO_ROOT/.env
ExecStart=/usr/bin/curl -sf -X POST -H "X-API-Key: \${MEMOGARDEN_API_KEY}" -H "Content-Type: application/json" http://127.0.0.1:8600/api/v1/providers/run
UNIT
}

emit_ingest_timer() {
    cat <<'UNIT'
# Session-scoped hourly trigger: fires only while the user is logged in
# (no Persistent catch-up — that would defeat the login/logout lifecycle).
[Unit]
Description=Run MemoGarden email ingestion hourly

[Timer]
OnCalendar=hourly
AccuracySec=5min
Persistent=false
Unit=memogarden-ingest.service

[Install]
WantedBy=timers.target
UNIT
}

# ---- commands ---------------------------------------------------------------

# Print-only scratch dir (empty outside --print-only); cleaned on exit.
OUT_DIR=""
cleanup_out_dir() {
    if [ -n "$OUT_DIR" ]; then
        rm -rf "$OUT_DIR"
    fi
}
trap cleanup_out_dir EXIT

do_print_only() {
    local key keys will_write_dropin
    OUT_DIR="$(mktemp -d "${TMPDIR:-/tmp}/memogarden-printonly.XXXXXX")"

    harvest_operator_env
    warn_bind_shadowing

    emit_memogarden_service > "$OUT_DIR/memogarden.service"
    will_write_dropin=0
    if [ "${#PRESERVE_LINE[@]}" -gt 0 ] || [ -f "$DROPIN" ]; then
        will_write_dropin=1
        write_local_overrides "$OUT_DIR/local-overrides.conf"
    fi
    if [ "$WITH_INGEST_TIMER" = 1 ]; then
        emit_ingest_service > "$OUT_DIR/memogarden-ingest.service"
        emit_ingest_timer > "$OUT_DIR/memogarden-ingest.timer"
    fi

    echo "== install-user-service.sh --print-only — NO live changes made =="
    echo "(print-only skips the venv checks, daemon-reload, enable and the health check)"
    echo
    echo "preserved operator env (${#PRESERVE_LINE[@]} line(s)):"
    keys="$(printf '%s\n' "${!PRESERVE_LINE[@]}" | sort)"
    while IFS= read -r key; do
        [ -n "$key" ] || continue
        printf '  %s  [from %s]\n' "${PRESERVE_LINE[$key]}" "$(preserve_source_label "$key")"
    done <<< "$keys"
    echo
    echo "---- would write: $UNIT_DIR/memogarden.service ----"
    cat "$OUT_DIR/memogarden.service"
    echo
    if [ "$will_write_dropin" = 1 ]; then
        echo "---- would write: $DROPIN ----"
        cat "$OUT_DIR/local-overrides.conf"
    else
        echo "---- $DROPIN: nothing to preserve, would not be written ----"
    fi
    if [ "$WITH_INGEST_TIMER" = 1 ]; then
        echo
        echo "---- would write: $UNIT_DIR/memogarden-ingest.service ----"
        cat "$OUT_DIR/memogarden-ingest.service"
        echo
        echo "---- would write: $UNIT_DIR/memogarden-ingest.timer ----"
        cat "$OUT_DIR/memogarden-ingest.timer"
    fi
}

do_install() {
    if [ "$PRINT_ONLY" = 1 ]; then
        do_print_only
        return
    fi

    [ -x "$API_VENV/bin/gunicorn" ] || fail \
        "gunicorn not found at $API_VENV/bin/gunicorn — run 'poetry install' in memogarden-api first"
    if [ "$WITH_INGEST_TIMER" = 1 ]; then
        # RFC-012: the attachments pass covers every active registered account — no account flag needed
        [ -x "$INGEST_VENV/bin/python" ] || fail \
            "gmail-importer venv not found at $INGEST_VENV — run 'poetry install' in providers/gmail-importer first"
    fi

    mkdir -p "$UNIT_DIR" "$STATE_DIR" "$DATA_DIR"

    # Preserve operator env BEFORE overwriting the live unit (A2).
    harvest_operator_env
    warn_bind_shadowing

    # ---- memogarden.service (the persistent server backend) ----
    emit_memogarden_service > "$UNIT_DIR/memogarden.service"

    if [ "${#PRESERVE_LINE[@]}" -gt 0 ] || [ -f "$DROPIN" ]; then
        mkdir -p "$DROPIN_DIR"
        write_local_overrides "$DROPIN"
        echo "Operator env preserved -> $DROPIN (${#PRESERVE_LINE[@]} line(s) kept)"
    fi

    if [ "$WITH_INGEST_TIMER" = 1 ]; then
        emit_ingest_service > "$UNIT_DIR/memogarden-ingest.service"
        emit_ingest_timer > "$UNIT_DIR/memogarden-ingest.timer"
    fi

    systemctl --user daemon-reload
    systemctl --user enable --now memogarden.service
    if [ "$WITH_INGEST_TIMER" = 1 ]; then
        systemctl --user enable --now memogarden-ingest.timer
    fi

    # Health check
    PORT="${BIND##*:}"
    printf "Waiting for %s/health" "$BIND"
    for _ in $(seq 1 20); do
        if curl -sf --max-time 2 "http://$BIND/health" >/dev/null 2>&1; then
            echo " — healthy"
            break
        fi
        printf "."
        sleep 1
    done
    if ! curl -sf --max-time 2 "http://$BIND/health" >/dev/null 2>&1; then
        echo " — NOT responding; check: journalctl --user -u memogarden.service -n 30" >&2
        exit 1
    fi

    echo
    echo "Installed:"
    echo "  memogarden.service            -> http://$BIND  (XDG data: $DATA_DIR)"
    if [ "$WITH_INGEST_TIMER" = 1 ]; then
        echo "  memogarden-ingest.timer       -> hourly, all active accounts, limit $INGEST_LIMIT"
    fi
    echo
    echo "Lifecycle (per PRD): starts at login, stops at logout."
    echo "  Lingering is NOT enabled; for appliance-like availability opt in yourself:"
    echo "    loginctl enable-linger"
    echo "  Uninstall: $0 uninstall"
}

do_uninstall() {
    systemctl --user disable --now memogarden-ingest.timer 2>/dev/null || true
    systemctl --user disable --now memogarden.service 2>/dev/null || true
    rm -f "$UNIT_DIR/memogarden.service" "$UNIT_DIR/memogarden-ingest.service" "$UNIT_DIR/memogarden-ingest.timer"
    systemctl --user daemon-reload
    echo "Uninstalled user units. Data ($DATA_DIR), logs ($STATE_DIR) and any"
    echo "memogarden.service.d/ drop-ins (incl. local-overrides.conf) left in place."
}

do_status() {
    systemctl --user --no-pager status memogarden.service | head -8 || true
    systemctl --user --no-pager list-timers memogarden-ingest.timer 2>/dev/null | head -4 || true
    PORT="${BIND##*:}"
    curl -sf --max-time 3 "http://$BIND/health" && echo " <- http://$BIND/health" || echo "health: no response on $BIND"
}

case "$COMMAND" in
    install)   do_install ;;
    uninstall) do_uninstall ;;
    status)    do_status ;;
    *) fail "Usage: $0 {install|uninstall|status}" ;;
esac
