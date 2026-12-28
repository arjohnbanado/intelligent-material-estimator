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

## Local PDF text recognition

The API runs on Python 3.14. The CPU version of PaddlePaddle used here needs a separate interpreter. From `backend`, run this one-time setup on Windows with 64-bit Python 3.10 and uv installed.

```powershell
uv venv --no-project --python 3.10 ocr/.venv
uv pip install --python ocr/.venv/Scripts/python.exe -r ocr/requirements.txt
./ocr/.venv/Scripts/python.exe ocr/worker.py --setup
```

On Linux use `ocr/.venv/bin/python` for both commands that reference the worker interpreter. Setup downloads the mobile detection and recognition models to `ocr/.models`. Keep this directory and the worker environment on the API host. The API starts the worker when needed and supplies local model directories. No separate server or network connection is required for OCR. The existing Ollama models must also be available locally.

Single-sheet estimates use native text first. Scans, images embedded in PDFs and dense vector drawings also receive an OCR pass. Temporary lossless regions overlap to keep labels intact. Each region has a 1,536 pixel target edge and the underlying page raster is bounded to 32 megapixels before overlap. The worker runs once per drawing using two CPU threads and exits before Ollama inference. Temporary regions and OCR results are discarded after processing.

The preview and OCR renders use a minimum visible stroke width for thin CAD lettering. Measurements and PDF exports read the original geometry. For a detected legend, Ollama gets a smaller overview plus a separate close-up. CPU inference can take several minutes before the first streamed token. The vision request allows 20 minutes between reads, with a five-second connection timeout. If the separate summary request fails, the saved estimate uses the verified material facts or sheet observation.

### SVG floor plans

Upload a single static `.svg` up to 20 MiB. Use inline presentation attributes or simple class rules for line colors. Local symbol references and embedded PNG and JPEG images are supported. Scripts, external resources, document type declarations, complex styles and excessive symbol expansion are rejected. Export as PDF if the drawing depends on external fonts, filters or unsupported styles.

The backend preserves the original SVG in private drawing storage. It creates a temporary in-memory vector PDF with PyMuPDF for previews, OCR, route extraction and exports. Ollama receives rendered PNG images. The browser displays the server-rendered preview after validation. A paper scale alone cannot establish the physical size of an SVG. Include labeled dimensions and a readable legend for route measurement.

### Cable and conduit measurements

Single-sheet PDF estimates use PyMuPDF strokes in upright page points, including straight segments and flattened cubic curves. The local OpenCV worker traces colored centerlines in PNG, JPEG, WebP and scanned pages. The coordinates refer to the oriented image or rendered scan in pixels. The original file stays unchanged. Raster lengths are approximate, especially at junctions, gaps and obscured endpoints.

The estimator matches legend samples to colored runs. A ruled key with unambiguous combined cable and conduit descriptions can supply the assignments directly. Otherwise Ollama selects candidate IDs. Python checks the styles and material names and sums the union of collinear intervals per material. Only explicit cable counts multiply cable length. A single visible pathway cannot establish how many independent cables share it. No allowance is added for slack, hidden segments or vertical drops.

Boundary labels must align with dimension baselines. Where both extension marks are available, their intersections determine the endpoints. Each reference gives a scale from its physical length divided by its digital span. Scales must agree within 2%. Calibration weights accepted references by span. OCR requires two independent selected spans. A single inconsistent, unitless OCR fragment can be excluded when at least three other spans agree.

- **Verified** uses dimension units or a drawing-wide unit statement.
- **Provisional** marks assumptions in the BOM and explains the evidence. Examples include consistent decimal dimensions with matching floor area units, or a printed PDF ratio assuming original print size. A paper ratio alone cannot calibrate pixels.
- **Unresolved** retains digital pathway lengths in the notes and diagnostics without posting meter quantities. Conflicting scales, unclear legend assignments and unmatched colors are reported.

For new estimates, choose **Export → Measurements (JSON)**. This owner-only report includes reference coordinates, scale evidence, per-run segments, assignments, pathway and quantity totals, and exclusions. Reports are stored under `measurements/<project>/<id>.json` in the private drawing storage directory and deleted with their BOM.

Run `./.venv/Scripts/python.exe -m unittest discover -s tests` from `backend`. Set `TEST_PADDLE_OCR=1` to include the installed-model integration test. It generates a drawing locally and checks the measured route using recognized raster labels and native line endpoints.
