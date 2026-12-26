# Marketplace Backend

## Purpose

Django REST API for Marketplace's admin, customer, and vendor applications. Business code is organized by domain, with services handling domain-specific operations and shared infrastructure under `core/`.

This directory is a Git submodule and a separate repository. Commit backend changes here before updating the parent repository's submodule pointer. Preserve unrelated changes in a dirty worktree.

## Stack

- Python 3.12
- Django 5.2 and Django REST Framework
- SimpleJWT with separate customer, vendor, and admin principals
- PostgreSQL
- Redis for cache, Celery, and confirmed requests
- MongoDB for inventory price-history storage
- Celery workers for asynchronous tasks such as notifications, imports, and reconciliation
- django-storages and boto3 for optional S3-compatible file storage
- Gunicorn and django-unfold

## Commands

Run directly from `back/`:

| Command                                                          | Purpose                                                    |
| ---------------------------------------------------------------- | ---------------------------------------------------------- |
| `pip install -r requirements.txt`                                | Install dependencies                                       |
| `python manage.py runserver`                                     | Start Django locally                                       |
| `python manage.py check`                                         | Run system checks                                          |
| `python manage.py migrate`                                       | Apply migrations                                           |
| `python manage.py makemigrations`                                | Generate migrations                                        |
| `python manage.py seed`                                          | Seed development/reference data                            |
| `python manage.py seed_categories`                               | Load the canonical category taxonomy                       |
| `python manage.py seed_vendor_marketplace --vendors 100`         | Generate the opt-in development marketplace sample         |
| `python manage.py seed_business_payment_channels`                | Backfill business payment channels for existing businesses |
| `python manage.py purge_changed_type_units --older-than-days 90` | Purge expired `changed_type` inventory units               |
| `python manage.py test`                                          | Run all tests                                              |
| `python manage.py test domains.customer.tests`                   | Run a focused suite                                        |
| `python manage.py makemessages -l fa -l en`                      | Update translations                                        |
| `python manage.py compilemessages`                               | Compile translations                                       |

From the workspace root, prefer the running stack when dependencies are needed:

```bash
docker compose exec -T django python manage.py check
docker compose exec -T django python manage.py migrate
docker compose exec -T django python manage.py test
```

Gunicorn does not reload bind-mounted code. Restart the `django` service before testing backend changes through Nginx or a frontend.

## Structure

```text
config/                 Settings, root URLs, Celery, ASGI, WSGI
core/                   Shared infrastructure, middleware, services, utilities, management commands, seeders
domains/                Business domains (see project-knowledge/DOMAIN-MAP.md)
docs/                   API and integration documentation
locale/                 Django translation catalogs
scripts/                Digikala discovery and import CLI scripts
runtime/                Ignored generated runtime data
project-knowledge/      Architecture, domain, and database references
AGENTS.md
manage.py
requirements.txt
.env.example
```

Keep domain behavior in its owning domain. Shared infrastructure belongs in `core/`; shared business behavior usually does not.

## Project Knowledge

`project-knowledge/` contains the authoritative project-wide architecture, domain, and database references.

**Before making backend code changes, read the relevant project-knowledge documents and follow their rules and conventions.**

- `project-knowledge/ARCHITECTURE.md` — the authoritative reference for backend architecture, code organization, architectural layers, responsibilities, boundaries, and implementation conventions.
- `project-knowledge/DOMAIN-MAP.md` — overview of the project's domains and their responsibilities.
- `project-knowledge/DATABASE.md` — overview of database models, how they are organized by domain, and cross-domain persistence rules.
- `project-knowledge/TODO.md` — known design gaps that are deliberately deferred; read before assuming a gap is an oversight.

These documents are not merely descriptive references. They must be kept in sync with the actual project.

When a change affects documented project knowledge, update the corresponding document as part of the same task:

- Update `ARCHITECTURE.md` when architecture, code organization, layer responsibilities, or architectural boundaries change.
- Update `DOMAIN-MAP.md` when domain responsibilities, ownership, or domain boundaries change.
- Update `DATABASE.md` when models, relationships, database organization, or important persisted constraints change.

Domain-specific implementation details belong in the relevant domain's `AGENTS.md` file. Keep project-wide references focused on project-wide knowledge.

Do not make assumptions or introduce new architectural patterns, abstractions, dependencies, or cross-domain relationships that conflict with these documents.

If an architectural or structural decision cannot be determined confidently from the documented rules, or multiple valid interpretations exist, stop and ask for clarification and approval before proceeding.

## Domain Knowledge

Domain-specific technical documentation, business rules, workflows, and implementation constraints live in the `AGENTS.md` file inside each domain directory under `domains/`. Every domain has one.

Before working on a domain:

1. Read `project-knowledge/DOMAIN-MAP.md`.
2. Read the domain's `AGENTS.md`.
3. Consult the relevant project-wide knowledge documents.

When adding a new domain, create its `AGENTS.md` (role, structure, routes, invariants, constraints) and add the domain to `project-knowledge/DOMAIN-MAP.md` and `project-knowledge/DATABASE.md` in the same task.

The domain `AGENTS.md` files are the authority for their domain's implementation details. Do not duplicate that knowledge in this root file.

When a change affects a domain's documented responsibilities, business rules, workflows, or implementation constraints, update that domain's `AGENTS.md` as part of the same task.

## Design Boundaries

Follow the architecture, layer responsibilities, domain boundaries, and implementation conventions defined in `project-knowledge/ARCHITECTURE.md`.

This document is the authoritative reference for architectural decisions. Read and follow it before introducing or modifying architectural components.

Do not duplicate its detailed architectural rules in this file.

If an implementation decision is unclear or cannot be confidently resolved using the documented architecture, ask for clarification and approval before proceeding. Do not invent architectural rules or make assumptions that could introduce inconsistent patterns.

## API Conventions

Root namespaces mounted in `config/urls.py`:

- `/api/users/`, `/api/customer/`, `/api/vendor/`
- `/api/business/`, `/api/vendor/business/`, `/api/vendor/business-payments/`
- `/api/catalog/`, `/api/inventory/`, `/api/location/`, `/api/files/`, `/api/importing/`
- `/api/content/`, `/api/business-content/`, `/api/notifications/`
- `/api/payments/`, `/api/cart/`, `/api/order`, `/api/order/`, `/api/marketplace/`
- `/api/wishlist`, `/api/wishlist/`, `/api/preorder`, `/api/preorder/`
- `/api/packages/`, `/api/vendors-club/`
- `/api/storefront/`, `/api/v1/storefront/`

Return `core.responses.api_response` envelopes:

```json
{
  "success": true,
  "message": "",
  "data": null,
  "errors": null
}
```

Paginated results belong inside `data` as `count`, `next`, `previous`, and `results`. Page-number pagination defaults to 20 items.

- Authentication is required by default; mark public views explicitly.
- Most routes omit trailing slashes. Preserve the existing route contract.
- Create operations generally return 201, confirmation initiation returns 202, and deletes commonly return a 200 envelope.
- Keep filtering, ordering allowlists, annotations, and related-object loading on the server.
- Normalize exceptions through the configured exception handler; do not return ad-hoc error shapes.

## Authentication And Confirmation

Admin, customer, and vendor JWTs require a `user_type` claim. Admin tokens represent active staff users; customer and vendor tokens recheck account status and password-hash revocation.

Customer and vendor login are intentionally two-step:

1. Validate phone/password and create an SMS challenge without issuing tokens.
2. Consume the one-time code, recheck account state, issue tokens, and update `last_login`.

Confirmed requests use `core.services.confirmed_request.ConfirmedRequestService` and dedicated Redis storage.

- Codes are HMAC-hashed and bound to request ID, purpose, and subject.
- Challenges enforce expiry, cooldown, attempt limits, and one-time consumption.
- A newer challenge invalidates the previous challenge for the same purpose and subject.
- Do not reimplement Redis keys, code comparison, or challenge lifecycle in a domain.
- A static development code is valid only when `CONFIRMED_REQUEST_DEV_MODE=True`.

Phone writes and lookups must use `core.utils.phone.normalize_phone`. Forgot-password initiation is account-enumeration safe and must retain the same public response shape for eligible and ineligible phones. Password reset returns no JWT and must invalidate old credentials through the password fingerprint.

No JWT refresh, logout, or refresh-token revocation endpoint is currently mounted.

## Migrations, Seeds, And Tests

- Create migrations for every model or persisted-invariant change.
- Never edit an applied migration to change current behavior; add a new migration.
- Pair data normalization with database constraints when introducing canonical formats.
- Keep seeders idempotent and clearly development-only.
- The seed command creates location, canonical categories, catalog/inventory reference data, marketplace pricing-strategy reference data, vendor club activities and point-transaction types, and customer fixtures, but no generated test catalog, admin account, stock, product variants, or notification provider.

Run focused tests while developing, then broader tests for shared infrastructure or cross-domain changes. Important suites include:

```bash
python manage.py test core.tests
python manage.py test domains.customer.tests
python manage.py test domains.notifications.tests
python manage.py test domains.catalog.tests
python manage.py test domains.storefront.tests.test_product_search
python manage.py test domains.importing.tests.test_digikala_import
python manage.py test domains.inventory.tests
python manage.py test domains.marketplace.tests
python manage.py test domains.files.tests
python manage.py test domains.location.tests
python manage.py test domains.users.tests
python manage.py test domains.vendors_club
```

Confirmed-request tests require Redis. Mock external delivery boundaries, not domain rules or database invariants.

## Environment

Django loads `back/.env` for direct local execution. Use `.env.example` as the variable inventory and never commit real values.

Important groups:

- PostgreSQL: `POSTGRES_*`
- Redis: `REDIS_HOST`, `REDIS_PORT`, `BACKEND_REDIS_PASSWORD`
- Shared cache: Redis database `/0`, with `CACHE_PUBLIC_PREFIX` and `CACHE_PRIVATE_PREFIX`
- Celery: authenticated `backend` user on Redis database `/1`, with `backend:*` keys
- Confirmation: authenticated `backend` user on Redis database `/2`, with `backend:*` keys
- Development confirmation: `CONFIRMED_REQUEST_DEV_MODE`, `CONFIRMED_REQUEST_DEV_CODE`
- Notifications: `NOTIFICATIONS_ALLOW_FAKE_SMS`
- Storage: `STORAGE_BACKEND`, `STORAGE_*`, `FILE_STORAGE_ALIASES`
- MongoDB: `MONGO_HOST`, `MONGO_PORT`, `MONGO_USER`, `MONGO_PASSWORD`, `MONGO_DB_NAME` (used by `core.services.mongo` and inventory price-history storage)

## Security And Production Blockers

- `config/settings.py` currently hardcodes `SECRET_KEY`, `DEBUG=True`, and an empty `ALLOWED_HOSTS`; this is not production-safe.
- Debug exception responses may expose stack traces.
- Never enable static confirmation codes or fake SMS in production.
- A real SMS provider adapter does not exist yet.
- Notification cleanup lacks a periodic database sweep fallback.
- Password-reset throttling is phone-based and still needs trusted-proxy-aware IP protection for public exposure.
- File validation has size and MIME classification checks but no malware scanning or full content sniffing.
- Treat product and category descriptions as untrusted text.

Do not silently work around these constraints. Address them explicitly when preparing production infrastructure.

## Validation And Git

For backend changes, run the narrowest relevant tests plus:

```bash
python manage.py check
git diff --check
```

Run migrations and integration checks through the workspace stack when behavior depends on PostgreSQL, Redis, Celery, storage, or Nginx.

Do not commit `.env`, credentials, generated runtime files, or local database artifacts. Commit and push this submodule before committing an updated pointer in the workspace repository. The local scraper under `./script_space/digikala/` is not a tracked path or submodule; keep it out of the repo and commit only `back/` changes.
