# Wishlist Domain

Follow the backend instructions in `../../AGENTS.md`.

## Role

Customer wishlist: one record per product a customer saved. The preorder counterpart is `domains.preorder`; both are deliberately separate domains over separate tables.

## Structure

```text
models/            Wishlist (customer + product, unique pair)
services/          WishlistService
views.py           Customer list/create/exists/remove
admin_views.py     Admin wishlist list/detail
urls.py            /api/wishlist/ routes
```

## Rules

- `(customer, product)` is unique and indexed by customer/date and product. Duplicate creation is caught from the `IntegrityError` and reported as a validation error, not a duplicate row.
- Any existing product can be wishlisted; unlike `preorder`, there is no product-status gate.
- Customer routes require a customer principal; every operation is scoped to `request.user`.
- `WishlistService` raises its own `ValidationError` carrying a field→message map; views translate that into the response envelope.
- `exists` is a small GET used by panels to toggle the button state; keep its payload minimal.

## Routes

Under `/api/wishlist/`:

- Customer: `` (list/create), `exists`, `products/<product_id>` (remove).
- Admin: `admin/wishlists`, `admin/wishlists/<id>`.

`/api/wishlist` and `/api/wishlist/` are both mounted (direct list/create view plus the included URLconf). Treat both as the existing contract. See `project-knowledge/TODO.md`.

## Constraints On Change

- Moving an item between cart, wishlist, and preorder is owned by `cart`; this domain does not read or write cart rows.
- Remove is by product id, so a customer never needs to know the wishlist row id.
