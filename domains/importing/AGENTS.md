# Importing Domain

Follow the backend instructions in `../../AGENTS.md`. This domain owns external-source collection, normalization, runtime job state, and catalog reconciliation. Catalog writes must continue through Catalog services.

## Source-Neutral Business Data

External provider details may remain in protected importing code, runtime files, and internal provenance records. Newly written Catalog and Files business data must not expose provider branding in customer-facing names, descriptions, specifications, variant labels, alt text, slugs, SKUs, filenames, or public metadata.

Do not rewrite existing imported rows without an explicit data-migration request.

## Deferred Work

- Generate neutral variant SKUs for new imports, including when legacy source-prefixed options are reused.
- Use neutral imported filenames and remove provider names and source URLs from exposed file metadata.
- Add private normalized-URL fingerprints with dual-read compatibility for legacy media deduplication.
- Add concurrency, collision, legacy re-import, and media compatibility tests for the neutral identity design.

## Digikala Import

The Digikala integration lives in the `domains.importing` domain under
`domains/importing/integrations/digikala/`. The importing domain owns the
file-backed, migration-free pipeline: CLI, Celery tasks, and admin API.
Catalog writes go through `DigikalaImportService`, which delegates to
catalog services. Generated listing/job data lives outside the repository
under `DIGIKALA_RUNTIME_ROOT` (gitignored `runtime/`).

Pricing is no longer written during import. The import pipeline skips `price`,
`discount_type`, and `discount_value` when creating or updating variants.
Pricing is applied separately through the inventory pricing service once
a `BusinessOffer` exists for the imported variant.

Pipeline:

1. **Mapping discovery** — `scripts/discover_all_categories.py` reads
   `core/management/data/categories.json`, discovers the Digikala API endpoint for each
   leaf category, and merges results **one by one** into
   `core/management/data/digikala_category_mappings.json`. It resumes from the existing
   file and dedupes by `category_id`, so progress survives interruption. Requires
   Playwright + Chromium and internet access to digikala.com
   (`pip install -r scripts/requirements-digikala-discovery.txt`; use
   `--chromium-path` / `--headful` / `--batch-size`).
2. **Import CLI** — `scripts/digikala.py`: `validate --mapping ...`, then
   `listings --mapping ...` and `details --listing ...`.
3. **Admin import** — importing service queues listing/import jobs consumed by the Celery
   `digikala` queue (concurrency one). There is no per-job cap on unique imported
   products.
