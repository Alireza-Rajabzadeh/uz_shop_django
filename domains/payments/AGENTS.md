# Payments Domain

Follow the backend instructions in `../../AGENTS.md`.

## Role

Platform-owned (shop) payment configuration: methods, channels, payment records, review decisions, and payment documents. The business-scoped counterpart is `domains/business_payments`; the two are separate packages with separate tables.

## Structure

```text
models/            Payment, PaymentMethod, PaymentChannel, PaymentChannelSupportedMethod,
                   PaymentDocument, ImmutableCodeModel (base)
enums/             PaymentMethodEnum
services/          PaymentService
online_payment_providers/  Base provider, registry, per-provider modules
views.py           Admin methods, channels, and payment review
urls.py            /api/payments/ routes
```

## Provider Model

- A payment method is only usable when a channel supports it and that channel has an available provider.
- `online_payment_providers/registry.py` resolves a provider by code and reports availability. A code with no implemented module is reported unavailable — it is never silently treated as usable.
- `PaymentService.MANUAL_METHODS` (`card_to_card`, `deposit_to_account`) are reviewable without an online provider.

## Rules

- `code` is the stable contract and is written once (`ImmutableCodeModel` rejects a changed code on save); name, description, and activation stay editable. Retire a method or channel with `is_active=False`.
- Admin review of a payment is an explicit decision route (`admin/payments/<id>/<decision>`), not a field write.
- `PaymentService.review_payment()` owns the transition: it updates the payment and the related `order.Order` status under a lock, then consumes or releases the order's reservations through `OrderService`. Do not mutate order status from a payment view.
- Documents are stored through `domains.files`; never persist a bucket name or permanent URL on a payment.

## Routes

Under `/api/payments/` (admin only): `admin/methods`, `admin/methods/<id>`, `admin/payments/<id>/<decision>`, `admin/channels`, `admin/channels/<id>`, `admin/channels/<id>/methods`.

## Constraints On Change

- `payments` holds the shop's platform payment configuration; the business-scoped counterpart is `domains/business_payments` (separate package, separate tables). If a concern belongs to one `BusinessProfile`, it belongs there.
- Adding an online provider means adding a module plus its registry entry; do not add a method row and assume it is payable.
