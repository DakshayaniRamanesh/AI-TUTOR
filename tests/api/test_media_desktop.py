import base64
import hashlib
import json

import pytest

from app.workers.media_client import MediaClient, MediaClientError, owned_request_id
from shared.contracts.video import VideoGenerationRequest


def client(tmp_path):
    return MediaClient("actor", {"KESTREL_DATA_ROOT": str(tmp_path), "KESTREL_API_ACTOR_ID": "actor"})


def accepted(envelope, state="QUEUED"):
    return {**envelope, "job_id": "a" * 32, "notebook_id": envelope["payload"].get("notebook_id"),
            "state": state}


def test_lost_ack_reconnect_without_second_post(tmp_path):
    first = client(tmp_path)
    alias = owned_request_id()
    calls = []
    seen = {}
    fixture = b"synthetic artifact"
    terminal = None

    def request(method, path, body=None, **kwargs):
        calls.append((method, path))
        if method == "POST":
            seen.update(json.loads(body))
            raise MediaClientError("response lost")
        if path.startswith("/requests/") and not seen:
            raise MediaClientError("not found", 404)
        if "/artifacts/" in path:
            return fixture
        return terminal if terminal else accepted(seen)

    first._request = request
    # Stop after losing the response, as a desktop close would.
    assert first.run(alias, "lesson", {"notebook_id": "board"},
                     stopped=lambda: bool(seen), pause=lambda _: None) is None
    terminal = {**accepted(seen, "SUCCEEDED"),
                "artifacts": [{"type": "mp4", "id": "b" * 32, "size": len(fixture),
                               "sha256": hashlib.sha256(fixture).hexdigest()}]}
    second = client(tmp_path)
    second._request = request
    assert second.run(alias, context=("board",), pause=lambda _: None) == {"mp4": fixture}
    assert [entry for entry in calls if entry[0] == "POST"] == [("POST", "/jobs")]
    before = len(calls)
    with pytest.raises(MediaClientError, match="does not belong"):
        second.run(alias, context=("other",), pause=lambda _: None)
    assert len(calls) == before


def test_unavailable_reuses_journal_identity_and_refuses_mismatch(tmp_path):
    first = client(tmp_path)
    alias = owned_request_id()

    def offline(*_args, **_kwargs):
        raise MediaClientError("offline")

    first._request = offline
    payload = {"notebook_id": "board"}
    with pytest.raises(MediaClientError, match="was retained"):
        first.run(alias, "lesson", payload, pause=lambda _: None)
    prior = first._read(alias)
    assert prior["job_id"] is None
    reconnect = client(tmp_path)
    new_alias = owned_request_id()
    assert reconnect._reserve(new_alias, "lesson", payload)["id"] == prior["id"]
    reconnect._request = lambda *_args: {**accepted(json.loads(prior["envelope"])), "notebook_id": "wrong"}
    with pytest.raises(MediaClientError, match="mismatched"):
        reconnect.run(new_alias, pause=lambda _: None)


def test_video_worker_routing_and_existing_signals(monkeypatch, tmp_path):
    from app.services.tutoring import video_gen_client as video
    from app.workers import media_client

    monkeypatch.setenv("KESTREL_MEDIA_TRANSPORT", "local-api")
    source = tmp_path / "fixture.pdf"
    source.write_bytes(b"synthetic portable PDF bytes")
    seen = []

    class Fake:
        def __init__(self, actor):
            assert actor == "actor"

        def run(self, alias, kind, payload, **kwargs):
            assert alias.startswith("media_") and kind == "lesson" and "pdf_path" not in payload
            assert base64.b64decode(payload["source_pdf_b64"]) == source.read_bytes()
            assert kwargs["context"] == ("board",)
            seen.append(payload)
            kwargs["progress"]("Queued", 10)
            return {"mp4": b"synthetic"}

        def save_playback(self, alias, data):
            assert data == b"synthetic"
            return str(tmp_path / f"{alias}.mp4")

    monkeypatch.setattr(media_client, "MediaClient", Fake)
    request = VideoGenerationRequest(request_id="legacy", explanation_goal="fixture",
                                     pdf_path=str(source), notebook_id="board")
    key = video.request_video_generation(request)
    worker = video.ManimVideoPollWorker(key, "fixture", actor="actor", context=("board",))
    received = []
    worker.video_ready.connect(lambda *args: received.append(args))
    monkeypatch.setattr(video, "_submit_video_request", lambda *_: pytest.fail("legacy submission"))
    worker.run()
    assert seen and received == [(key, str(tmp_path / f"{key}.mp4"))]

    monkeypatch.delenv("KESTREL_MEDIA_TRANSPORT")
    assert video.request_video_generation(request) == "legacy"
    video._PENDING_JOBS.pop("legacy")
    worker.run()  # Old owned ID cannot flow into direct transport when switched off.



def test_latex_worker_preserves_existing_tex_and_pdf_signals(monkeypatch):
    from shared.contracts.latex import LatexGenerationMode, LatexGenerationRequest, LatexSourceAnchor
    from app.services.reasoning import latex_client
    from app.workers import media_client

    monkeypatch.setenv("KESTREL_MEDIA_TRANSPORT", "local-api")

    class Fake:
        def __init__(self, actor):
            assert actor == "actor"

        def run(self, key, kind, payload, **kwargs):
            assert kind == "latex" and key == "media_latex"
            assert payload["canvas_revision"] == 7
            kwargs["progress"]("Queued", 10)
            return {"tex": b"synthetic TeX", "pdf": b"synthetic PDF"}

    monkeypatch.setattr(media_client, "MediaClient", Fake)
    monkeypatch.setattr(latex_client, "request_latex_generation", lambda *_: pytest.fail("legacy path"))
    data = LatexGenerationRequest(request_id="media_latex", mode=LatexGenerationMode.SELECTION_EXACT,
                                  anchor=LatexSourceAnchor(), canvas_revision=7, image_b64="unused")
    worker = latex_client.LatexPollWorker(data, is_local_direct=None, media_actor="actor")
    received = []
    worker.latex_ready.connect(lambda *values: received.append(values))
    worker.pdf_ready.connect(lambda *values: received.append(values))
    worker.run()
    assert received == [("media_latex", "synthetic TeX"),
                        ("media_latex", "", base64.b64encode(b"synthetic PDF").decode())]
    worker._release_owned()


def test_export_requests_compilation_off_the_gui_thread(monkeypatch, tmp_path):
    from PyQt6.QtCore import QThread
    from PyQt6.QtWidgets import QApplication
    from app.ui.widgets.latex_editor_widget import LatexEditorWidget
    from app.workers import media_client

    monkeypatch.setenv("KESTREL_MEDIA_TRANSPORT", "local-api")
    app = QApplication.instance() or QApplication([])
    gui = QThread.currentThread()
    calls = []

    class Fake:
        def __init__(self, actor):
            calls.append((actor, QThread.currentThread() != gui))

        def run(self, key, kind, payload, **kwargs):
            assert kind == "compilation"
            assert payload == {"latex_code": "synthetic", "notebook_id": "board"}
            return {"pdf": b"synthetic PDF"}

        write_output = staticmethod(MediaClient.write_output)

    monkeypatch.setattr(media_client, "MediaClient", Fake)
    editor = LatexEditorWidget()
    editor.media_context = lambda: ("actor", {"notebook_id": "board"})
    editor.set_latex_code("synthetic")
    destination = tmp_path / "synthetic.pdf"
    assert editor._compile_for_export("synthetic", str(destination)) == (True, str(destination))
    assert destination.read_bytes() == b"synthetic PDF"
    assert calls == [("actor", True)]
    editor.close()
    app.processEvents()
