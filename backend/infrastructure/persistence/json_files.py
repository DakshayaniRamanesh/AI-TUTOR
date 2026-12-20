"""Single-file atomic JSON persistence and explicit last-good recovery.

This is not a transaction across JSON, SQL and indexes, or a cross-process lock.
"""
import json
import os
from pathlib import Path
import tempfile
import threading
import uuid
import warnings

_lock = threading.RLock()


class StorageRecoveryError(OSError):
    """Unreadable storage must not be overwritten as if it were empty."""


def _read(path, expected_type):
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, expected_type):
        raise ValueError(f"Expected {expected_type.__name__} in {path}")
    return value


def _backup(path):
    return path.with_name(path.name + ".bak")


def read_json(path, expected_type):
    """Use a valid previous version on corruption; never modify files on read."""
    path = Path(path)
    with _lock:
        try:
            return _read(path, expected_type)
        except (OSError, ValueError) as primary_error:
            backup = _backup(path)
            if not path.exists() and not backup.exists():
                raise FileNotFoundError(path) from primary_error
            try:
                value = _read(backup, expected_type)
            except (OSError, ValueError) as error:
                raise StorageRecoveryError(
                    f"Cannot read {path} or its backup; files were left unchanged."
                ) from error
            warnings.warn(
                f"Reading last-good backup for {path}; primary left unchanged",
                RuntimeWarning, stacklevel=2,
            )
            return value


def _atomic_bytes(path, content):
    """Flush a sibling temporary file before atomically replacing the target."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def write_json(path, value, expected_type):
    """Keep the valid previous target in .bak; never truncate the target."""
    if not isinstance(value, expected_type):
        raise ValueError(f"Expected {expected_type.__name__}")
    content = json.dumps(value, indent=2).encode("utf-8")
    path = Path(path)
    with _lock:
        if path.exists():
            try:
                _read(path, expected_type)
            except (OSError, ValueError) as error:
                raise StorageRecoveryError(
                    f"Cannot overwrite unreadable {path}; explicitly restore a verified backup first."
                ) from error
            _atomic_bytes(_backup(path), path.read_bytes())
        elif _backup(path).exists():
            raise StorageRecoveryError(f"Missing {path} has a backup; restore it before saving.")
        _atomic_bytes(path, content)


def restore_json_backup(path, expected_type):
    """Explicit repair only: refuse a healthy primary; preserve corrupt bytes."""
    path = Path(path)
    with _lock:
        backup = _backup(path)
        try:
            value = _read(backup, expected_type)
        except (OSError, ValueError) as error:
            raise StorageRecoveryError(f"No readable backup for {path}") from error
        preserved = None
        if path.exists():
            try:
                _read(path, expected_type)
            except ValueError:
                preserved = path.with_name(path.name + ".corrupt." + uuid.uuid4().hex)
                _atomic_bytes(preserved, path.read_bytes())
            else:
                raise StorageRecoveryError(f"Refusing to replace readable {path} with an older backup.")
        _atomic_bytes(path, backup.read_bytes())
        return value, preserved


def delete_json(path):
    """Delete the backup too, so an intentional deletion cannot be recovered on read."""
    path = Path(path)
    with _lock:
        _backup(path).unlink(missing_ok=True)
        path.unlink(missing_ok=True)
