# 周计 WeekPlan — Backend

FastAPI + SQLAlchemy 2 + SQLite. Requirements: [docs/goal_tracker_mvp.md](../docs/goal_tracker_mvp.md).

## Development

```powershell
cd backend
poetry install
copy .env.example .env        # then edit
poetry run uvicorn app.main:create_app --factory --reload
poetry run pytest
```

API docs: http://127.0.0.1:8000/docs

Without the Apple team id / key id / `.p8` key, code exchange and token revocation are skipped
with a warning (dev only; `WEEKPLAN_ENVIRONMENT=prod` refuses to start without them).

## API overview

All endpoints except `/auth/*` and `/healthz` require `Authorization: Bearer <token>`.

| Method | Path | Who | Purpose |
|---|---|---|---|
| POST | `/auth/apple` | – | Parent Sign in with Apple (`identity_token`, `authorization_code`, raw `nonce`) |
| POST | `/auth/pair` | – | Child device pairs with a 6-digit code (rate limited) |
| POST | `/auth/logout` | any | Revoke current token |
| GET | `/me` | any | Current role and child(ren) |
| DELETE | `/me` | parent | Delete account (revokes Apple token, cascades all data) |
| GET/POST | `/children` | parent | List / create child |
| PATCH | `/children/{id}` | parent | Rename / change timezone |
| POST | `/children/{id}/pairing-code` | parent | New code (10 min, single use, invalidates older codes) |
| GET | `/children/{id}/devices` | parent | Paired devices |
| DELETE | `/children/{id}/devices/{device_id}` | parent | Unpair device |
| GET | `/children/{id}/today` | parent, child | Today's tasks + week goals (parent = "preview child view") |
| GET | `/children/{id}/weeks` | parent, child | Recent weeks with stats (child: no drafts) |
| GET | `/children/{id}/weeks/{monday}` | parent, child | Week detail |
| PUT | `/tasks/{id}/done` | parent, child | Set done true/false (idempotent; published week, not future dates) |
| POST | `/children/{id}/weeks` | parent | Create draft week, optionally copying the previous one |
| PUT | `/weeks/{id}/plan` | parent | Replace goals + tasks (items with `id` keep their state) |
| DELETE | `/weeks/{id}` | parent | Delete a draft |
| POST | `/weeks/{id}/publish` \| `review` \| `reopen` | parent | draft → published → reviewed (→ published) |
| PUT | `/goals/{id}/result` | parent | Mark goal done / partial / missed (+ note) |

## Design notes

- **Tokens**: opaque random bearer tokens, only SHA-256 hashes stored. Pairing codes are HMAC'd with the secret key.
- **Apple refresh token**: obtained at sign-in, Fernet-encrypted at rest, used for revoke on account deletion.
  Login still succeeds if Apple's token endpoint fails; the next sign-in retries.
- **Concurrency**: week status changes and pairing-code consumption are compare-and-set `UPDATE`s;
  task check-in sets a value instead of toggling, so retries are safe.
- **SQLite**: WAL + `busy_timeout`, foreign keys on, cascades via `ON DELETE CASCADE`.
  Network calls to Apple happen before any write transaction.
- **Time**: all timestamps stored as UTC; "today" is computed in the child's timezone, weeks start on Monday.
- **Schema**: tables are created on startup. Introduce Alembic before the first schema change in production.

## Deployment (outline)

```bash
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --workers 1 --proxy-headers
```

- Keep **one worker**: the pairing rate limiter is in-process, and SQLite prefers a single writer process.
- Put Nginx/Caddy in front for HTTPS; `--proxy-headers` makes the rate limiter see real client IPs.
- Back up `data/weekplan.db` (e.g. `sqlite3 weekplan.db ".backup ..."` on a cron).
