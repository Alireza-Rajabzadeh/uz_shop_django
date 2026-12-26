# Vendor Domain

Follow the backend instructions in `../../AGENTS.md`.

## Role

Vendor accounts and the vendor-facing API surface: authentication, and the vendor routes for business, product, inventory, order, and loyalty features. Work happens in the owning domains; this domain composes their services for the vendor panel.

## Business Routes

- Every vendor business route resolves the caller's business once, through `BusinessProfileService.for_vendor(request.user, tenant=request.business)` (the local `_get_business` helper). The views keep their existing distinction between "no business" and "wrong tenant" when turning that result into a response.
- Contact reordering, working-day upserts, category browsing, and category replacement call the `business` domain services (`BusinessContactService`, `BusinessWorkingDayService`, `BusinessCategoryService`) instead of reimplementing those rules here.
- The dashboard category badges reuse `BusinessCategoryService.shop_categories()`, so the browse list and the badges answer `has_children` from one annotation rather than per row.

## Development Seeder

- `seed_vendor_marketplace --vendors 100` is the opt-in generator for a large, deterministic marketplace sample: one complete vendor and business per index, root-category assignments, a default warehouse, inventory supplies, and marketplace offers. It reuses the imported catalog and adds a curated catalog only for roots the import does not cover. It is idempotent, development-only, and all fixture vendor accounts share the printed test password.
