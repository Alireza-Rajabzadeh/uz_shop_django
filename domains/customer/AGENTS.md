# Customer Domain

Follow the backend instructions in `../../AGENTS.md`.

## Role

Customer accounts: registration, two-step phone/password login, profile, preferences, addresses, and customer administration.

## Structure

```text
models/            Customer, CustomerStatus, CustomerPreference, CustomerAddress
auth.py            CustomerJWTAuthentication (user_type == "customer")
services/          CustomerService, CustomerAuthService, CustomerAddressService
serializers/       customer.py, address.py, admin.py
views.py           Registration, login/confirmation, profile, addresses, location options
admin_views.py     Admin customer list/detail/addresses/statuses
tasks.py           Customer-side asynchronous work
```

## Authentication

- `Customer` extends `AbstractBaseUser`; `USERNAME_FIELD` is `phone`.
- Login is intentionally two-step: `login` validates credentials and sends a challenge without issuing tokens; `login/confirmation` consumes the code, rechecks state, issues tokens, and updates `last_login`.
- Token issuance, confirmation consumption, password reset, and phone verification all live in `services/auth_service.py` — do not build a parallel token path in a view.
- `auth.py` rejects a token whose `user_type` is not `customer`, an inactive status, and (when enabled) a password-hash mismatch.

## Phone And Password Rules

- Every phone write and lookup goes through `core.utils.phone.normalize_phone`; the model also normalizes on save and a regex check constraint backs the canonical format.
- Forgot-password initiation is account-enumeration safe: eligible and ineligible phones return the same response shape.
- Password reset never returns a JWT. Old sessions are cut off through the password fingerprint.
- Phone confirmation uses `ConfirmedRequestService`; never reimplement code storage or comparison here.

## Routes

Under `/api/customer/`:
- Public: `register`, `login`, `login/confirmation`, `password/forgot`, `password/forgot/confirmation`, `location-options/countries|states|cities`.
- Customer: `me`, `me/password`, `me/phone/confirmation`, `me/phone/confirmation/verify`, `addresses`, `addresses/<id>`, `preferences`.
- Admin: `customers`, `customers/<id>`, `customers/<id>/addresses`, `customers/<id>/addresses/<address_id>`, `statuses`.

## Invariants

- `phone` is unique with a canonical-format check constraint; `customer_code` (`CUS-00001`) is unique and generated on save.
- `Customer.status` is a `PROTECT` FK to `CustomerStatus`; status rows are seeded.
- `CustomerPreference` is one-to-one with the customer.

## Constraints On Change

- Do not issue or refresh tokens outside the auth service.
- Do not add a phone path that skips `normalize_phone`, and do not add a customer-facing error shape that reveals whether a phone exists.
