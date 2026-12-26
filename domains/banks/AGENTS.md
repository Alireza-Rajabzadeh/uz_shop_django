# Banks Domain

Follow the backend instructions in `../../AGENTS.md`.

## Role

Bank reference data: the platform's list of Iranian banks plus the patterns used to validate the card, account, and SHEBA numbers that name a bank.

## Structure

```text
models/bank.py     Bank: name, fa_name, regex patterns, is_active
```

There is no `urls.py`, no views, and no API. Other domains consume banks through the seeded reference rows.

## Rules

- `Bank` rows are seeded reference data (`core/management/seeders/configs/banks.py`); the source file is `core/management/data/banks.json`.
- `fa_name` is the unique key; `name` is not.
- The three regex fields are stored patterns, not compiled validators. A caller validates its own input with them.
- Retire a bank with `is_active=False`; do not delete a row another domain may reference (for example `business_payments.BusinessPaymentChannel.bank`, which is `SET_NULL`).
