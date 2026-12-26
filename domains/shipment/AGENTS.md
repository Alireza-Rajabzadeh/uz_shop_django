# Shipment Domain

Follow the backend instructions in `../../AGENTS.md`.

## Role

Shipment method and pricing-method reference data, plus the calculation services cart, order, and business consume. This domain is **services only**: it mounts no API routes.

## Structure

```text
models/            ShipmentMethod, ShipmentPricingMethod (both immutable-code)
data/              Seed rows: shipment_methods.py, pricing_methods.py
enums/             ShipmentMethodEnum, ShipmentPricingMethodEnum
services/          ShipmentPricingService, ShipmentCalculationService
```

## Two Services, Two Questions

- `ShipmentPricingService` answers "what does this business's chosen method cost?" Callers pass the pricing configuration; the service does not read `BusinessShipment`. Only `fixed` with `{"cost": <amount>}` is implemented; unsupported methods raise.
- `ShipmentCalculationService` answers "what does shipping this cart/order cost?" It is currently a placeholder returning a zero-final-price quote. Treat it as a seam, not a finished calculation.

## Reference Data Rules

- `code` is the contract and is written once (`ImmutableCodeModel`); name, description, and activation stay editable.
- The seed list is a platform catalogue — it does not claim every business supports every method.
- A pricing-method row and its calculator are deliberately separate, so seeding a future method never silently enables an unfinished formula. `ShipmentPricingService.CALCULATORS` is the implementation registry.

## Consumers

- `domains/cart` checkout and `BaseCartService` call `ShipmentCalculationService`.
- `domains/business` (`BusinessShipmentService`) and `domains/vendor` call `ShipmentPricingService`.

## Constraints On Change

- Adding a method means: enum member, seed row, and a calculator branch. Do not add only a seed row.
- If an API is ever added for this domain, add it deliberately and update `project-knowledge/DOMAIN-MAP.md`; today it is intentionally unrouted.
