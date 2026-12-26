# Database Models

Concrete Django model classes currently defined in each domain's `models/` package, grouped by domain. Abstract base classes are not listed.

This is a map, not a specification. Rules, invariants, and relationships specific to a domain belong in that domain's `AGENTS.md`.

## Identity

- **`users`** — none. Administrative users use Django's built-in user model.
- **`customer`** — `Customer` (phone-authenticated account, unique phone, generated `customer_code`), `CustomerStatus`, `CustomerPreference`, `CustomerAddress`.
- **`vendor`** — `Vendor`, `VendorStatus`, `VendorPreference`.

## Business

- **`business`** — `BusinessProfile` (one per `Vendor`), `BusinessStatus`, `BusinessCategory`, `BusinessCharge`, `BusinessPhone`, `BusinessSocialLink`, `BusinessServiceMode`, `BusinessProfileServiceMode`, `BusinessShipment`, `BusinessSubdomain`, `BusinessSubdomainStatus`, `BusinessWorkingDay`, `SocialMedia`, `SocialMediaIcon`.
- **`packages`** — `Package`, `Feature`, `PackageFeature` (grant with `config`), `PackagePriceHistory` (written by signals, not services).
- **`vendors_club`** — `VendorClubActivity`, `VendorClubMembership` (one per vendor), `VendorClubPointTransaction` (immutable ledger), `VendorClubPointTransactionType`.
- **`shipment`** — `ShipmentMethod`, `ShipmentPricingMethod`. Reference catalogues only; both extend an immutable-code base.

## Catalog And Stock

- **`catalog`** — `Category`, `CategoryStatus`, `CategoryDetail`, `CategoryDetailOption`, `CategoryDetailRelation`, `CategoryVariantAttribute`, `Brand`, `BrandCategory`, `Product`, `ProductStatus`, `ProductDetails`, `ProductFile`, `ProductVariants`, `ProductVariantStatus`, `ProductVariantSelection`, `VariantAttribute`, `VariantOption`, `VendorProduct`, `VendorProductStatus`, `VendorProductDetails`, `VendorProductFile`.
- **`inventory`** — `Warehouse`, `WarehouseStatus`, `Inventory`, `InventoryType`, `InventoryUnit`, `InventoryUnitAttribute`, `InventoryAttributeDefinition`, `InventorySupply`, `InventorySupplyConsumption`, `InventorySupplyCost`, `InventoryTransfer`, `VariantPricing`, `VariantPriceHistory`.
- **`importing`** — `ExternalProductIdentity`.
- **`files`** — `File`, `FileStatus` (provider-neutral object keys).
- **`location`** — `Country`, `State`, `City`.
- **`banks`** — `Bank` (reference data with card/account/SHEBA patterns).

## Commerce

- **`cart`** — `Cart` (one per customer), `CartItem` (unique per cart+variant, optional pinned `offer`).
- **`order`** — `Order`, `OrderItem`, `OrderStatus`, `OrderStatusAction`, `OrderAction`, `OrderHistory`, `OrderItemReservation`, `ReturnRequest`, `ReturnRequestItem`, `ReturnRequestEvidence`.
- **`marketplace`** — `BusinessOffer` (unique per business+variant), `OfferPriceHistory`, `PricingStrategy`, `MarketplaceCart`, `MarketplaceCartItem`, `MarketplaceOrder`, `MarketplaceOrderItem`, `MarketplaceOrderStatus`, `MarketplaceOrderStatusAction`, `MarketplaceOrderAction`, `MarketplaceOrderHistory`, `MarketplaceOrderItemReservation`, `MarketplaceOrderPayment`, `MarketplacePaymentDocument`, `MarketplaceReturnRequest`, `MarketplaceReturnRequestItem`, `MarketplaceReturnRequestEvidence`, `OrderCharge`.
- **`payments`** — `Payment`, `PaymentMethod`, `PaymentChannel`, `PaymentChannelSupportedMethod`, `PaymentDocument`.
- **`business_payments`** — `BusinessPayment`, `BusinessPaymentMethod`, `BusinessPaymentChannel`, `BusinessPaymentChannelSupportedMethod`, `BusinessPaymentDocument`, `BusinessPaymentStatus`.
- **`preorder`** — `PreOrder` (unique per customer+product).
- **`wishlist`** — `Wishlist` (unique per customer+product).

## Content And Communication

- **`content`** — `LandingPage`, `Page`, `SEORecord`. Platform-owned; no `business` FK.
- **`business_content`** — `LandingPage`, `Page`, `SEORecord`, `SuggestionPage`. Requires a business; slugs are unique per business.
- **`notifications`** — `Provider`, `ProviderStatus`, `SentNotification`.
- **`storefront`** — none. Presentation layer over catalog, inventory, and marketplace.

## Cross-Domain Rules

- The only persisted history that lives outside PostgreSQL today is inventory price history, mirrored in the Mongo `price_history` collection (`business_id` included). See `project-knowledge/TODO.md`.
- `marketplace` order tables carry `business`; shop `order` tables do not. See `project-knowledge/DOMAIN-MAP.md`.
