# Business Domain

Follow the backend instructions in `../../AGENTS.md`.

## Role

Business profiles and business-level configuration: categories, contact details, service modes, shipments, social links, subdomains, charges, and working days. A business is the tenant most other domains scope against.

## Layout

- `views/` holds the HTTP layer, one module per feature: `base.py` (the `AdminBusiness*` bases), `public.py` (storefront payload, card, category browse, social media list), `public_subdomains.py` (check/resolve), `admin_profile.py` (profile CRUD and registered categories), `admin_contacts.py` (phones, social links), `admin_social.py` (social media and icons), `admin_working_days.py`, and `vendor_charges.py`.
- `views/__init__.py` re-exports every view class so URLconfs import from one place.
- `serializers/` holds the serializers, one module per feature: `base.py` (`ImmutableKeySerializer`, `_active_subdomain`), `business_profile_serializer.py`, `business_phone_serializer.py`, `social_media_serializer.py`, `business_social_link_serializer.py`, `business_working_day_serializer.py`, `business_charge_serializer.py`, and `business_category_serializer.py`. `serializers/__init__.py` re-exports every serializer.
- `api/` holds only the two URLconfs (`api/urls.py`, `api/vendor_urls.py`). There is no `api/views.py` or `api/serializers.py`.

## Services

- `BusinessProfileService` owns tenant resolution and the public payload: `for_vendor(vendor, tenant=...)` returns the vendor's business or `None`, and raises `TenantMismatch` when a resolved tenant is not that business. Public reads (`public_data`, `public_card_businesses`, `public_service_mode_configurations`, `public_service_modes`) live here too.
- `BusinessCategoryService` owns root-only registration: `profile_categories`, `replace_profile_categories` (diffed), `root_category`/`root_category_ids`, `category_businesses` (public browse), `browse`/`shop_categories` (vendor picker and dashboard badges).
- `BusinessContactService.reorder(model, business, ids)` applies a complete ordering for phones or social links and raises `ValidationError` when the submission does not name every row exactly once.
- `BusinessWorkingDayService` owns the opening-hours rule (`validate_intervals`) and `upsert(vendor, ...)`; both the admin and vendor serializers call it instead of repeating the checks.
- `BusinessSubdomainService` owns subdomain lifecycle, availability, eligibility, and `resolve_business(slug)` for tenant/slug resolution.
- `BusinessService` is a thin compatibility facade over the profile, category, and subdomain services. Prefer the focused services in new code.

## Business Profiles

- `BusinessProfile` is scoped per `Vendor` through the `business_profile_one_per_vendor` constraint; `vendor` is nullable, and `inventory.0022` seeds `id=1` so migrated inventory rows have a business to point at. `business.0004` removed the old global singleton, so the schema alone does not enforce "only one business exists". The admin API lists, creates, retrieves, and partially updates a profile but never deletes one — `ProfileDetail` deliberately has no `delete`, so `DELETE /api/business/admin/profile/<id>` answers 405. Move the status to retire a business instead. `AdminBusinessDetailDeletable` is the base the phone, social-link, social-media, and working-day detail views use to keep their delete.
- Registered categories are per business, not global: `BusinessCategory` rows belong to one profile, so the admin endpoint is scoped by it — `GET|PUT /api/business/admin/profile/<id>/categories` answers 404 for an unknown profile. `PUT` replaces the whole set (diffed, so unchanged rows keep their id), and only root categories are accepted. `BusinessCategoryService.profile_categories()` / `replace_profile_categories()` own the read and the write; the old single-profile `GET|PUT /api/business/admin/categories` route is gone.
- The other related rows are owned too, and the admin lists filter by that owner: `phones` and `social-links` accept `business=<profile id>`, `working-days` accepts `vendor=<vendor id>`. `BusinessSocialLinkSerializer` exposes `business` so a link can name its profile — before that the field was not writable and every admin-created link was unassigned. Working days were always vendor-writable (`fields = "__all__"`) but had no vendor filter. Rows with a null owner are not moved onto a business by either change.

## Public Payload And Cache

- The public storefront payload is built by `BusinessProfileService.public_data`. A business without a profile still answers `200` with an empty payload.
- `GET /api/business/public` caches under `business:data` for the platform and under `business:data:<business id>` for a resolved tenant; the payload TTL is the profile's own `cache_ttl`, and `0` leaves it uncached.
- `invalidate_business_cache(business_id)` drops the platform key plus either that tenant's key or (without an id) every tenant key, using a Redis scan rather than `KEYS`.
- The public directory card serializes active service modes and the active subdomain. `BusinessProfileService.public_card_businesses()` returns active profiles and prefetches both, so a page does not query per card.

## Subdomains And Tenancy

- `BusinessSubdomain` rows are globally unique and at most one may be `ACTIVE` per business. A changed subdomain becomes `REDIRECT`, stays bound to its original business, and still resolves that business for tenant/redirect purposes.
- `TenantMiddleware` sets `request.business` (never `request.business_id`) from the `X-Tenant-Subdomain` header. Vendor views resolve the caller's business with `BusinessProfileService.for_vendor(..., tenant=request.business)`: a missing business is distinct from a tenant mismatch, and each caller decides which of `None`, `404`, or an empty list it returns.
- `BusinessSubdomainService.change_subdomain` raises `BusinessSubdomainService.ValidationError`; the vendor view translates it into the DRF error so the HTTP contract is unchanged.

## Working Days

- Working days belong to the vendor (one row per weekday), not to a business profile. `BusinessWorkingDayService.validate_intervals` enforces open/closed interval rules and is shared by the admin and vendor serializers, so both report the error on `non_field_errors`.
