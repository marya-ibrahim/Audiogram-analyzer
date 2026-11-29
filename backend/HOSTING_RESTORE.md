# Restored after the layered refactor (v8 → v9)

The v8 refactor dropped some hosting pieces and one endpoint. These are back, in the new layered structure.

| What | Where |
|---|---|
| PostgreSQL through `DATABASE_URL` (SQLite stays the default when it is not set) | `audiogram/settings.py`, `.env.example` |
| whitenoise (serves `/static/`, needed by `/admin/` on a host) | `settings.py` (middleware + `STORAGES`) |
| Render support: `RENDER_EXTERNAL_HOSTNAME` is trusted automatically; `SECURE_PROXY_SSL_HEADER` when `DEBUG=False` | `settings.py` |
| `requirements.txt`: minimum versions instead of pinned ones, plus `psycopg2-binary`, `dj-database-url`, `whitenoise`, `scikit-learn` | `requirements.txt` |
| `DELETE /api/audio/sessions/{id}/` → 204 (404 if the session is not the user's). Results and events are deleted with it. | `api/views.py` → `SessionService.delete_session` → `SessionRepository.delete` |
| CI workflow (GitLeaks, pytest, migrations check, Locust) | `.github/workflows/ci.yml` at the **repo root**, runs inside `backend/` |

## Verification
- 4 new tests in `audio_engine/tests/test_delete_session.py`. Total: **178, all passing**.
- `makemigrations --check`: no missing migrations.
- With `DATABASE_URL=postgres://...`, `DEBUG=False` and `RENDER_EXTERNAL_HOSTNAME` set, settings load with the PostgreSQL engine, and `collectstatic` works.

## After pulling
```
pip install -r requirements.txt
python manage.py migrate
```
