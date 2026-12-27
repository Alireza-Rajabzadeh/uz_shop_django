# Backend Architecture

This document is the authoritative reference for the backend's architecture, code organization, layer responsibilities, domain boundaries, and implementation conventions.

It describes the existing project structure and defines the expected architectural rules for new implementations.

All backend code changes must follow the rules and conventions defined here. Existing legacy implementations do not override these rules or establish exceptions for new code.

If an architectural decision cannot be determined confidently from this document, clarify the intended approach and obtain approval before proceeding.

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
├── workflows/               application-level workflows when needed
├── serializers.py           or serializers/ when present
├── views.py                 or views/ when present
├── api/                     legacy HTTP package (urls.py, and legacy views.py/serializers.py)
├── urls.py                  or api/urls.py (users uses users_urls.py; some domains have no URLs)
├── tests/                   domain tests when present
├── enums/                   optional domain enums
├── data/                    optional reference data
├── cache.py, signals.py, tasks.py   optional domain support modules
```

Larger domains may split views, serializers, or services into packages or multiple modules. The preferred layout is a root-level `views/` package and a root-level `serializers/` package (one module per feature, re-exported from `__init__.py`), as `business` and `business_content` do. Both keep their URLconfs in `api/` (`business`: `api/urls.py`, `api/vendor_urls.py`; `business_content`: `api/urls.py`); `api/` is acceptable for URLs only. Several older domains still place views and serializers under an `api/` package; that package is legacy, not the target layout.

### Where New Code Goes

- **Models:** `domains/<domain>/models/`, exported through `models/__init__.py`, with migrations in `domains/<domain>/migrations/`.
- **Serializers:** the domain's root-level `serializers/` package (one module per feature), or the domain's existing serializer file/package. An `api/serializers.py` module belongs to the legacy `api/` layout.
- **Views:** the domain's root-level `views/` package (one module per feature), or the domain's existing views file/package. An `api/views.py` module belongs to the legacy `api/` layout.
- **Services:** `domains/<domain>/services/`.
- **Workflows:** `domains/<domain>/workflows/`, only when the domain has actual application-level workflows.
- **URLs:** the domain's `urls.py` or `api/urls.py`, mounted from `config/urls.py`.
- **Tests:** `domains/<domain>/tests/`.

## Application Architecture

The backend uses four main architectural responsibilities:

- **View:** Handles HTTP concerns and coordinates request-level operations.
- **Workflow:** Coordinates multi-service business processes when orchestration is needed.
- **Service:** Implements domain-specific operations and business rules.
- **Model / Infrastructure:** Persists data and provides shared technical capabilities.

```text
                         Request
                            |
                            v
                           View
                            |
                 +----------+----------+
                 |                     |
          Direct service calls      Workflow
                 |                     |
                 |              +------+------+
                 |              |      |      |
                 v              v      v      v
              Service        Service Service Service
                 |              |      |      |
                 +--------------+------+------+
                                |
                                v
                         Model / Infrastructure
```

A View can call one or multiple Services directly. A Workflow is optional and is introduced only when a business process requires explicit coordination between multiple Services.

The architecture does not require every request to pass through every layer. Use the simplest path that satisfies the responsibilities and boundaries defined here.

### Views

Views are responsible for HTTP-specific concerns:

- Authenticate and authorize requests.
- Validate HTTP input through serializers.
- Extract request-specific context and identifiers.
- Call Services directly or invoke a Workflow.
- Coordinate simple request-level queries, checks, and result aggregation.
- Handle pagination and construct the standard response envelope.

Views may call multiple Services directly when they only need to retrieve information, evaluate a request, check whether an operation is allowed, or combine results for an HTTP response.

Do not move domain-specific business rules into Views merely because a Workflow is unnecessary. Such rules must remain in their owning Service.

Views must not contain substantial business-process orchestration.

A View is not required to be a ceremonial forwarding layer. It may coordinate request-level operations when those operations do not constitute a multi-service business process.

### Workflows

Workflows coordinate multi-service business processes at the application level.

Their responsibility is to control the execution sequence, pass data between Services, and manage the overall operation.

Use a Workflow when:

- A meaningful business action requires multiple Services to cooperate.
- Several domain operations must execute in a coordinated sequence.
- Multiple operations must share a transaction boundary.
- A business process needs to be reused from different entry points, such as HTTP requests, Celery tasks, or management commands.
- The process would otherwise leave substantial orchestration logic inside a View.

Workflows must follow these rules:

- Call Services directly; never implement domain operations that belong to a Service.
- Pass the output of one Service to another when necessary.
- Do not contain domain-specific business rules. Those rules belong in their owning Services.
- Do not depend on Django REST Framework `Request` or `Response` objects.
- Do not perform HTTP-specific tasks.
- Own the transaction boundary for coordinated multi-service database operations when atomicity is required.
- Do not delegate orchestration to Services.

A Workflow can be invoked by a View, Celery task, management command, or another appropriate application entry point.

Do not introduce a Workflow for every operation involving multiple Services. Its purpose is business-process coordination, not simply reducing the number of service calls.

### Service Function Design

Service functions must be designed around independent domain capabilities, not around the specific needs of their callers.

Follow these rules:

- Do not create separate Service functions merely to satisfy different Views, Workflows, or other application entry points.
- Prefer general-purpose, reusable functions that represent meaningful operations within the Service's domain.
- A function should provide a consistent capability that can be used by multiple callers without requiring caller-specific implementations.
- When callers need variations of the same operation, prefer optional parameters or configurable behavior over creating multiple nearly identical functions.
- Keep default behavior predictable and provide commonly required data by default. Allow callers to request additional data or relationships through explicit optional arguments when appropriate.
- Avoid excessive optional parameters or overly generic functions that make behavior difficult to understand. Each function must retain a clear and focused responsibility.

For example, a Service responsible for retrieving model details should expose a reusable function that returns the model with its default related data. Callers may optionally specify additional relationships to include when needed, rather than requiring separate functions for each combination of related data.

The goal is to keep Services focused, reusable, and independent of the requirements of individual application entry points.