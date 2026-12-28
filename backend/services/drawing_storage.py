"""Private local drawing objects. Database rows hold relative, server-generated keys."""
import logging
import os
import tempfile
from pathlib import Path
from typing import Literal
from uuid import UUID

from config import settings

Purpose = Literal["floor-plans", "bom-references"]
logger = logging.getLogger(__name__)


class StorageError(Exception):
    pass


def object_key(purpose: Purpose, project_id: UUID, drawing_id: UUID, filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in {".pdf", ".svg", ".png", ".jpg", ".jpeg", ".webp"}:
        raise StorageError("Unsupported drawing format.")
    return f"{purpose}/{project_id}/{drawing_id}{suffix}"


def _path(key: str) -> Path:
    root = (Path(__file__).resolve().parents[2] / settings.drawing_storage_dir).resolve()
    path = (root / key).resolve()
    if not path.is_relative_to(root) or path == root or Path(key).is_absolute():
        raise StorageError("Invalid drawing storage key.")
    return path


def measurement_key(archive_key: str) -> str:
    path = Path(archive_key)
    return f"measurements/{path.parent.name}/{path.stem}.json"


def has_measurements(archive_key: str) -> bool:
    return _path(measurement_key(archive_key)).is_file()


def write(key: str, data: bytes):
    path = _path(key)
    stage = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            if path.read_bytes() != data:
                raise StorageError("A different drawing already uses this storage key.")
            return
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            stage = Path(tmp.name)
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(stage, path)
    except OSError as exc:
        raise StorageError("Could not save the drawing to local storage.") from exc
    finally:
        if stage is not None:
            stage.unlink(missing_ok=True)


def read(key: str) -> bytes:
    try:
        return _path(key).read_bytes()
    except OSError as exc:
        raise StorageError("The drawing file is unavailable in local storage.") from exc


def discard(key: str):
    # Called after the metadata transaction commits. Cleanup failure must never
    # make a successfully committed operation look retryable to its caller.
    try:
        _path(key).unlink(missing_ok=True)
    except OSError:
        logger.exception("Could not remove unreferenced drawing %s", key)
