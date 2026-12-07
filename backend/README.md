# Backend feature structure

For new features, follow the layout used by projects.

- `routers/` defines endpoints, authentication dependencies, status codes and response headers.
- `schemas/` defines Pydantic request validation and response contracts.
- `services/` implements feature operations, owner-scoped queries and transaction boundaries. Pass in the request’s database session.
- `models/` maps database tables. Put schema changes in `migrations/versions/`.
- `tests/` exercises API behavior, including access boundaries for user-owned records.

## Authentication sessions

Run `alembic upgrade head` from the backend directory before starting the updated API. Pre-rotation login cookies require a fresh sign-in. Access JWTs default to 60 minutes, refresh cookies to seven sliding days, inactivity to three days, and duplicate refresh grace to five seconds. Configure these with `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_DAYS`, `SESSION_INACTIVITY_DAYS`, and `REFRESH_GRACE_SECONDS`.

Authenticated foreground feature requests opt into activity tracking through `X-SpecPlan-Activity: 1`. Session probes, polling and refresh calls do not count. Successful activity is recorded at most once per minute, so the idle cutoff has up to one minute of tolerance. Use the shared client request wrapper for protected endpoints and leave activity disabled for automatic requests.

PostgreSQL serializes rotation and logout on the session row. The immediately preceding refresh secret can reproduce its successor within the original grace window. Login prunes tokens expired for more than 30 days and families revoked or inactive beyond that retention window. Sessions in other browsers have independent families. Set `TEST_POSTGRES_ROTATION=1` when running the backend tests to exercise concurrent connections in an isolated PostgreSQL schema.

## Local drawing storage

Uploaded originals live under the repository's ignored `storage/` directory. Active files use `floor-plans/<project UUID>/<drawing UUID>.<extension>`. After BOM generation, the reference copy lives under `bom-references/<project UUID>/`. PostgreSQL tracks the relative key and original display name. Preview endpoints check ownership before reading the private file.

Set `DRAWING_STORAGE_DIR` to override the root (relative paths resolve from the repository). Use the same root for Alembic and the API. Back up the directory together with PostgreSQL. Migration `0c2f34a59b71` verifies every exported original byte for byte before dropping the former binary columns. Downgrading reads the files back into PostgreSQL.
