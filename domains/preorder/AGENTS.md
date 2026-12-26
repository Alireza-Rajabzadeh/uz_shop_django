# Preorder Domain

Follow the backend instructions in `../../AGENTS.md`.

## Role

Customer preorder interest per product. The counterpart record for "I want to be notified" is `domains.wishlist`; both are deliberately separate domains over separate tables.

## Structure

```text
models/            PreOrder (customer + product, unique pair)
services/          PreOrderService
views.py           Customer list/create/exists/remove
admin_views.py     Admin preorder list/detail
urls.py            /api/preorder/ routes
```

## Rules

- `(customer, product)` is unique and indexed by customer/date and product. Duplicate creation is caught from the `IntegrityError` and reported as a validation error, not a duplicate row.
- Only a product whose status is `preorder` can be added; the service enforces that rule, not the view.
- Customer routes require a customer principal; every operation is scoped to `request.user`.
- `PreOrderService` raises its own `ValidationError` carrying a field→message map; views translate that into the response envelope. Do not return ad-hoc error shapes from a view.
- `exists` is a small GET used by panels to toggle the button state; keep its payload minimal.

## Routes

Under `/api/preorder/`:

- Customer: `` (list/create), `exists`, `products/<product_id>` (remove).
- Admin: `admin/preorders`, `admin/preorders/<id>`.

`/api/preorder` and `/api/preorder/` are both mounted (direct list/create view plus the included URLconf). Treat both as the existing contract. See `project-knowledge/TODO.md`.

## Constraints On Change

- Moving an item between cart, wishlist, and preorder is owned by `cart`; this domain does not read or write cart rows.
- Remove is by product id, so a customer never needs to know the preorder row id.
