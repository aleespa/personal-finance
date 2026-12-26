# Users and login

Status: built. The app runs on one person's computer or private server, and is ready for more users.

## Goal

Every Book has one owner, and only that person can open it. Adding someone later is a command,
plus a move to a server they can reach. Not in scope: sharing a Book, public sign-up, email.

## Decisions

| Topic | Decision |
| --- | --- |
| Login | Username and password, always on, also on your own computer: one code path, no "login off" setting. |
| Passwords | Argon2id through `pwdlib` (64 MiB, 3 passes), 12 to 256 characters. |
| Sessions | Random 256-bit token in an `HttpOnly`, `SameSite=Lax` cookie; the database stores its SHA-256. Ends after 30 idle days. Over HTTPS the cookie is also `Secure` with the `__Host-` prefix. |
| Guessing | After 5 failed attempts for a username, one a minute (in memory: one server process). |
| Accounts | Made with `personal-finance users add`. The first one takes every Book from before there were users, and may run importers. |
| Other people's Books | The same 404 as a Book that doesn't exist. |
| Forged requests | A write must be same-origin (`Sec-Fetch-Site`, else `Origin`; neither is a 403). Only `127.0.0.1` and `localhost` are accepted as `Host`, against DNS rebinding. |
| Importers | Scripts run with the server's own access, so saving, trying or running one needs `can_run_importers`, off for everyone but the first user. Scripts don't inherit the server's environment, and on Linux can't read it from the server process, but that is no sandbox. |
| Session ends while working | A dialog asks for the password and the request is repeated, so unsaved edits survive. |
| Backups | Unchanged format, without users or owner. A restored Book belongs to whoever restores it. |

## Alternatives

- **JWT:** ending a session early needs a server-side list, which is what sessions already are.
- **`fastapi-users`:** in maintenance mode.
- **External sign-in (OIDC):** signing in on your own computer would depend on an outside service.
- **Postgres row-level security:** a second barrier, not needed while one dependency guards every route and a test walks them all.

## Before other people use it

1. **Server:** the private install for one person is ready ([docs/server.md](../../server.md)): containers,
   Postgres without a published port, accepted hosts, API docs off and nightly database dumps. Still
   to do for more people: shorter sessions, encrypted dumps stored elsewhere, the price cache in
   Postgres, and a build lock per version instead of one for all.
2. **Importer sandbox:** each run in a throwaway container without network or secrets. Until then,
   `can_run_importers` means trusting that person with everyone's data.
