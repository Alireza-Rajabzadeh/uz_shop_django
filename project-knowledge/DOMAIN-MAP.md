# Domain Map

All existing backend domains under `domains/`, with their general responsibility.

| Domain | Responsibility |
|---|---|
| `banks` | Bank reference data and card, account, and SHEBA number patterns. |
| `business` | Business profiles and business-level configuration such as contact details, categories, service modes, shipments, subdomains, and charges. |
| `business_content` | Business-owned landing pages, content pages, suggestion pages, and SEO metadata. |
| `business_payments` | Business-scoped payment methods, channels, payments, and payment documents. |
| `cart` | Customer shopping carts, cart items, validation/pricing support, and shared checkout foundations. |
| `catalog` | Brands, categories, products, variants, attributes, product media relations, and vendor product submissions. |
| `content` | Platform-owned landing pages, content pages, and reusable SEO records. |
| `customer` | Customer accounts, authentication, profiles, preferences, addresses, and customer administration. |
| `files` | Provider-neutral stored files and their lifecycle management. |
| `importing` | External product import pipelines, runtime jobs, and external product identity records, currently including Digikala. |
| `inventory` | Warehouses, stock units and quantities, supplies and costing, pricing configuration/history, and inventory reporting. |
| `location` | Countries, states/provinces, and cities, including location option listings. |
| `marketplace` | Seller offers and pricing, pricing strategies, and marketplace cart, order, payment, and return flows. |
| `notifications` | Notification providers, statuses, sent-notification records, and SMS delivery tasks. |
| `order` | Shop orders, order lifecycle records, reservations, and return requests. |
| `packages` | Business packages/plans, features, package-feature assignments, price history, and feature entitlements. |
| `payments` | Shop-level payment methods, channels, payments, and payment documents. |
| `preorder` | Customer preorder records and related management operations. |
| `shipment` | Shipment methods, pricing methods, and shipment price calculation. |
| `storefront` | Customer-facing storefront presentation, layout, pages, taxonomy, and product discovery. |
| `users` | Administrative users, authentication, roles, permissions, and profile/management operations. |
| `vendor` | Vendor accounts, authentication, and vendor-facing APIs for business, product, inventory, order, and loyalty features. |
| `vendors_club` | Vendor loyalty activities, point transaction types, memberships, and the points ledger. |
| `wishlist` | Customer wishlist records and related operations. |
