"""Failure injection only in pytest temporary directories; no real data."""
import json
from pathlib import Path

import pytest

from backend.infrastructure.persistence import json_files
from app.storage import notebook_storage, board_model
from app.storage.notebook_storage import NotebookStorage


@pytest.fixture
def notebook_root(tmp_path, monkeypatch):
    monkeypatch.setattr(notebook_storage, "BOARDS_DIR", str(tmp_path / "boards"))
    monkeypatch.setattr(notebook_storage, "INDEX_FILE", str(tmp_path / "notebooks_index.json"))
    monkeypatch.setattr(notebook_storage, "FOLDERS_FILE", str(tmp_path / "folders_index.json"))
    monkeypatch.setattr(board_model, "BOARDS_DIR", str(tmp_path / "boards"))
    return tmp_path


@pytest.mark.parametrize("stage", ["serialize", "fsync", "backup_replace", "primary_replace"])
def test_failed_write_preserves_readable_previous_file(tmp_path, monkeypatch, stage):
    path = tmp_path / "state.json"
    json_files.write_json(path, {"version": 1}, dict)
    original = path.read_bytes()
    replacement = {"version": 2}
    if stage == "serialize":
        replacement["unsupported"] = object()
    elif stage == "fsync":
        def fail_fsync(*args):
            raise OSError("controlled flush failure")
        monkeypatch.setattr(json_files.os, "fsync", fail_fsync)
    else:
        real_replace = json_files.os.replace
        def fail_replace(source, target):
            if Path(target) == (path if stage == "primary_replace" else path.with_name("state.json.bak")):
                raise OSError("controlled replace failure")
            return real_replace(source, target)
        monkeypatch.setattr(json_files.os, "replace", fail_replace)
    with pytest.raises((TypeError, OSError)):
        json_files.write_json(path, replacement, dict)
    assert path.read_bytes() == original
    assert json_files.read_json(path, dict) == {"version": 1}
    assert not list(tmp_path.glob("*.tmp"))
    assert not list(tmp_path.glob(".*.tmp"))


@pytest.mark.parametrize("damage", ["truncated", "wrong_type", "missing"])
def test_backup_read_and_explicit_restore_preserve_evidence(tmp_path, damage):
    path = tmp_path / "state.json"
    json_files.write_json(path, {"version": 1}, dict)
    json_files.write_json(path, {"version": 2}, dict)
    if damage == "missing":
        path.unlink()
        damaged = None
    else:
        damaged = b'{"version":' if damage == "truncated" else b'[]'
        path.write_bytes(damaged)
    with pytest.warns(RuntimeWarning, match="last-good backup"):
        assert json_files.read_json(path, dict) == {"version": 1}
    assert (path.read_bytes() if path.exists() else None) == damaged
    with pytest.raises(json_files.StorageRecoveryError):
        json_files.write_json(path, {"version": 3}, dict)
    restored, preserved = json_files.restore_json_backup(path, dict)
    assert restored == {"version": 1}
    assert json_files.read_json(path, dict) == restored
    if damaged is not None:
        assert preserved.read_bytes() == damaged
    else:
        assert preserved is None
    json_files.write_json(path, {"version": 3}, dict)
    assert json_files.read_json(path, dict) == {"version": 3}


def test_unrecoverable_data_is_not_reported_as_empty(notebook_root):
    index = notebook_root / "notebooks_index.json"
    index.write_bytes(b'broken-primary')
    backup = notebook_root / "notebooks_index.json.bak"
    backup.write_bytes(b'broken-backup')
    with pytest.raises(json_files.StorageRecoveryError):
        NotebookStorage.get_index()
    with pytest.raises(json_files.StorageRecoveryError):
        NotebookStorage._save_index([])
    with pytest.raises(json_files.StorageRecoveryError):
        json_files.restore_json_backup(index, list)
    assert index.read_bytes() == b'broken-primary'
    assert backup.read_bytes() == b'broken-backup'


def test_restore_refuses_to_roll_back_a_readable_primary(tmp_path):
    path = tmp_path / "state.json"
    json_files.write_json(path, {"version": 1}, dict)
    json_files.write_json(path, {"version": 2}, dict)
    with pytest.raises(json_files.StorageRecoveryError):
        json_files.restore_json_backup(path, dict)
    assert json_files.read_json(path, dict) == {"version": 2}


def test_notebook_index_and_folder_backup_recovery(notebook_root):
    folder = NotebookStorage.create_folder("Synthetic folder")
    NotebookStorage.rename_folder(folder['id'], 'Updated folder')
    nb = NotebookStorage.create_notebook("Synthetic notebook", folder_id=folder['id'])
    NotebookStorage.save_notebook(nb['id'], 'Updated notebook', [{'text': '2x=4'}])
    path = notebook_root / 'boards' / (nb['id'] + '.json')
    NotebookStorage.save_notebook(nb['id'], 'Updated notebook', [{'text': 'x=2'}])
    path.write_bytes(b'corrupt')
    assert NotebookStorage.load_notebook(nb['id'])['items'] == [{'text': '2x=4'}]
    (notebook_root / 'notebooks_index.json').write_bytes(b'corrupt')
    assert NotebookStorage.get_index()[0]['id'] == nb['id']
    (notebook_root / 'folders_index.json').write_bytes(b'corrupt')
    assert NotebookStorage.get_folders()[0]['name'] == 'Synthetic folder'
    assert board_model.BoardModel.load(nb['id']).items == [{'text': '2x=4'}]


def test_index_failure_after_board_save_keeps_board_and_previous_index(notebook_root, monkeypatch):
    nb = NotebookStorage.create_notebook('Synthetic notebook')
    before = Path(notebook_storage.INDEX_FILE).read_bytes()
    real_replace = json_files.os.replace
    def fail_index(source, target):
        if Path(target) == Path(notebook_storage.INDEX_FILE):
            raise OSError('controlled index replace failure')
        return real_replace(source, target)
    monkeypatch.setattr(json_files.os, 'replace', fail_index)
    with pytest.raises(OSError):
        NotebookStorage.save_notebook(nb['id'], 'Updated notebook', [{'text': 'saved ink'}])
    assert NotebookStorage.load_notebook(nb['id'])['items'] == [{'text': 'saved ink'}]
    assert Path(notebook_storage.INDEX_FILE).read_bytes() == before
    assert NotebookStorage.get_index()[0]['id'] == nb['id']


def test_intentional_notebook_delete_does_not_resurrect_backup(notebook_root, monkeypatch):
    nb = NotebookStorage.create_notebook('Synthetic notebook')
    NotebookStorage.save_notebook(nb['id'], nb['name'], [{'text': 'ink'}])
    from app.storage import database_ops
    monkeypatch.setattr(database_ops, 'delete_notebook_record', lambda notebook_id: None)
    NotebookStorage.delete_notebook(nb['id'])
    with pytest.raises(FileNotFoundError):
        NotebookStorage.load_notebook(nb['id'])
    assert not list((notebook_root / 'boards').glob('*.bak'))
