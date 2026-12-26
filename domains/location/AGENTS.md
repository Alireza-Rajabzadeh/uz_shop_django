# Location Domain

Follow the backend instructions in `../../AGENTS.md`.

## Role

Geographic reference data: countries, states/provinces, and cities, plus the option endpoints panels use to fill selectors.

## Structure

```text
models/            Country, State, City
services/          CountryService, StateService, CityService (+ shared base)
api/views.py       CRUD views for countries, states, cities
api/options.py     Option endpoints (customer, admin, vendor)
api/serializers.py Location request/response serializers
```

## Routes

Under `/api/location/`:

- CRUD: `countries`, `countries/<id>`, `states`, `states/<id>`, `cities`, `cities/<id>`.
- Options: `options/countries`, `options/states`, `options/cities`.
- Vendor options: `options/vendor/provinces`, `options/vendor/cities`.

Authorization:

- Admin/CRUD views require an admin JWT plus model permissions.
- `options/*` are admin-authorized but use their own any-of permission list (`LocationOptionPermissions`), so a customer-address or inventory operator can fill a selector without a location permission.
- `options/vendor/*` answer to the vendor JWT only (`IsAuthenticated`); picking a province for a business profile is an ordinary authenticated read.
- Customer-facing copies of the same selectors live under `/api/customer/location-options/...` and are public.

## Data Rules

- `State` belongs to a `Country`; `City` belongs to a `State`. Both are `CASCADE` on delete.
- Names are unique per parent after normalization: `(country, lower(trim(name)))` for states and `(state, lower(trim(name)))` for cities. Keep that constraint in mind when writing normalizers or importers; a new canonical format needs a migration-level constraint, not just cleanup code.
- `City` carries optional `latitude` / `longitude`. These are the coordinates the order geography map plots; missing coordinates are reported as unmapped rather than guessed.

## Constraints On Change

- Rows are consumed by orders (address snapshots), vendors, and businesses. Do not delete seeded geography casually.
- Panels depend on the option payload shape (`id`, `name`, `fa_title`, plus per-level extras). Add fields, do not rename them.
