"""Restart recovery of the owned LaTeX desktop journal; no provider or network."""
import hashlib
import json
import subprocess
import sys

import pytest

from app.workers.media_client import MediaClient, MediaClientError, owned_request_id


BOARD, SCOPE = "test-board", "test-saved-board-fingerprint"


def client(root, port="8767", actor="synthetic"):
    return MediaClient(actor, {"KESTREL_API_ACTOR_ID": actor, "KESTREL_MEDIA_API_PORT": port,
                               "KESTREL_DATA_ROOT": str(root)})


def compile_intent(c, text="fixture"):
    c.save_latex_draft(BOARD, text)
    alias = owned_request_id()
    row = c._reserve(alias, "compilation", {"notebook_id": BOARD, "latex_code": text}, restore_scope=SCOPE)
    return alias, row


def status(row, value, data=b"original PDF"):
    envelope = json.loads(row["envelope"])
    return {**envelope, "notebook_id": BOARD, "job_id": "a" * 32, "state": value,
            "artifacts": [{"type": "pdf", "id": "b" * 32, "size": len(data),
                           "sha256": hashlib.sha256(data).hexdigest()}]}


def test_pending_ack_survives_fresh_client_process_without_post(tmp_path):
    first = client(tmp_path)
    alias, row = compile_intent(first)
    assert row["job_id"] is None
    # Fresh interpreter and journal connection; only responses from this fixed
    # fixture are injected (simulating an API job committed before losing the reply).
    script = """
import json, sys
from app.workers.media_client import MediaClient
root, scope, alias, request_id, response = sys.argv[1:]
c = MediaClient("synthetic", {"KESTREL_API_ACTOR_ID": "synthetic", "KESTREL_DATA_ROOT": root})
assert c.latex_recovery("test-board", scope) == ("fixture", alias)
calls = []
def read(method, path, *args, **kwargs):
    assert method == "GET"
    calls.append(path)
    return b"original PDF" if "/artifacts/" in path else json.loads(response)
c._request = read
assert c.run(alias, observe_only=True, context=("test-board",), pause=lambda _:None) == {"pdf": b"original PDF"}
assert calls[0] == "/requests/" + request_id
assert c._read(alias)["job_id"] == "a" * 32
"""
    subprocess.run([sys.executable, "-c", script, str(tmp_path), SCOPE, alias, row["id"],
                    json.dumps(status(row, "SUCCEEDED"))], timeout=30, check=True)


def test_newest_scope_and_draft_fence_older_jobs(tmp_path):
    c = client(tmp_path)
    oldest, _ = compile_intent(c, "first")
    latest, _ = compile_intent(c, "second")
    assert oldest != latest and c.latex_recovery(BOARD, SCOPE) == ("second", latest)
    assert c.latex_recovery(BOARD, "different board revision") == ("second", None)
    assert c.latex_recovery("foreign-board", SCOPE) == (None, None)
    assert client(tmp_path, port="8769").latex_recovery(BOARD, SCOPE) == (None, None)
    assert client(tmp_path, actor="foreign").latex_recovery(BOARD, SCOPE) == (None, None)
    c.save_latex_draft(BOARD, "user edited again")
    assert c.latex_recovery(BOARD, SCOPE) == ("user edited again", None)
    c.save_latex_draft(BOARD, "first")
    assert c.latex_recovery(BOARD, SCOPE) == ("first", None)


@pytest.mark.parametrize("state,message", [
    ("FAILED", "failed"), ("CANCELLED", "cancelled"), ("UNCERTAIN", "may have run"),
    ("ACKNOWLEDGED", "acknowledged"),
])
def test_restore_preserves_terminal_outcome(tmp_path, state, message):
    c = client(tmp_path)
    alias, row = compile_intent(c)
    methods = []

    def read(method, *_):
        methods.append(method)
        return status(row, state)

    c._request = read
    with pytest.raises(MediaClientError, match=message):
        c.run(alias, observe_only=True, pause=lambda _: None)
    assert methods == ["GET"] and c._read(alias)["id"] == row["id"]


@pytest.mark.parametrize("response_status,expected", [(None, "was retained"), (404, "Nothing was resubmitted")])
def test_restore_not_found_or_unavailable_does_not_post(tmp_path, response_status, expected):
    c = client(tmp_path)
    alias, row = compile_intent(c)
    calls = []

    def read(method, path):
        calls.append((method, path))
        raise MediaClientError("unavailable", response_status)

    c._request = read
    with pytest.raises(MediaClientError, match=expected):
        c.run(alias, observe_only=True, pause=lambda _: None)
    assert calls and set(calls) == {("GET", "/requests/" + row["id"])}
    assert c._read(alias)["job_id"] is None


def test_legacy_journal_has_no_safe_restore_revision(tmp_path):
    c = client(tmp_path)
    c._reserve(owned_request_id(), "compilation", {"notebook_id": BOARD, "latex_code": "old"})
    assert c.latex_recovery(BOARD, SCOPE) == (None, None)


def test_latex_worker_restores_tex_and_pdf_without_leaving_actor_scope(tmp_path, monkeypatch):
    from app.workers.latex_recovery import LatexRecoveryWorker
    from app.workers import latex_recovery
    c = client(tmp_path)
    alias = owned_request_id()
    c._reserve(alias, "latex", {"notebook_id": BOARD, "canvas_revision": 9}, restore_scope=SCOPE)
    source = r"\section{Restored}"

    def resume(key, **kwargs):
        assert key == alias and kwargs["context"] == (BOARD,) and kwargs["observe_only"]
        return {"tex": source.encode(), "pdf": b"fixture"}

    monkeypatch.setattr(c, "run", resume)
    monkeypatch.setattr(latex_recovery, "MediaClient", lambda actor: c if actor == "synthetic" else None)
    monkeypatch.setenv("KESTREL_MEDIA_TRANSPORT", "local-api")
    worker = LatexRecoveryWorker("synthetic", BOARD, SCOPE)
    received = []
    worker.recovered.connect(lambda *args: received.append(args))
    worker.run()
    recovered_source, path, error = received[0]
    assert recovered_source == source and not error
    from pathlib import Path
    assert Path(path).read_bytes() == b"fixture"
    assert Path(path).is_relative_to(tmp_path / "media-desktop-playback")

    def stale(key, **kwargs):
        c.save_latex_draft(BOARD, "new source")
        return resume(key, **kwargs)

    received.clear()
    monkeypatch.setattr(c, "run", stale)
    worker.run()
    assert received == []



def test_export_stages_pdf_and_refuses_to_overwrite_after_user_edit(monkeypatch, tmp_path):
    from threading import Event
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication
    from app.ui.widgets.latex_editor_widget import LatexEditorWidget
    from app.workers import media_client

    monkeypatch.setenv("KESTREL_MEDIA_TRANSPORT", "local-api")
    app = QApplication.instance() or QApplication([])
    edited = Event()

    class FixtureClient:
        def __init__(self, actor):
            assert actor == "synthetic"

        def run(self, *_args, **_options):
            assert edited.wait(5)
            return {"pdf": b"completed before stale context was noticed"}

        write_output = staticmethod(MediaClient.write_output)

    monkeypatch.setattr(media_client, "MediaClient", FixtureClient)
    editor = LatexEditorWidget()
    editor.media_context = lambda: ("synthetic", {"notebook_id": BOARD})
    editor.set_latex_code("old draft")
    destination = tmp_path / "user-export.pdf"
    destination.write_bytes(b"existing user export")

    def change_editor():
        editor.editor.setPlainText("newer draft")
        edited.set()

    QTimer.singleShot(0, change_editor)
    assert editor._compile_for_export("old draft", str(destination)) is None
    assert destination.read_bytes() == b"existing user export"
    assert editor.get_latex_code() == "newer draft"
    editor.close()
    app.processEvents()

def test_cancel_only_posts_for_the_verified_original_job(tmp_path):
    c = client(tmp_path)
    alias, row = compile_intent(c)
    calls = []

    def request(method, path, *args, **kwargs):
        calls.append((method, path))
        if method == "POST":
            assert args == ("{}",)
        return status(row, "RUNNING" if method == "GET" else "CANCEL_REQUESTED")

    c._request = request
    with pytest.raises(MediaClientError, match="does not belong"):
        c.cancel(alias, ("foreign-board",))
    assert not calls
    assert c.cancel(alias, (BOARD,)) == "CANCEL_REQUESTED"
    assert calls == [("GET", "/requests/" + row["id"]), ("POST", "/jobs/" + "a" * 32 + "/cancel")]
    assert c._read(alias)["job_id"] == "a" * 32


def test_cancel_never_creates_job_when_submission_is_unconfirmed(tmp_path):
    c = client(tmp_path)
    alias, row = compile_intent(c)
    calls = []

    def request(method, path, *args, **kwargs):
        calls.append((method, path))
        raise MediaClientError("No record", 404)

    c._request = request
    with pytest.raises(MediaClientError, match="No record"):
        c.cancel(alias, (BOARD,))
    assert calls == [("GET", "/requests/" + row["id"])]
    assert c._read(alias)["job_id"] is None

def test_owned_edit_invalidates_an_already_displayed_preview(tmp_path, monkeypatch):
    from pypdf import PdfWriter
    from PyQt6.QtWidgets import QApplication
    from app.ui.widgets.latex_editor_widget import LatexEditorWidget

    monkeypatch.setenv("KESTREL_MEDIA_TRANSPORT", "local-api")
    qt = QApplication.instance() or QApplication([])
    pdf = tmp_path / 'shown.pdf'
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.write(str(pdf))
    editor = LatexEditorWidget()
    editor.set_latex_code("original")
    assert editor.load_pdf(str(pdf)) and editor.pdf_stack.currentIndex() == 1
    events = []
    editor.preview_invalidated.connect(lambda: events.append(True))
    editor.editor.setPlainText("different draft")
    assert not editor.pdf_file_path and editor.pdf_stack.currentIndex() == 0 and events == [True]
    assert "Recompile" in editor.lbl_ph_text.text()
    editor.close()
