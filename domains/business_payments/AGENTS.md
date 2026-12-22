# Business Payments Domain

Follow the backend instructions in `../../AGENTS.md`.

## Development Seeder

- `seed_business_payment_channels` backfills the vendor payment methods (`card_to_card`, `deposit_to_account`) and one channel per method for businesses that already exist, using generated placeholder numbers; it never touches channels a business configured itself. The shop-side `PaymentsSeeder` does not cover these tables.
