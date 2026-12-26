# Order Domain

Follow the backend instructions in `../../AGENTS.md`.

## Domain Boundary

The shop order is its own domain: one `Order` belongs to one customer checkout and carries no `business` foreign key. Multi-business order management — one customer order spanning several sellers — will land here later; it does not exist today.

`domains/marketplace` runs a parallel business-scoped order flow over its own tables. It extends this domain's shared base services and never the reverse:

- `domains/order/flow.py` — `BaseOrderService` (reservation lifecycle, status transitions, audit history).
- `domains/order/return_flow.py` — `BaseReturnRequestService`.
- Both build on `domains/cart/checkout.py`'s `BaseCheckoutService`.

Do not put business-scoped behavior in this domain, and do not fork a base service into `marketplace`.

## Order Geography

- `/api/order/admin/orders/geography` aggregates open orders from checkout-time address snapshots under `order.view_order`.
- Province and city counts include all open orders; foreign or incomplete locations are reported as unmapped rather than plotted on the Iran map.
- City marker coordinates belong to `location.City` and are populated from the attributed canonical coordinate data during migration and location seeding.
- Administrative order lists accept `state_id` and `city_id` snapshot filters alongside `in_progress=true`. `state_id` also matches a snapshot that recorded the province only by `state_name` / `state_fa_title`, because the vendor panel groups such an order into that province on its own map and the list it narrows has to agree with the map.
