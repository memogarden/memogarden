# MemoGarden - AI Agent Guide

This document provides context and guidelines for AI assistants (Claude, GPT, etc.) working on the MemoGarden project.

## Project Overview

**MemoGarden** is a personal information system with AI agents as first-class users — humans and agents use the same APIs. It began with financial information (a belief-based transaction capture and reconciliation system, not traditional budgeting software) and now spans transactions, documents, messages, calendars, tasks, and browsing sessions.

### Core Philosophy

1. **Transactions Are Beliefs** - A transaction represents the user's understanding at the time of payment, not the bank's ledger
2. **Single Source of Truth** - All transactions flow through MemoGarden Core API
3. **Mutable Snapshot, Immutable Memory** - Current state can change, but all changes are logged via deltas
4. **Document-Centric Traceability** - Transactions link to immutable artifacts in Soil (emails, invoices, statements)
5. **Agent-First Design** - Humans and agents use the same APIs
6. **Offline-First Is the Default Stance** - Every feature we propose, discuss, or implement must keep working offline: no app may dead-end with "you must be connected to the internet"; offline changes queue locally and sync later; the server itself must survive network loss (loopback fallback posture, opportunistic catch-up, online binds return only on a stable connection). Sole exception: apps that are pure proxies for live online services. Details: `notes/offline-first-stance.md`

## Repository Structure

⚠️ **CRITICAL:** MemoGarden is a **multi-repository workspace**. Always check which repository you're working in before committing changes.

### Sibling Repositories (own git history, gitignored by root)

1. **Root** (`/`) - Planning, docs, schemas, scripts, agent configuration, `providers/` (gmail, mbox, tada, rss, gcal, sessions ingestion providers), `gmail-oauth/`, published standalone repos `memogarden-gmail-provider` + `memogarden-mbox-importer`
2. **System** (`memogarden-system/`) - Core library (Soil + Core layers)
3. **API** (`memogarden-api/`) - Flask REST + Semantic API + SSE
4. **Client** (`memogarden-client/`) - Python SDK (`mg_client`) for the MemoGarden API
5. **Utils** (`memogarden-utils/`) - Shared utilities (uid, hashing, config, recurrence, AttachmentStore) — its own repo is the SOLE source of truth (root previously tracked 4 stale copies; untracked 2026-11-21)
6. **Project Studio** (`mg-project-studio/`) - Svelte web app (RFC-009 MemoGarden App)
7. **MUSH** (`mush/`) - Multi-User Session Host (PTY daemon for human-agent shared terminals)
8. **CD** (`memogarden-devcd/`) - Webhook-based deployment automation
9. **Readly** (`memogarden-readly/`) - RSS reader PWA, the first MemoGarden app (React 19 + Vite + node:http serve on 127.0.0.1:7428; deployed at readly.ngjunsiang.me via the tada Cloudflare tunnel + Access; read state app-local pending future URL-visit facts)
10. `memogarden.github.io/` - Documentation site
11. **Search** (`memogarden-search/`) - Model-layer search service: the semantic plane + opt-in cross-encoder rerank behind the `search` verb's `semantic`/`hybrid` strategies and the console Items tab (embed daemon over a unix socket, socket-activated `memogarden-embed.{socket,service}`, index builder, change_log-driven catch-up); query-time inference never runs inside the API process
12. **Docling** (`memogarden-docling/`) - Document-ingestion worker: PDF in → DoclingDocument JSON + markdown out over a unix socket (content-agnostic; uv-pinned python 3.12, docling 2.153.0; socket-activated `memogarden-docling.{socket,service}`; `CUDA_VISIBLE_DEVICES` empty — pip torch lacks sm_61 for the driver-visible MX150). The MemoGarden-aware half is `providers/docling-extractor/` (root): `~/Documents` watch → Triage-scoped File facts (renamed from Attachment, 2026-11-30) + Core Artifacts, trial phase (see ~/sysinfo incident 2026-11-26)
13. **Artilab** (`memogarden-artilab/`) - Artifact editor PWA (browse/search/relabel Core Artifacts + markdown capture); **platform webapp** at `mg.ngjunsiang.me/apps/artilab/` (cutover 2026-12-14: BFF session, path-scoped SW, `artilab.service` retired; cold deep links 404 until the SW is installed; 7 REST families restored via the `SERVED_API_PREFIXES` cookie lane, `/mg` documents list live-only — api#110 tracks the verb end-state)
14. **Artifact Handler** (`memogarden-artifact-handler/`) - Span chunking worker (Project Studio §15): markdown in → fragment spans out over a unix socket (`memogarden-artifact-handler.{socket,service}`, RuntimeDirectory pattern); content-agnostic, stdlib-only python, NO Core access or credentials — the api's thin bridge (`api/artifact_spans.py`) validates §15.6 and persists into the canonical span tables (schema 20261130). Reference algorithm: `plan/span_chunking_specification_v0_1.md`
15. **IdP** (`memogarden-idp/`) - Self-hosted identity provider: OIDC IdP at `accounts.memogarden.net` on Cloudflare Workers + D1 (private repo `github.com/memogarden/memogarden-idp`); replaces CF Access app-by-app; spec RATIFIED 2026-12-09, Phase 1 core MERGED to `main` (`5bff661` — accounts/sessions/OIDC/domains/clients, 25/25 workerd tests); DEPLOYED at accounts.memogarden.net 2026-12-09, incl. Phase 2 RFC 8628 device flow (`752195f`) (`plan/identity_provider_specification_v0_1.md`)
16. **Missy** (`memogarden-missy/`) - Chat-log viewer PWA: the canonical read-only link target for ConversationLog entities + Message facts (a PDF viewer for chat records — NOT a chat app; compose rides native clients); **platform webapp** at `mg.ngjunsiang.me/apps/missy/` (cutover 2026-12-17: BFF session client, conversation sidebar, SW v6; legacy `missy.service` :7431 dumb-pipe proxy retired the same day — server code kept as break-glass); routes `/apps/missy/` list · `/apps/missy/log/<uuid>` · `/apps/missy/message/<uuid>`; old `missy.ngjunsiang.me` deep links 301 via the consolidation worker; repo `github.com/memogarden/memogarden-missy`

### Submodules (pinned in root repo as gitlinks)

- `mars/` - MARS (MemoGarden Agent Runtime System): Python agent runtime with NiceGUI/Flutter GUIs
- `hacm/` - Headless Agent Credential Manager (encrypted credential store)
- `app-budget/` - Budget app (Flutter); developed through Jan 2026, currently paused
- `collection-claude-code-source-code/` - External reference archive

### Tracked Directories (part of the root repo)

- `gmail-oauth/` - Gmail OAuth flow, stores credentials in HACM
- `providers/` - Ingestion providers (`gmail-importer` + `mbox-importer` email ingestion; `tada-importer` task ingestion → Task facts, see `schemas/task.yaml`; `rss-importer` RSS → Entry/Subscription facts; `gcal-importer` Calendar → Event facts, RFC-014; `sessions-importer` browser-session ingestion, RFC-013; `whatsapp-importer` WhatsApp Web ingestion via Terrarium, RFC-016, live 2026-12-01; `telegram-importer` Telegram ingestion via MTProto listener — provider spec 2026-12-02, implementation pending)
- `schemas/` - Canonical data model (YAML, SQL, JSON Schema)

**For detailed repository structure, file listings, and module breakdowns, see [docs/repositories.md](docs/repositories.md).**

### ⚠️ Git Repository Boundaries

**Every directory listed under "Sibling Repositories" has its own git history.** Submodules are pinned in the root repo: after committing inside a submodule, the root repo sees the pointer change.

1. **Root Repository** (`/`)
   - Contains: Planning documents, docs, schemas, automation scripts, agent skills, gmail-oauth
   - Git command: `git status` (from root directory)
   - Commits here affect: docs, plans, schemas, scripts, .claude/, gmail-oauth/

2. **API Repository** (`memogarden-api/`)
   - Contains: Flask application, Semantic API, SSE events, tests
   - Git command: `git status` (from memogarden-api directory)
   - Commits here affect: api/, tests/
   - **Separate from root repository!**

3. **System Repository** (`memogarden-system/`)
   - Contains: Database operations, business logic, exceptions
   - Git command: `git status` (from memogarden-system directory)
   - Commits here affect: system/, tests/
   - **Separate from root repository!**

The same applies to `memogarden-client/`, `memogarden-utils/`, `memogarden-search/`, `memogarden-docling/`, `mg-project-studio/`, `mush/`, `memogarden-devcd/`, `memogarden-readly/`, and `memogarden.github.io/`. Run `git status` inside whichever directory you changed.

### ⚠️ Before Committing: Always Verify

```bash
# Step 1: Check current directory
pwd

# Step 2: Check what will be committed
git status --short

# Step 3: Only then commit
git commit -m "message"
```

**Common Mistake:**
```bash
# ❌ WRONG - Committing to root when changes are in sub-repo
cd /
git add api/semantic.py  # Error: api/ is not in this repo!

# ✅ CORRECT - Go to the sub-repo first
cd memogarden-api
git add api/semantic.py
git commit -m "feat: add semantic API"
```

## Documentation Reference

The `/docs` folder contains detailed technical documentation:

- **[docs/repositories.md](docs/repositories.md)** - Complete repository structure, module breakdowns, and file listings
- **[docs/agents.md](docs/agents.md)** - Agent operating handbook: knowledge planes, credential lanes, verification, citizenship rules (agent-facing)
- **[docs/quickstart.md](docs/quickstart.md)** - Getting started guide
- **[docs/deployment.md](docs/deployment.md)** - Deployment guide (RPi, Docker, etc.)
- **[docs/configuration.md](docs/configuration.md)** - Configuration reference (environment variables, TOML)
- **[memogarden-api/tests/README.md](memogarden-api/tests/README.md)** - Testing philosophy and workflows

When working on database operations, API endpoints, or utilities, use the relevant **skills** for implementation patterns and code examples.

## Agent Subagents

The `.claude/agents/` directory contains specialized subagents that autonomously handle complex,
multi-step review tasks.

**Available Subagents:**
- **code-review** - Review code changes for implementation quality, style, patterns, and adherence to project guidelines (architecture.md patterns, coding standards, architectural constraints)
- **change-reviewer** - Review changes against project requirements and plans (PRD alignment, implementation plan accuracy, documentation completeness)

These subagents provide comprehensive review coverage with distinct focuses:
- **code-review** focuses on code quality and technical implementation
- **change-reviewer** focuses on project alignment and documentation

## Agent Skills

The `.claude/skills/` directory contains task-specific skills that provide detailed workflows
and guidance. Claude loads these skills automatically when relevant to your task.

**Available Skills:**
- **continue-implementation** - Session execution workflow: unpack session, execute, test, review, commit, improve (core plan retired; retained for per-project plans)
- **memogarden-development** - Development environment setup, architectural constraints, anti-patterns, shell command best practices, working with the implementation plan
- **memogarden-testing** - Testing philosophy, running tests, writing tests, debugging test failures
- **memogarden-api-endpoint** - Workflow for creating new API endpoints
- **memogarden-debugging** - Debugging workflows for database, API, and Core API issues
- **memogarden-schema** - SQLite schema modification workflow, data model reference
- **memogarden-refactor** - Code refactoring and test optimization (duplication analysis, test profiling, mock audit, test cleanup)
- **process-improvement** - Review session errors/mistakes and propose systemic improvements (tests, tools, skills)
- **change-commit** - Commit changes to git repository (use AFTER reviews)
- **feature-development** - Complete feature development workflow from issue to PR
- **bugfix** - Complete bugfix workflow from investigation to PR
- **gh** - GitHub operations workflow (issues, PRs, Actions)
- **claude-code-reference** - Reference for Claude Code features, hooks, slash commands, and capabilities
- **railway** - Railway CLI usage for cloud deployments, services, databases, and environment variables
- **test-dashboard** - Testing the Jupyter Telemetry Dashboard API (Flask)
- **jupyter-telemetry-assignments** - Assignment tagging workflow for Jupyter notebook telemetry

These skills allow AGENTS.md to focus on project context while providing detailed, task-specific
guidance on-demand. See [Claude Code Skills documentation](https://code.claude.com/docs/en/skills)
for how skills work.

## Essential Reading

Before working on any task, read these documents in order:

1. **[plan/memogarden_prd_v0_11_0.md](plan/memogarden_prd_v0_11_0.md)** - Platform Requirements Document
   - Complete platform architecture (Soil + Core)
   - All applications (Budget app, Project system)
   - Data model and entity definitions

2. **[plan/budget_prd.md](plan/budget_prd.md)** - Budget App Requirements (optional)
   - Budget app specific requirements
   - Financial transaction model
   - Read only when working on Budget app features

3. **[plan/memogarden-implementation-plan.md](plan/memogarden-implementation-plan.md)** - Implementation Plan — **RETIRED 2026-10-08**
   - Historical record of platform-core Sessions 1–14 (Feb 2026); not a source of current state
   - For current state: each repo's git history, and per-project plans (`mg-project-studio`, `mars`, `mush`)

## Technology Stack

### Backend (memogarden-system + memogarden-api)
- **Language**: Python 3.13
- **Framework**: Flask (synchronous)
- **Database**: SQLite (no ORM - raw SQL only)
- **Data Access**: Core API with centralized entity operations
- **Validation**: Pydantic schemas + `@validate_request` decorator
- **Testing**: pytest with pytest-flask
- **Package Manager**: Poetry with poetry-plugin-shell
- **Production Server**: gunicorn

### Frontend
- **mg-project-studio**: Svelte 5 + TypeScript + Vite + Tailwind; RFC-009 MemoGarden App for artifact-centric collaboration (SSE observe mode)
- **app-budget**: Flutter (Web + Android); transaction capture UI, development paused since Jan 2026
- **mars/flutter_apps/**: Flutter GUI clients for the MARS agent runtime

### Deployment
- **Local**: Development and testing
- **Production**: Raspberry Pi and/or Railway
- **Containerization**: Docker (when needed)
- **CD**: memogarden-devcd (webhook-based auto-deploy)

## Development Guidelines

**IMPORTANT**: When doing any development work on MemoGarden, ALWAYS use the **memogarden-development** skill. It contains critical architectural constraints, anti-patterns to avoid, and shell command best practices.

## Common Tasks

### Running Tests

**STANDARD WAY:** Use the standardized `run_tests.sh` script for each project. This ensures consistent behavior and provides grep-able output for automation.

```bash
# MemoGarden API Tests
./memogarden-api/run_tests.sh

# MemoGarden System Tests
./memogarden-system/run_tests.sh

# MemoGarden Client Tests
./memogarden-client/run_tests.sh

# With pytest arguments (passed through)
./memogarden-api/run_tests.sh -xvs
./memogarden-api/run_tests.sh tests/test_specific.py
./memogarden-api/run_tests.sh --cov=api --cov-report=html

# Get summary only (for agents - avoids full test output in context)
./memogarden-api/run_tests.sh --format=md --tb=no -q 2>&1 | grep -A 5 "Test Summary"
```

**Why use run_tests.sh:**
- Ensures correct Poetry environment is used (doesn't rely on venv activation)
- Works from any directory (changes to project dir automatically)
- Provides grep-able output with test run ID and summary
- Last 6 lines always contain summary (use `tail -n 6` for quick status)
- Consistent behavior across all MemoGarden projects
- Centralized implementation via `scripts/test_entrypoint.sh` (easy to update globally)

**Format options for agents:**
- `--format=markdown` (or `--format=md`) - Markdown output, easier for parsing
- `--format=plaintext` - Plain text without borders
- `--format=textbox` (default) - Unicode bordered box

**Agent note:** If you need functionality not supported by `run_tests.sh`, alert a human to improve `scripts/test_entrypoint.sh` centrally rather than using ad-hoc bash commands.

**Legacy method (removed):**
The old `scripts/test.sh` script no longer exists; use `run_tests.sh` in each project.

See [`memogarden-api/tests/README.md`](memogarden-api/tests/README.md) for complete testing documentation.

For testing workflows, philosophy, and debugging test failures, use the **memogarden-testing** skill.

### Writing a New API Endpoint

For the complete workflow and patterns, use the **memogarden-api-endpoint** skill.

### Working with SQLite Schema

For schema modification workflow, data model reference, and conventions, use the **memogarden-schema** skill.

### Working with the Implementation Plan

For detailed guidance on working with the implementation plan, use the **memogarden-development** skill.

### Debugging

For comprehensive debugging workflows, use the **memogarden-debugging** skill.

### Code Refactoring

For code refactoring and test optimization, use the **memogarden-refactor** skill. This includes:
- Code duplication analysis and DRY refactoring
- Test profiling and optimization (target: <2.8s)
- Interface vs implementation testing
- Mock audit and removal
- Test cleanup and consolidation

### Process Improvement

For reviewing session errors/mistakes and proposing systemic improvements, use the **process-improvement** skill.

### Completing Work

For task completion workflow (git commits, status updates, implementation plan updates):
1. Use **code-review** subagent to review code quality and technical implementation
2. Use **change-reviewer** subagent to review changes against project plans and requirements
3. After reviews and user confirmation, use **change-commit** skill to commit changes

## Communication Guidelines

When working with the user:

1. **Read before asking** - Check PRD and implementation plan first
2. **Be specific** - Reference file paths and line numbers
3. **Explain trade-offs** - When multiple approaches exist
4. **Follow the plan** - Don't suggest jumping ahead unless critical
5. **Update docs** - Keep project docs and per-project plans current

## Project Values

1. **Simplicity** - Simple code > clever code
2. **Transparency** - Clear > concise
3. **Testability** - Test early and often
4. **Incrementalism** - Small steps > big leaps
5. **Flexibility** - Learn and adjust

## Getting Help

If stuck or unsure:

1. Re-read the PRD for context
2. Check the workspace README and the relevant project's own plan/docs for current scope
3. Look at existing code patterns
4. Ask the user with specific questions
5. Propose options with trade-offs

---

**Last Updated**: 2026-12-24
**For**: AI agents working on MemoGarden
**Maintained by**: Project contributors
