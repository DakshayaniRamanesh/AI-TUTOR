"""Recorded workspace override must apply to media listings and local board history."""
import importlib.util
from pathlib import Path

from app.services.collaboration.git_notes_manager import GitNotesManager
from app.storage import downloads_manager


def test_git_history_and_media_downloads_use_explicit_root(monkeypatch, tmp_path):
    data = tmp_path / "synthetic"
    monkeypatch.setenv("KESTREL_DATA_ROOT", str(data))
    monkeypatch.setattr(GitNotesManager, "ensure_repo_exists", lambda _: None)
    monkeypatch.setattr(GitNotesManager, "sync_boards_to_repo", lambda _: None)
    manager = GitNotesManager()
    assert Path(manager.repo_dir) == data / "git_notes_repo"
    assert Path(manager.boards_source_dir) == data / "boards"
    supplied = tmp_path / "explicit-git"
    assert GitNotesManager(str(supplied)).repo_dir == str(supplied)

    spec = importlib.util.spec_from_file_location("isolated_downloads", downloads_manager.__file__)
    isolated = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(isolated)
    items = isolated.DownloadsManager()
    items.add_download("Fixture", str(data / "fixture.mp4"))
    assert Path(isolated.INDEX_FILE) == data / "downloads" / "downloads_index.json"
    assert isolated.DownloadsManager().get_all()[0]["title"] == "Fixture"
