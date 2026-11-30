# MemoGarden schemas — the two-layer SOP

**SOP (operator, 2026-11-30): every entity & fact type MUST be represented
in BOTH layers.**

1. **Storage seed** — `schemas/sql/*.sql` (`soil.sql`, `core.sql`). A fresh
   install initializes its databases by executing these. Table DDL, indexes,
   triggers, and the `_schema_metadata` stamps live here. The runtime
   executescripts them at boot (`Soil.init_schema`).
2. **Shape contract** — `schemas/types/facts/*.schema.json` and
   `schemas/types/entities/*.schema.json`. The canonical description of what
   `data` (and, documentation-only, `metadata`) holds for one type.

The two layers are deliberately decoupled: SQLite does **not** enforce the
JSON contracts (no CHECK constraints, no runtime jsonschema — see
message.schema.json's enforcement-posture sentence). A type is COMPLETE when
it exists in both. Gaps are bugs: `file.schema.json` (ex-Attachment) was
codified 2026-11-30, closing the oldest such gap (recorded 2026-11-09).

## Layout

- `sql/` — seeds + core migrations (memogarden-system's migration runner
  applies `sql/migrations/` in order).
- `types/facts/` — one `*.schema.json` per soil fact type. Newest-style
  references: `document.schema.json`, `file.schema.json` (draft-07, flat
  `properties` = the `data` payload, `_type` as `const`,
  `additionalProperties: false`, prose descriptions carrying load-bearing
  rulings). Older-style (`action.schema.json`) `$ref`s `item.schema.json`
  (the envelope).
- `types/entities/` — one per core entity type.
- Top-level `*.yaml` (`email.yaml`, `entry.yaml`, …) — per-domain data-model
  documentation including provider metadata conventions and relation
  diagrams.

## Notes

- `_type` is a free TEXT column (`soil.sql` — no CHECK); the schemas are the
  contract, the register/plan records are the rulings.
- Provider-specific `metadata` is never validated; document variants in the
  schema's documentation-profile property (see `file.schema.json` →
  `provenanceProfile`, `message.schema.json` → `remediationRequestProfile`).
- Soil `item.uuid` values carry the `soil_` prefix; core `entity.uuid` values
  are bare; relation endpoints reference them by prefixed form.
