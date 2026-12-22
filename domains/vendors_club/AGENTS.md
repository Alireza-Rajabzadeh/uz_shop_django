# Vendors Club Domain

Follow the backend instructions in `../../AGENTS.md`.

`domains.vendors_club` owns the vendor loyalty ledger: the activities a vendor
can complete, the points they earn, and the balances those points produce. It
is deliberately not the customer club, and it has no levels, badges, rewards,
or redemption.

Tables are prefixed `vendors_club_`:

- `VendorClubActivity` — a point-earning action. `code` is the stable contract
  callers award against and is created once; `name`, `description`, and
  `points` stay editable. Retire an activity with `is_active=False`, never by
  deleting it — ledger rows point at it for the life of the program.
- `VendorClubMembership` — one per vendor (`OneToOne`), holding
  `lifetime_points`, `available_points`, and `last_synced_at`. The two balances
  are a **cache of the ledger**, never the source of truth.
- `VendorClubPointTransaction` — the immutable ledger. `transaction_type` is
  `earn` / `spend` / `adjustment` / `reversal`, stored as its own code snapshot
  (no foreign key), so the audit trail never moves with reference data. Rows are
  only ever inserted; a correction is a new row.
- `VendorClubPointTransactionType` — reference rows for the four movement
  types, seeded by `vendors_club.0002` and by `VendorsClubSeeder`.

## Point-Awarding Flow

Only `domains.vendors_club.services.PointsService` writes the ledger or the
balances. No other domain may touch `VendorClubMembership` or insert a
`VendorClubPointTransaction` directly; it calls the service instead:

```python
from domains.vendors_club.services import AwardStatus, PointsService

result = PointsService.award_points(
    vendor=order.business.vendor,
    activity_code="first.order",
    reference_type="marketplace_order",
    reference_id=str(order.id),
    description="First order completed",
)
if result.status == AwardStatus.AWARDED:
    ...
```

- Eligibility is centralized: `award_points` returns `AwardStatus.NOT_FOUND`
  for an unknown activity and `AwardStatus.INACTIVE` for a retired one, and
  awards nothing in either case. Callers never pre-check activity state.
- Idempotency is a database guarantee, not caller bookkeeping: the partial unique
  index `vendors_club_point_tx_earn_unique` allows one `earn` per `(membership,
  activity, reference_type, reference_id)`, so a repeated trigger returns
  `AwardStatus.DUPLICATE` rather than double-awarding. Pass a stable
  `reference_type`/`reference_id` for every automatic award; an award with no
  reference is not deduplicated.
- The insert and the balance update commit in one `transaction.atomic()`. The
  membership is locked with `select_for_update()` and balances move through
  `F()` expressions, so concurrent awards add up instead of overwriting.

## Balances And Reconciliation

- Awards update the balances incrementally; the award path never rebuilds the
  full history.
- `sync_points(membership)` rebuilds one membership's balances from the ledger;
  `sync_points()` rebuilds every membership. `last_synced_at` is stamped only
  after the recomputed balances commit.
- `get_membership(vendor)` returns the membership, creating it on first use,
  and rebuilds the balances when the cached snapshot is older than
  `VENDORS_CLUB_SYNC_INTERVAL_SECONDS` (default `86400`; `0` reconciles on every
  read). `force_sync=True` rebuilds regardless.
- `PointsService.LIFETIME_DIRECTION` / `AVAILABLE_DIRECTION` are the single
  source of truth for each type's sign and are read by both the incremental and
  the reconcile path. Only `earn` (lifetime +, available +) is produced today;
  `spend` (available −), `adjustment` (available +), and `reversal` (both −) are
  mapped so reconciliation stays correct when their workflows arrive.
- Reconciliation also runs as the Celery task
  `reconcile_vendor_club_memberships(membership_id=None)`: with an id it
  reconciles that membership, without one it reconciles every membership past
  the interval. There is no beat schedule; due reconciliations also happen
  inline on `get_membership`, so the task is the handle for a future periodic
  job.

## Vendor API

- `GET /api/vendor/club/membership` — the caller's membership and balances.
- `GET /api/vendor/club/summary` — the same balances plus aggregates over the
  caller's ledger: `transaction_count`, `totals_by_type`, `last_activity_at`,
  `member_since`, and `last_synced_at`. The vendor profile read
  `GET /api/vendor/me` returns the same object under `club`, so the panel shows
  the club cards without a second request.
- `GET /api/vendor/club/transactions` — the caller's own ledger, newest first,
  paginated. Each row carries `lifetime_points_after` and
  `available_points_after`, the balances the movement produced. Optional
  filters: `transaction_type`, `activity` (code), `created_from`, `created_to`,
  and an `ordering` allowlist (`created_at`, `points`, and their negatives).
- All use `VendorJWTAuthentication` and are read-only and own-scope. There is
  deliberately no vendor write path, no endpoint that awards or edits points,
  and no endpoint for internal activities or transactions.
- The running balance is a correlated subquery over the membership's full
  ledger, not a window function: SQL applies filters before window functions,
  so a `Window` would report a balance drawn only from the filtered subset.

## Admin API

Mounted at `/api/vendors-club/admin/`, staff-authenticated
(`AdminJWTAuthentication`) and gated by `AdminModelPermissions` — reads need
`vendors_club.view_*`, writes `add_*` / `change_*` — or by
`CustomActionPermission` for the resync action. Queries live in
`AdminClubService` (`domains/vendors_club/services/admin.py`).

- `GET|POST /api/vendors-club/admin/activities` — list (search over code and
  name, `is_active`, `ordering`) / create.
- `GET|PATCH /api/vendors-club/admin/activities/<id>` — retrieve / update.
  `code` is immutable, so it is not accepted on update; retire an activity with
  `is_active=false`, never by deleting it.
- `GET /api/vendors-club/admin/memberships` — every membership with its
  balances and transaction count. Optional `vendor_id` (one vendor's
  membership), `search` (vendor code, phone, and name), `has_points`, and
  `ordering`.
- `GET /api/vendors-club/admin/memberships/<id>` — the membership plus its ten
  most recent movements.
- `POST /api/vendors-club/admin/memberships/<id>/resync` — rebuild that
  membership's cached balances from its ledger
  (`PointsService.sync_points`); needs `change_vendorclubmembership`. The
  response carries a `repaired` flag.
- `GET|POST /api/vendors-club/admin/transactions` — the whole ledger, newest
  first. Filters: `vendor_id`, `vendor_code`, `transaction_type`,
  `activity_id`, `activity_code`, `reference_type`, `reference_id`, `search`,
  `created_from`, `created_to`, `ordering`. `POST` records a hand-entered
  movement.
- `GET /api/vendors-club/admin/transactions/<id>` — one ledger row.
- `GET /api/vendors-club/admin/overview` — program totals: member count, summed
  balances, ledger count, activity counts, per-type totals, and the top five
  activities by earned points.

`POST .../transactions` is the only admin write that reaches the ledger, and it
goes through `PointsService.record_transaction()` — the manual counterpart to
`award_points`, where the caller names the type and the amount instead of an
activity. It locks the membership and applies the same direction tables, and
refuses with `LedgerError` (surfaced as a 400) a movement that would take
either balance below zero or repeat an identified `earn`. Balances are summed
from the cached rows for the overview; `sync_points()` is what repairs drift.

## Deferred

- `spend` and `reversal` workflows are not implemented; only the model and the
  direction rules support them. `adjustment` is modelled as an available-points
  credit only — a debit would need a sign or direction field on the transaction.
  The admin's manual movement path can record any of the four by hand, but
  nothing produces them automatically.
- Nothing grants points automatically yet: the order and product flows award
  nothing until a caller invokes `PointsService.award_points`.
