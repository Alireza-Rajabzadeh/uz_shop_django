# Users Domain

Follow the backend instructions in `../../AGENTS.md`.

## Role

Administrative principals: login, profile, password, admin accounts, roles, and permissions. Uses Django's built-in `User` model — this domain has no models of its own.

## Structure

```text
auth.py            AdminJWTAuthentication (user_type == "admin", active staff)
permissions.py     AdminPrincipalPermission, AdminModelPermission, AdminSuperuserPermission
services/          AuthService, UserManagementService, AdminProfileService
serializers/       admin.py, management.py, profile.py
views.py           Login, self profile/password, admin and role management
users_urls.py      /api/users/ routes
```

## Authentication And Permissions

- Admin login issues a JWT with `user_type == "admin"` and updates `last_login`.
- `auth.py` rejects a token that is not an admin, is inactive, or is no longer staff.
- `AdminPrincipalPermission` gates "is an active staff user"; `AdminModelPermission` then checks the view's declared `method_permissions` for that HTTP method; `AdminSuperuserPermission` gates superuser-only operations.
- A view that needs model permissions must declare its `method_permissions` map. Do not rely on a global default.
- Only a superuser may create or edit a superuser; that guard lives in `UserManagementService`.

## Account Management

- Admin password resets are an explicit admin route, not a profile update.
- Role and permission assignment are separate routes (`role-assignments`, `permission-assignments`) rather than writable fields on the admin serializer.
- Account deactivation is `is_active=False`; do not delete rows other domains audit against.

## Routes

Under `/api/users/`: `login`, `me`, `me/password`, `permissions`, `admins`, `admins/<id>`, `admins/<id>/password`, `admins/<id>/role-assignments`, `admins/<id>/permission-assignments`, `roles`, `roles/<id>`, `roles/<id>/permission-assignments`, `roles/<id>/admin-assignments`, `permission-catalog`, `permission-catalog/<id>`.

## Constraints On Change

- There is no customer or vendor token path in this domain; those principals have their own `auth.py`.
- Do not add a profile field to the admin serializer that should be a dedicated permission-gated route.
