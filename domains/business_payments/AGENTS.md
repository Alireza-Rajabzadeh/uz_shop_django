# Business Payments Domain

Follow the backend instructions in `../../AGENTS.md`.

## Role

Business-scoped payment configuration: a business's own methods, channels, payments, and payment documents, exposed to the vendor panel under `/api/vendor/business-payments/`.

The platform-owned counterpart is `domains.payments`. They are separate packages with separate tables; this domain does not subclass or replace it. If a concern is about the shop's platform payment configuration, it belongs in `payments`; if it belongs to one `BusinessProfile`, it belongs here.

## Development Seeder

- `seed_business_payment_channels` backfills the vendor payment methods (`card_to_card`, `deposit_to_account`) and one channel per method for businesses that already exist, using generated placeholder numbers; it never touches channels a business configured itself. The shop-side `PaymentsSeeder` does not cover these tables.
