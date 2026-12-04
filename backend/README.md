# Backend feature structure

For new features, follow the layout used by projects.

- `routers/` defines endpoints, authentication dependencies, status codes and response headers.
- `schemas/` defines Pydantic request validation and response contracts.
- `services/` implements feature operations, owner-scoped queries and transaction boundaries. Pass in the request’s database session.
- `models/` maps database tables. Put schema changes in `migrations/versions/`.
- `tests/` exercises API behavior, including access boundaries for user-owned records.
