# Notifications Domain

Follow the backend instructions in `../../AGENTS.md`.

## Role

Provider-neutral notification records and their asynchronous delivery (currently SMS).

## Notifications

Notifications are provider-neutral audit records delivered asynchronously through Celery.

- Call `SMSService`; do not enqueue provider tasks directly from views.
- Sending requires an active provider and normally an active default SMS provider.
- The only implemented adapter is `fake-sms`, guarded by `NOTIFICATIONS_ALLOW_FAKE_SMS`.
- Sensitive bodies remain available only while pending and are redacted after success, failure, queue failure, or expiry cleanup.
- Never expose confirmation codes or sensitive notification bodies through APIs, admin, or logs.
- A successful 202 response means queued, not delivered.

The seed command does not provision notification provider statuses or a default provider. Fresh development databases need those records before SMS-backed customer flows can work. Production needs a real SMS adapter and external credential configuration.
