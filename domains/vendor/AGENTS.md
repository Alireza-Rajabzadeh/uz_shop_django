# Vendor Domain

Follow the backend instructions in `../../AGENTS.md`.

## Development Seeder

- `seed_vendor_marketplace --vendors 100` is the opt-in generator for a large, deterministic marketplace sample: one complete vendor and business per index, root-category assignments, a default warehouse, inventory supplies, and marketplace offers. It reuses the imported catalog and adds a curated catalog only for roots the import does not cover. It is idempotent, development-only, and all fixture vendor accounts share the printed test password.
