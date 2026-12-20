"""Configured roots are exercised only with synthetic data in temporary folders."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

REPO = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("override_url", [False, True])
def test_configured_root_roundtrip_from_another_directory(tmp_path, override_url):
    root = tmp_path / "synthetic data % fixture"
    root.mkdir()
    env = os.environ.copy()
    env["KESTREL_DATA_ROOT"] = str(root)
    env["PYTHONPATH"] = str(REPO) + os.pathsep + env.get("PYTHONPATH", "")
    env.pop("KESTREL_DATABASE_URL", None)
    expected_db = root / "kestrel.db"
    if override_url:
        expected_db = tmp_path / "explicit.db"
        env["KESTREL_DATABASE_URL"] = "sqlite:///" + expected_db.as_posix()
    code = '''
from pathlib import Path
from backend.infrastructure.persistence.paths import get_data_root
from app.storage import database, notebook_storage, board_model
from app.storage.notebook_storage import NotebookStorage
from app.storage.board_model import BoardModel
import backend.infrastructure.persistence.learning
assert get_data_root() == Path(ROOT)
assert Path(database.get_db_path()) == Path(EXPECTED_DB)
assert Path(notebook_storage.BOARDS_DIR) == Path(board_model.BOARDS_DIR) == Path(ROOT) / 'boards'
assert Path(notebook_storage.INDEX_FILE) == Path(ROOT) / 'notebooks_index.json'
assert Path(notebook_storage.FOLDERS_FILE) == Path(ROOT) / 'folders_index.json'
from app.storage.database_ops import bootstrap_db
bootstrap_db()
folder = NotebookStorage.create_folder('Synthetic folder')
nb = NotebookStorage.create_notebook('Synthetic notebook', folder_id=folder['id'])
NotebookStorage.save_notebook(nb['id'], nb['name'], [{'type':'fixture', 'text':'2x=4'}])
assert NotebookStorage.load_notebook(nb['id'])['items'][0]['text'] == '2x=4'
assert NotebookStorage.get_index()[0]['folder_id'] == folder['id']
board = BoardModel('Legacy synthetic board', board_id='legacy-synthetic')
board.items = [{'type':'fixture', 'text':'x=2'}]
board.save()
assert BoardModel.load(board.board_id).items == board.items
from app.storage.database_ops import create_notebook
record = create_notebook('SQL synthetic notebook')
assert (Path(ROOT) / 'boards' / (record.id + '.json')).exists()
database.get_engine().dispose()
assert Path(EXPECTED_DB).exists()
'''
    result = subprocess.run([sys.executable, "-B", "-c",
        f"ROOT={str(root)!r}\nEXPECTED_DB={str(expected_db)!r}\n" + code],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr


def test_default_and_relative_roots_are_independent_of_working_directory(tmp_path):
    env = os.environ.copy()
    env.pop("KESTREL_DATA_ROOT", None)
    env["PYTHONPATH"] = str(REPO) + os.pathsep + env.get("PYTHONPATH", "")
    code = '''
from pathlib import Path
import os
from backend.infrastructure.persistence.paths import get_data_root
assert get_data_root() == Path(REPO) / 'storage_data'
os.environ['KESTREL_DATA_ROOT'] = 'relative-synthetic-root'
assert get_data_root() == Path(REPO) / 'relative-synthetic-root'
assert not get_data_root().exists()
'''
    result = subprocess.run([sys.executable, "-B", "-c", f"REPO={str(REPO)!r}\n" + code],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
