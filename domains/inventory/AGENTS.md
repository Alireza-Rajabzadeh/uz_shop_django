# Inventory Domain

Follow the backend instructions in `../../AGENTS.md`.

## Role

Stock and costing per business: warehouses, units and quantities, supplies, transfers, pricing configuration, and price history.

## Inventory Rules

- Use Inventory services for stock mutations and strategy-specific rules.
- Inventory type changes require an inactive marketplace offer (`BusinessOffer.is_active`); `InventoryService.inventory_type_change_gate(variant, business)` reports the rule without raising.
- Converting serialized → normal moves live units to the `changed_type` state. They keep the audit trail but are never sellable and are excluded from stock totals. Purge them manually with `python manage.py purge_changed_type_units --older-than-days 90` (`--dry-run` previews); there is deliberately no beat schedule, so the 90-day retention window stays an operator decision.

## Inventory Business Scope

Inventory is a business-level feature: stock, warehouses, supplies, pricing, and reports all belong to exactly one `BusinessProfile`.

- Access is a global `inventory.*` permission set plus a runtime business scope, not per-business RBAC. The scope is the `business_id` query parameter; the literal `all` (or omitting the parameter on an aggregate-capable read) selects the cross-business aggregate.
- `inventory.view_all_business` gates the aggregate. Aggregate reads also require `inventory.view_inventory`. Writes never aggregate: a warehouse, supply, or price must name one business, and a write in aggregate scope is refused.
- `domains/inventory/api/scope.py` owns the vocabulary: `resolve_business` (may return `None` for aggregate), `require_business` (raises for aggregate/unset), `is_aggregate`, and `scope_permits`. Use these instead of re-deriving the query parameter in a view.
- `Warehouse.business` and `InventorySupply.business` are `NOT NULL` `PROTECT` foreign keys, matching `Inventory.business`. A supply's business always mirrors its warehouse's. `VariantPriceHistory` also carries its business so two businesses applying a price for one variant stay distinguishable; the Mongo `price_history` collection stores `business_id` the same way.
- Pricing is deliberately single-business: `BusinessOffer` is unique on `(business, variant)`, so a price cannot be applied across the aggregate, and `InventoryPricingService` requires an explicit business rather than falling back to a singleton profile.
- `GET /api/inventory/businesses` lists `{id, name}` for the scope selector behind `inventory.view_inventory` (not `business.view_businessprofile`), so an inventory operator can pick a scope without the business module's read permission.
- The vendor API resolves its business from the authenticated vendor and does not use `scope.py`; the vendor warehouse/supply serializers keep `business_id` optional so that path is unchanged.
