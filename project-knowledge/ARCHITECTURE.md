# Backend Architecture

This document describes the current code organization of the Django backend and where new code belongs. It reflects the existing codebase rather than proposing a new architecture.

## Repository Layout

```text
back/
├── config/              Django settings, root URLs, Celery, ASGI, WSGI
├── core/                Shared infrastructure, utilities, management commands, seeders
├── domains/             Business domains, one Python package per domain
├── docs/                API and integration documentation
├── locale/              Django translation catalogs
├── scripts/             Digikala discovery and import CLI scripts
├── runtime/             Ignored generated runtime data (for example, Digikala jobs)
├── project-knowledge/   Concise architecture, domain, and database references
├── manage.py
├── requirements.txt
└── .env.example
```

### `config/`

Project-level Django wiring:

- `settings.py` defines installed apps, database/cache/Celery settings, middleware, DRF defaults, storage, and localization.
- `urls.py` defines the root URL configuration and mounts each domain's URLconf under `/api/...`.
- `celery.py` configures the Celery application and task discovery.
- `asgi.py` and `wsgi.py` expose the ASGI and WSGI entry points.

### `core/`

Cross-cutting backend infrastructure that is not owned by a single business domain:

- `responses.py` provides the standard `api_response` envelope.
- `exceptions.py` provides the configured DRF exception handler.
- `permissions.py` contains shared permission base classes.
- `middleware/` contains language, tenant, trusted-proxy, and business-status middleware.
- `services/` contains shared services such as `BaseService`, `CacheService`, `ConfirmedRequestService`, and the MongoDB client helpers.
- `serializers/` contains shared serializer helpers such as tenant-aware serializers.
- `utils/` contains shared helpers for phone numbers, card numbers, and transliteration.
- `management/` contains management commands, seeders, and reference data.
- `tests/` contains tests for shared infrastructure.

### `domains/`

Business capabilities live in separate packages under `domains/`. Depending on the domain, a package contains models, services, an HTTP layer, URLs, migrations, and tests; smaller domains may only contain a subset. Some domains use Django's built-in models or contain no models of their own.

## Domain Code Organization

Domain packages vary in size, but follow the same general layout:

```text
domains/<domain>/
├── apps.py
├── admin.py                 optional Django admin registration
├── models/                  model modules re-exported from models/__init__.py
├── migrations/              Django migrations for the domain
├── services/                domain service modules when present
├── serializers.py           or serializers/ when present
├── views.py                 or views/ when present
├── api/                     alternative HTTP package with urls.py, views.py, serializers.py
├── urls.py                  or api/urls.py (users uses users_urls.py; some domains have no URLs)
├── tests/                   domain tests when present
├── enums/                   optional domain enums
├── data/                    optional reference data
├── cache.py, signals.py, tasks.py   optional domain support modules
```

Larger domains may split views, serializers, or services into packages or multiple modules. For example, several domains place their HTTP layer under `api/`, and `vendor` splits its views by feature.

### Where New Code Goes

- **Models:** `domains/<domain>/models/`, exported through `models/__init__.py`, with migrations in `domains/<domain>/migrations/`.
- **Serializers:** the domain's existing serializer file/package, or `domains/<domain>/api/serializers.py` when the domain uses an `api/` package.
- **Views:** the domain's existing views file/package, or `domains/<domain>/api/views.py` and related API modules.
- **Services:** `domains/<domain>/services/`.
- **URLs:** the domain's `urls.py` or `api/urls.py`, mounted from `config/urls.py`.
- **Tests:** `domains/<domain>/tests/`.

## Service Layer

Current code uses class-based domain services in `services/` packages. The conventions visible across the codebase are:

- Services hold reusable queries, validation/normalization, calculations, and multi-step workflows.
- Some services subclass `core.services.base.BaseService` for basic model operations; others are plain classes with instance, class, or static methods.
- Multi-step writes commonly use `transaction.atomic()` and, where needed, row locking.
- Services accept domain values, IDs, or model instances rather than DRF request/response objects.
- Domain-specific exceptions or validation errors are translated by views into API error responses.
- Cross-domain reusable flow foundations live in the owning domain. For example, cart and order expose base services that the marketplace domain subclasses instead of duplicating the flow.
- Some existing views still perform ORM work directly; this is legacy behavior rather than the preferred pattern for new code.

## Shared Functionality

Generic infrastructure belongs in `core/`. Business-specific shared behavior generally stays in its owning domain, either as services or reusable base classes. Shared API behavior includes the `api_response` envelope, centralized exception handling, permission helpers, cache/confirmed-request services, tenant and language middleware, and common management commands/seeders.

## Verified Architectural Rules

- Keep domain behavior and domain models in the owning domain.
- Mount domain routes from `config/urls.py`; preserve the existing route paths.
- Views handle authentication/permissions and HTTP input, call domain services, and return the standard response envelope.
- Serializers validate request input and represent responses; multi-step and cross-domain mutations belong in services.
- The configured DRF exception handler normalizes API errors into the standard envelope.
- Migrations are stored per domain and are part of model changes.
- New domain code should follow the existing package layout and service conventions instead of introducing a parallel structure.
