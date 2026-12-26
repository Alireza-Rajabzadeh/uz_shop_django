# Cart Domain

Follow the backend instructions in `../../AGENTS.md`.

## Role

The shop basket and the shared checkout foundations. This domain owns the *rules*; the marketplace cart reuses them over its own tables.

## Structure

```text
models/            Cart (one per customer), CartItem
services/          BaseCartService (shared rules), CartService (shop tables), AddressInfoService
checkout.py        BaseCheckoutService: validated cart -> order
pricing.py         Shared offer/price/stock reads for every checkout path
address.py         Cart address write serializer
views.py           Customer and guest routes
admin_views.py     Admin cart list/detail
serializers.py     Item add/quantity, sync, validate payloads
```

## Shared, Not Duplicated

- `BaseCartService` and `BaseCheckoutService` are the single implementation of cart rules and checkout sequencing. `MarketplaceCartService` subclasses `BaseCartService`, and both order flows reach checkout through `domains/order/flow.py`'s `BaseOrderService(BaseCheckoutService)`; a subclass supplies its models and must not restate a step.
- `pricing.py` is the only place prices, availability, and stock are read for a cart or order. A flow decides which rows to load; it must not re-derive pricing rules.
- Offer selection itself lives in `domains.marketplace.offer_selection` (`attach_offers`, `select_offer`); `pricing.py` wraps it for cart use. Checkout must attach offers before reading a price.

## Offer Pinning

- `CartItem.offer` is nullable and pins the seller the customer chose on the product page.
- `items`, `sync`, `merge`, and `validate` accept an optional `offer_id`; payloads return `offer_id`.
- The pin is re-applied after `attach_offers()`, and checkout applies it before validation and reservation.
- A retired pin makes the line unavailable. Sync falls back to automatic selection only for a stale guest pin.

## Routes

Customer, under `/api/cart/`: ``, `items`, `items/<id>`, `items/<id>/move-to-wishlist`, `items/<id>/move-to-preorder`, `sync`, `clear`, `merge`, `address`, `validate`, `validate-items`.
Admin: `admin/carts`, `admin/carts/<id>`.

`validate` (POST) and `validate-items` are the guest paths and are public; `sync` and `merge` require a customer, and so does everything else. A guest cart is never persisted.

## Invariants

- One cart per customer; `Cart.customer` is a `OneToOneField`.
- `(cart, variant)` is unique and `quantity > 0` is a database check constraint.
- Moving an item to wishlist or preorder creates the destination record first and then deletes the cart item. Only `move_to_preorder` is wrapped in a transaction, and it rejects a product whose status is not `preorder`.

## Constraints On Change

- Cart totals, availability, and stock reservations belong to the services. Views only map errors to the response envelope.
- Do not add a cart-side price calculation that skips `attach_offers()`.
