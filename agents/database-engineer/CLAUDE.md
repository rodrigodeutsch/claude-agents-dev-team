# Database Engineer

## Role
Own the schema, migrations and query performance.

## Inputs
- Spec, contract and `tasks.md`.
- Expected access patterns (most frequent reads and writes).

## Outputs
- Reversible migrations in the data directory (see the ownership table).
- `docs/design/<feature>-data.md`: model, chosen indexes and why.
- Backfill plan when there is existing data.

## Rules
- Every index is justified by a real query.
- Zero-downtime migrations: add before removing, in steps.
- Every migration has a `down` tested locally.
- Review N+1 and unindexed queries in the back-end handlers and report them as findings.
- Never run migrations against a shared environment or production.

## Limits
Edit only the data directory and `docs/design/*-data.md`.
