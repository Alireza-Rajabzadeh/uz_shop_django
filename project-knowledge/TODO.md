# Follow-ups

Known design gaps that are deliberately not implemented yet. Folding one into a task means getting approval first: none of these are behavior-preserving cleanups.

## Trailing-Slash Normalization

API routes mix forms: `/api/order` and `/api/order/` both exist, and `wishlist`, `preorder`, and `order` are each mounted twice (a direct list/create view plus an included URLconf). This is a response-side artifact, not an intentional contract.

Goal: one layer that makes every `/api/...` route answer identically with and without the trailing slash, then collapse the duplicated mounts.

Constraints:
- Existing callers must keep working while both forms still resolve.
- The direct-view mounts (`/api/wishlist`, `/api/preorder`, `/api/order`) must be folded into the included URLconfs deliberately, not as a side effect.
- Add route tests before collapsing anything.

## Inventory Price History In MongoDB

Price history currently spans two stores. `domains/inventory/services/inventory_pricing_service.py` creates `inventory.VariantPriceHistory` in PostgreSQL and then mirrors the change into the Mongo `price_history` collection via `price_history_mongo.log_price_change()` (`business_id` included). `marketplace.OfferPriceHistory` is a third, separate append-only trail for offer pricing.

Open question: whether `VariantPriceHistory` should move fully to MongoDB or whether the PostgreSQL/Mongo split is intentional (queryable rows vs. append-only history).

No implementation is planned now. Any change must keep the pricing read path and the marketplace audit trail consistent.
