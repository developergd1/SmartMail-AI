# SmartMail AI — User Workspace Isolation Architecture

## 1. Independent Workspace Model

SmartMail AI isolates every registered customer into their own workspace:

```text
SmartMail AI
├── Platform Super Admin (Global Platform Oversight Only)
├── User A -> Workspace A (Profile, Future Documents, Email Accounts, History)
├── User B -> Workspace B (Profile, Future Documents, Email Accounts, History)
└── User C -> Workspace C (Profile, Future Documents, Email Accounts, History)
```

Optional `company_name` collected during registration or profile updates is purely informational metadata on the user profile—it never creates a shared company workspace or grants access to other users' accounts.

---

## 2. Backend Isolation Guarantees

1. **Server-Derived Ownership**: `get_current_auth_context` extracts `user_id` and `workspace_id` from the verified JWT, cross-checks them against `users`, `workspaces` (`find_by_id_owned(workspace_id, user_id)`), and active `refresh_sessions`, and ignores any client-supplied IDs or `account_type`.
2. **`WorkspaceScopedRepository`**: Base repository (`app/repositories/base.py`) requiring a valid `workspace_id` on every query/update/delete filter (`find_one_in_workspace`, `find_many_in_workspace`, `update_one_in_workspace`, `delete_one_in_workspace`, `count_in_workspace`).
3. **Immutable Account Metadata**: `PATCH /api/v1/users/me` only permits updating `full_name` and `company_name`; `user_id`, `workspace_id`, `account_type`, and `status` cannot be altered by users.
4. **Super Admin Boundary**: Only `account_type == "super_admin"` can access `/api/v1/admin/*`; normal users receive `403 Forbidden`. Super Admin UI and APIs never return `password_hash` or refresh tokens.
5. **Immediate Revocation**: Deactivating a user via `PATCH /api/v1/admin/users/{user_id}/status` updates both `users.status` and `workspaces.status` and immediately revokes all active `refresh_sessions`, blocking subsequent refresh and Bearer-authenticated requests.

---

## 3. MongoDB Collections & Indexes

| Collection | Key Indexes |
| :--- | :--- |
| `users` | Unique `email`, unique `workspace_id`, `account_type`, `status` |
| `workspaces` | Unique `owner_user_id`, `status` |
| `refresh_sessions` | Unique `token_hash`, `user_id`, TTL on `expires_at` (`expireAfterSeconds=0`) |
| `password_resets` | Unique `token_hash`, `user_id`, TTL on `expires_at` (`expireAfterSeconds=0`) |
