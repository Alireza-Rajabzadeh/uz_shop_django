# Catalog Domain

Follow the backend instructions in `../../AGENTS.md`.

## Role

Products, categories, variants, brands, attributes, and product media. Catalog owns the product aggregate and its write rules; inventory and pricing live elsewhere.

## Catalog Writes

- Only available files may be attached to products.
- Use Catalog services for aggregate product, category-detail, variant, and media writes.
- Creating a variant is a catalog operation and does not touch a warehouse. `ProductService.add_variant_to_product` applies stock only when the caller submits it (`inventory_submitted=True`, derived by the API serializer from the presence of `inventory` / `serial_items`); the catalog `variant-form-options` response carries no `default_warehouse`. Stock is added afterwards through the business-scoped inventory services.
- Current catalog endpoints are administrative and permission-controlled. They are not a public storefront contract.

## Category Seeding

- Canonical category IDs start at `1001`; category seeding updates those IDs without deleting pre-existing categories.
