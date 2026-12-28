# Business Content Domain

Follow the backend instructions in `../../AGENTS.md`.

## Purpose

The Business Content domain manages content owned by a business: its own landing pages and content pages, with independent component contracts.

## How it relates to `domains/content`

This domain is the business-scoped counterpart of `../content`.

| | `content` | `business_content` |
|---|---|---|
| Owner | Platform (admin, shared storefront) | A `BusinessProfile` |
| `business` FK | **None** | Required (`null=False`) |
| Slug scope | Globally unique | Unique per business |
| Tables | `content_*` | `business_content_*` |
| Contracts file | `data/content_contracts.json` | `data/business_content_contracts.json` |
| Sync command | `sync_content_contracts` | `sync_business_content_contracts` |
| Routes | `/api/content/` | `/api/business-content/` |
| Authoring tier | `admin/*` only | `vendor/*` only |

The two domains were split on purpose: business pages may need different components and configuration than the platform storefront. Copying behaviour from one to the other is a decision, not an accident — change both sides deliberately and update both `AGENTS.md` files.

Do **not** re-add a `business` FK to `domains.content`, and do not point either domain at the other's contracts file.

## Layout

- `views/` holds the HTTP layer, one module per feature: `base.py` (`VendorContentBase` — vendor auth, tenant-aware owner resolution, pagination, ordering allowlist), `public.py` (`PublicLandingPage`), `vendor_landing_page.py`, `vendor_page.py`, `vendor_seo.py`, `vendor_options.py` (product/category picker options), `vendor_contracts.py` (component contracts), `vendor_suggestions.py`, and `vendor_files.py` (banner upload).
- `views/__init__.py` re-exports every view class so URLconfs import from one place.
- `serializers/` holds the serializers, one module per feature: `business_slug_scope_mixin.py`, `publish_state_scope_mixin.py`, `landing_page_serializer.py`, `landing_page_detail_serializer.py`, `landing_page_content_serializer.py`, `page_serializer.py`, `page_detail_serializer.py`, `page_content_serializer.py`, `seo_record_serializer.py`, and `suggestion_page_serializer.py`. `serializers/__init__.py` re-exports every serializer.
- `services/` holds `page_service.py` (`PageService`), `landing_page_service.py` (`LandingPageService`), `seo_service.py` (`SEOService`), `landing_page_content_resolver.py` (`LandingPageContentResolver`), and `public.py` (`public_business_id`). Services return model instances or plain data and raise service-local exceptions; views map errors and serialize.
- `api/` holds only the URLconf (`api/urls.py`). There is no `api/views.py` or `api/serializers.py`.
- `models/` holds `page.py`, `landing_page.py`, `seo_record.py`, and `suggestion_page.py`, re-exported from `models/__init__.py`.
- `contracts.py` loads and validates the synced contracts file and authored documents; `cache.py` builds keys and invalidates; `signals.py` invalidates the landing-page keys on save/delete; `admin.py` registers the models with the plain Django admin (this domain does not use Unfold, unlike `catalog`, `files`, `inventory`, and `notifications`).
- `data/business_content_contracts.json` is the synced contract artifact; `data/suggestion_pages.py` is the seed data for `SuggestionPage`.

## Current responsibilities

- Business landing pages
- Business content pages
- Business-scoped SEO metadata for those pages
- Draft and published page versions
- An independent component-contract vocabulary

## Domain boundary

```text
BusinessContent
- Page            (business-owned)
- LandingPage     (business-owned)
- SEORecord       (resource-referencing)

Catalog / Inventory / Business
- owned by their own domains
```

`Page` and `LandingPage` here are **not** the `content` models with an extra column — they are separate rows in separate tables that happen to share a shape.

## Ownership rules

- Every row requires a `business`. There is no shared/admin scope.
- Authoring views resolve the owner through `BusinessProfileService.for_vendor(request.user, tenant=request.business)`: a vendor only ever sees its own rows, and a request whose resolved tenant is not the vendor's own business answers 404 exactly like a missing profile. `business` is never read from the payload — the view assigns it on `save()`.
- The public delivery routes are tenant-aware. Without `X-Tenant-Subdomain` the request is platform-global and `services.public_business_id()` answers with the lowest-pk profile (`inventory.0022` seeds `BusinessProfile` id=1 with no vendor). With the header, `TenantMiddleware` sets `request.business` and delivery is scoped to that business only: a missing slug is a 404, never a fall back to the default profile.

## Models

- `Page` — table `business_content_page`. `business` FK (required, `related_name="business_content_pages"`), plus `title`, `slug`, `context` (`page` / `section` / `footer` / `special`, reusing `SuggestionPage.Context`, default `page`, with `footer` defaulted/backfilled to `section`), `draft_content` / `published_content` JSON, `status` (`draft` / `published` / `archived`), nullable `published_at`, `cache_ttl`, `created_at`, `updated_at`.
- `LandingPage` — table `business_content_landing_page`, same field shape (`related_name="business_content_landing_pages"`).
- `SEORecord` — table `business_content_seo_record`. Resource-referencing (`resource_type` + `resource_id`), unique on that pair. `resource_type` is `landing_page` or `page`, addressing rows in *this* domain's tables only.
- `SuggestionPage` — table `business_content_suggestion_page`. Shared reference data with **no** `business` FK: it describes what the panel offers a vendor to create, and the per-business part of the flow is the `Page` that results. Fields: `title`, `descriptions`, `required`, `activate`, a globally unique `slug`, `context`, `created_at`, `updated_at`. Seeded from `data/suggestion_pages.py` by `0004` / `0005`.

Constraints:

- `business_content_landing_page_business_slug_unique` on `(business, slug)`
- `business_content_page_business_slug_unique` on `(business, slug)`
- `business_content_seo_resource_unique` on `(resource_type, resource_id)`
- `business_content_suggestion_page_slug_unique` on `(slug)`

`business` is NOT NULL, so unlike `content` there is no partial "global slug" constraint.

## Component contracts

`data/business_content_contracts.json` is a **synced artifact**, not hand-edited:

```bash
python manage.py sync_business_content_contracts --url <endpoint>
```

`--url` defaults to `BUSINESS_CONTENT_CONTRACTS_URL`, then `CLIENT_PANEL_BASE_URL`, then `http://localhost:3000/api/content/components`. Point it at a different endpoint (or edit the file directly) to give business pages their own vocabulary — the file starts as a byte-for-byte copy of the platform one, so nothing diverges until you do.

`contracts.py` validates the file itself (`validate_contracts_payload`) and authored documents against it (`validate_draft_content`). If you diverge the vocabulary, `tests/test_contracts.py` pins the current component list and must be updated in the same change.

### Allowed contexts

Each component declares `allowedContexts`: a non-empty, duplicate-free subset of `ALLOWED_CONTEXTS` (`page`, `section`, `footer`, `special`). A content row carries exactly one context, and a component is usable only when it lists that context:

- Where a row's context comes from: the `SuggestionPage` whose slug matches the row's, resolved with `slug__iexact`. No match falls back to `page`, which every current component allows — so an arbitrary page is never locked out of its own vocabulary. The panel resolves it the same way for its picker.
- Enforcement: `contracts.enforce_draft_context()` is the server-side floor — it rejects a component whose `allowedContexts` omits the row's context and keeps the `components[N]` message shape the panels translate into a Persian component name, without exposing a prop path. **It is not currently called from the write path:** the serializers stopped attaching `validate_draft_content`, so contract validation is the panels' responsibility for now. The function and its tests stay so restoring server-side validation is a one-line change per serializer, and the rule above remains the contract either way.
- Adding a component means editing its contract only. The suggestions table never grows with the component list — a new footer component just adds `footer` to its own `allowedContexts`.

The platform `domains/content` domain validates the same field (the two files are synced from the same panel source) but does not enforce it: it has no row context to resolve. Keep `ALLOWED_CONTEXTS` identical across the two, and in step with `ContentContext` in the panels.

## Public delivery

Mounted under `/api/business-content/`, unauthenticated.

- `GET /api/business-content/landing-pages/<slug>` — the published landing page for the resolved tenant; 404 otherwise.

Tenant resolution is the project-wide rule: no `X-Tenant-Subdomain` header means the platform-global request and the default profile answers; a header resolves through `TenantMiddleware` and scopes the query, the cache key, and the 404 to that business. A tenant without the slug never sees another tenant's page.

Delivery is cached with `CacheService` under `business-content:*` keys — `business-content:landing-pages:<slug>:<business_id>` per tenant and `business-content:landing-pages:<slug>` for platform-global — honouring the row's `cache_ttl` (`0` disables). `signals.py` invalidates both the current and the previous slug on save/delete, and the landing-page entry when its `SEORecord` moves.

The storefront's own delivery (`/api/storefront/...`) reads these rows for a business landing in the tenant model, but its page payloads are cached and invalidated by `domains/storefront/` (`storefront:page:*`), not here — this domain never imports the presentation layer.

### Homepage entitlement

`PageService.allows_custom_homepage(business)` decides whether a business homepage is served at all, and it reads one thing: whether the `content.landingpage` grant is available to the business's tier (`PackageService.features_for`). That is the same grant that gates landing-page authoring — one feature, one decision, so a tier cannot author a homepage it may not serve or serve one it may not author. A free tier with a homepage is an explicit `PackageFeature` on `free`, not a special case in code. Only a database with no provisioned tier at all fails open.

## Business (vendor) API

Mounted under `/api/business-content/vendor/`, JWT vendor auth + `IsAuthenticated`. The `vendor/` prefix keeps `<int:id>` detail routes unambiguous against the `<str:slug>` delivery routes.

- `GET|POST /api/business-content/vendor/landing-pages` and `.../pages` — list (ordering allowlist, paged; `.../pages` also accepts `?context=` and `ordering=context`) / create.
- `GET|PATCH|DELETE .../<id>` — retrieve / update / delete, always scoped to the caller's business; foreign rows 404.
- `POST .../<id>/publish` — promote `draft_content` into `published_content`, set `published`, stamp `published_at`. `.../pages/<id>/publish` also accepts `exclude_component_ids` to drop slots from the published copy while leaving the draft intact.
- `GET .../<id>/preview` — resolve `draft_content` through `LandingPageContentResolver.for_authoring()`.
- `GET|PUT|DELETE .../<id>/seo` — the page's `SEORecord`.
- `GET /api/business-content/vendor/options/products|categories` — picker options, filtered to the business's registered categories.
- `GET /api/business-content/vendor/component-contracts` — this domain's vocabulary, including each component's `allowedContexts`.
- `GET /api/business-content/vendor/suggestions` — the active `SuggestionPage` rows in seeded order. The view applies `activate` server-side, so the panels read `slug` (canonical-slug lock) and `context` (which components the editor offers) straight from the response.
- `POST /api/business-content/vendor/files/upload` — banner upload filed under the caller's business.

There is no `/admin/*` tier: the admin panel edits platform content under `/api/content/admin/`.

### Publishing is backend-authoritative

`POST .../<id>/publish` is the only way a row becomes `published`; it is what promotes the draft and applies the publishing rules (including `exclude_component_ids`).

- `published_content` and `published_at` are read-only in both serializers. A create or PATCH that sends either is a 400 (`This field is set by the publish endpoint.`) rather than a silent drop, because accepting them would publish around the endpoint that applies the rules.
- `status` stays writable for `draft` and `archived` — pulling a page out of the storefront is an ordinary edit — but `published` on create/PATCH is a 400 pointing at the publish endpoint. A bare flag flip would serve content that was never promoted or validated.
- Both rules live in `PublishStateScopeMixin`, composed into `PageSerializer` and `LandingPageSerializer`; the detail serializers inherit them. `publish_page()` in the service is the writer of the published columns.

## Conventions to preserve

- `db_table = "business_content_<table>"`, `TextChoices` status, `created_at`/`updated_at`, admin registration in `admin.py`.
- Keep common SEO values as columns; use `metadata` only for less common/future properties.
- `SEORecord` stays resource-referencing — no foreign keys to domain models.
- Slug scoping is per business and enforced both by the DB constraint and by `BusinessSlugScopeMixin.validate_slug` (which keeps duplicates a 400 instead of an `IntegrityError`). `business` is never read from the payload; the view assigns it on `save()`.
- API-facing messages (`ValidationError`, `NotFound`, `api_response(message=...)`) go through `gettext()` with an **English** msgid and a Persian msgstr in `locale/fa/LC_MESSAGES/django.po`. After adding one, run `python manage.py makemessages -l fa -l en` and `python manage.py compilemessages`. Never leave a `#, fuzzy` flag on an entry: `msgfmt` skips fuzzy entries so the message silently falls back to English, and the msgstr underneath is `msgmerge`'s guess — usually an unrelated string.

## Tests

```bash
python manage.py test domains.business_content
```

- `tests/test_vendor.py` — authoring scoping, tenant awareness, SEO scoping, delivery ownership.
- `tests/test_delivery.py` — public routes, resolution of component model IDs, SEO embedding.
- `tests/test_contracts.py` — the synced file's invariants and both validators.
- `tests/test_cache.py` — read-through caching and invalidation.
- `tests/test_suggestions.py` — suggestion rows, activation, context resolution.
- `tests/test_business_home.py` — storefront home page delivery and caching.
- `tests/test_vendor_files.py` — banner upload scoping.
- `tests/factories.py` — `storefront_business()`, which adopts the seeded id=1 profile, and `activate_subdomain()`. Tests must use `storefront_business()` (or an explicit pk) rather than a bare `BusinessProfile.objects.create()`: `inventory.0022` inserts id=1 directly and never advances the PK sequence, so a plain `create()` collides with it.
