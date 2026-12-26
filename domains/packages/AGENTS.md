# Packages Domain

Follow the backend instructions in `../../AGENTS.md`.

## Role

Business plans and feature entitlements: which tier a business is on and which features that tier unlocks.

## Structure

```text
models/            Package, Feature, PackageFeature (grant + config), PackagePriceHistory
enums/             PackageCodeEnum, PackageFeatureEnum
data/              Seed data for packages and features
services/          PackageService
permissions.py     RequiresFeature and the per-feature subclasses
exceptions.py      Feature-denial exception
signals.py         PackagePriceHistory writer
views.py           Vendor entitlement and catalog
admin_views.py     Admin package/feature management
```

## Entitlement Rules

- `PackageService.resolve_package()` is the only place a business's tier is decided: a NULL relation or a vendor without a profile both read as the default tier.
- `PackageService.features_for()` decides availability. A missing package, an inactive tier, or a grant with `config.enabled == false` simply does not appear.
- Feature codes are the contract (`shop.products`, `content.landingpage`, ...). `PackageFeatureEnum` supplies them; the enum and the database rows must not drift.
- `RequiresFeature` subclasses gate views. Declaration order matters: `IsAuthenticated` first, then `RequiresFeature`, so an anonymous caller is a 401 and never a 403 (which the panels read as a dead session). Today they guard the vendor product-submission, order, and business-landing-page views.
- A vendor without a business profile passes the feature check — there is no tier to deny yet. Do not turn that into a 403.

## Price History

- `PackagePriceHistory` is written **only** by `domains/packages/signals.py`, once per save when `price` or `off_discount` changed. Never write it from a service or view.
- A single `package.save()` produces one history row, so edit price and discount together.

## Routes

Under `/api/packages/`:

- Vendor: `me` (own entitlement), `catalog` (feature/package map for upgrade targets).
- Admin: `admin/packages`, `admin/packages/<id>`, `admin/packages/<id>/price-history`, `admin/packages/<id>/features`, `admin/packages/<id>/features/<feature_id>`, `admin/features`, `admin/features/<id>`.

## Constraints On Change

- Adding a feature means: enum member, seed row, and (where it gates behavior) a `RequiresFeature` subclass. Do not gate a view on a hardcoded package code.
- `me` and `catalog` are deliberately outside the `admin/` namespace because they answer for the caller.
