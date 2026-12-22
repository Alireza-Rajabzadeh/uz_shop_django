# Database Models

Concrete Django model classes currently defined in each domain's `models/` package. Abstract base classes are not listed.

- **`banks`**: `Bank`
- **`business`**: `BusinessCategory`, `BusinessCharge`, `BusinessPhone`, `BusinessProfile`, `BusinessProfileServiceMode`, `BusinessServiceMode`, `BusinessShipment`, `BusinessSocialLink`, `BusinessStatus`, `BusinessSubdomain`, `BusinessSubdomainStatus`, `BusinessWorkingDay`, `SocialMedia`, `SocialMediaIcon`
- **`business_content`**: `LandingPage`, `Page`, `SEORecord`, `SuggestionPage`
- **`business_payments`**: `BusinessPayment`, `BusinessPaymentChannel`, `BusinessPaymentChannelSupportedMethod`, `BusinessPaymentDocument`, `BusinessPaymentMethod`, `BusinessPaymentStatus`
- **`cart`**: `Cart`, `CartItem`
- **`catalog`**: `Brand`, `BrandCategory`, `Category`, `CategoryDetail`, `CategoryDetailOption`, `CategoryDetailRelation`, `CategoryStatus`, `CategoryVariantAttribute`, `Product`, `ProductDetails`, `ProductFile`, `ProductStatus`, `ProductVariantSelection`, `ProductVariantStatus`, `ProductVariants`, `VariantAttribute`, `VariantOption`, `VendorProduct`, `VendorProductDetails`, `VendorProductFile`, `VendorProductStatus`
- **`content`**: `LandingPage`, `Page`, `SEORecord`
- **`customer`**: `Customer`, `CustomerAddress`, `CustomerPreference`, `CustomerStatus`
- **`files`**: `File`, `FileStatus`
- **`importing`**: `ExternalProductIdentity`
- **`inventory`**: `Inventory`, `InventoryAttributeDefinition`, `InventorySupply`, `InventorySupplyConsumption`, `InventorySupplyCost`, `InventoryTransfer`, `InventoryType`, `InventoryUnit`, `InventoryUnitAttribute`, `VariantPriceHistory`, `VariantPricing`, `Warehouse`, `WarehouseStatus`
- **`location`**: `City`, `Country`, `State`
- **`marketplace`**: `BusinessOffer`, `MarketplaceCart`, `MarketplaceCartItem`, `MarketplaceOrder`, `MarketplaceOrderAction`, `MarketplaceOrderHistory`, `MarketplaceOrderItem`, `MarketplaceOrderItemReservation`, `MarketplaceOrderPayment`, `MarketplaceOrderStatus`, `MarketplaceOrderStatusAction`, `MarketplacePaymentDocument`, `MarketplaceReturnRequest`, `MarketplaceReturnRequestEvidence`, `MarketplaceReturnRequestItem`, `OfferPriceHistory`, `OrderCharge`, `PricingStrategy`
- **`notifications`**: `Provider`, `ProviderStatus`, `SentNotification`
- **`order`**: `Order`, `OrderAction`, `OrderHistory`, `OrderItem`, `OrderItemReservation`, `OrderStatus`, `OrderStatusAction`, `ReturnRequest`, `ReturnRequestEvidence`, `ReturnRequestItem`
- **`packages`**: `Feature`, `Package`, `PackageFeature`, `PackagePriceHistory`
- **`payments`**: `Payment`, `PaymentChannel`, `PaymentChannelSupportedMethod`, `PaymentDocument`, `PaymentMethod`
- **`preorder`**: `PreOrder`
- **`shipment`**: `ShipmentMethod`, `ShipmentPricingMethod`
- **`storefront`**: None
- **`users`**: None (uses Django's built-in user model)
- **`vendor`**: `Vendor`, `VendorPreference`, `VendorStatus`
- **`vendors_club`**: `VendorClubActivity`, `VendorClubMembership`, `VendorClubPointTransaction`, `VendorClubPointTransactionType`
- **`wishlist`**: `Wishlist`
