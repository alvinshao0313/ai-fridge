# Architecture

V0.1 is a modular monolith. Mini-program clients call a versioned FastAPI API. PostgreSQL is the production database; SQLite is supported for local tests.

- Ingredients are canonical dictionary entries.
- Ingredient batches represent individual purchases and are never merged.
- Inventory lots represent physical subdivisions of a batch.
- Inventory events are append-only; reversal creates a compensating event.
- Freshness is a quality estimate, not a food-safety guarantee.

Authentication and household authorization are not implemented yet. Do not expose this API publicly with real household data until that work is complete.
