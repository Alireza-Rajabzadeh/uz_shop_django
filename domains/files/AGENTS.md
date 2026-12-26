# Files Domain

Follow the backend instructions in `../../AGENTS.md`.

## Role

Provider-neutral stored files and their lifecycle: upload, storage aliases, and availability. Other domains attach files; they do not own the object lifecycle.

## File Storage

- Store provider-neutral object keys, not bucket names, credentials, or permanent URLs.
- Generate URLs through `FileService` and the configured storage alias.
