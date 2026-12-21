from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from backend.application.media_jobs import MediaJobError, MediaJobs
from backend.infrastructure.persistence.database import Notebook, Subject, User


@pytest.fixture
def sessions(tmp_path):
    url = "sqlite:///" + (tmp_path / "media.db").as_posix()
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "c4d5e6f7a8b9")
    engine = create_engine(url)
    factory = sessionmaker(bind=engine)
    try:
        with factory.begin() as db:
            db.add_all([User(id="a", username="actor a"), User(id="b", username="actor b")])
            db.flush()
            # Seed the historical schema without the current ORM's archive column.
            db.execute(text("INSERT INTO subjects (id, user_id, name) VALUES ('sa','a','a'), ('sb','b','b')"))
            db.add(Notebook(id="board", subject_id="sa"))
        assert not inspect(engine).has_table("media_jobs")
        command.upgrade(config, "head")
        yield factory
    finally:
        engine.dispose()


def test_identity_ownership_and_restart(sessions):
    first = MediaJobs(sessions, "a")
    payload = {"notebook_id": "board", "subject_id": "sa"}
    job, new = first.submit("request", "video", "local", payload)
    assert new
    second = MediaJobs(sessions, "a")
    assert second.submit("request", "video", "local", dict(reversed(list(payload.items())))) == (job, False)
    assert second.by_request("request").state == "QUEUED"
    with pytest.raises(MediaJobError, match="intent_conflict"):
        second.submit("request", "video", "local", {**payload, "prompt": "different"})
    foreign = MediaJobs(sessions, "b")
    for operation in (foreign.get, foreign.cancel, foreign.acknowledge):
        with pytest.raises(MediaJobError, match="not_found"):
            operation(job)
    with pytest.raises(MediaJobError, match="not_found"):
        foreign.submit("request", "video", "local", payload)
    assert foreign.submit("request", "video", "local", {})[0] != job


def test_duplicate_submit_and_claim_race(sessions):
    def race(fn):
        barrier = Barrier(2)

        def operation():
            barrier.wait(timeout=5)
            return fn(MediaJobs(sessions, "a"))

        with ThreadPoolExecutor(2) as pool:
            return [future.result(timeout=10) for future in [pool.submit(operation), pool.submit(operation)]]

    results = race(lambda store: store.submit("request", "video", "local", {}))
    assert results[0][0] == results[1][0]
    assert sorted(result[1] for result in results) == [False, True]
    claims = race(lambda store: store.claim("local", ["video"]))
    assert sum(claim is not None for claim in claims) == 1
    job, claim = next(claim for claim in claims if claim)
    store = MediaJobs(sessions, "a")
    assert store.start(job, claim)
    assert not store.start(job, claim)
    assert not store.finish(job, "wrong", "FAILED", error="executor_failed")
    assert store.finish(job, claim, "SUCCEEDED", result={"artifacts": ["verified-fixture"]})
    assert store.get(job).state == "SUCCEEDED"
    assert not store.finish(job, claim, "FAILED", error="executor_failed")



@pytest.mark.parametrize("started", [False, True])
def test_recovery_fences_late_completion(sessions, started):
    store = MediaJobs(sessions, "a")
    job, _ = store.submit("request", "video", "local", {})
    assert store.claim("local", ["video"])[0] == job
    claim = store.get(job).claim
    if started:
        assert store.start(job, claim)
    restart = MediaJobs(sessions, "a")
    assert restart.recover_exclusive("local") == 1
    assert restart.get(job).state == "UNCERTAIN"
    assert restart.claim("local", ["video"]) is None
    assert restart.acknowledge(job) == restart.acknowledge(job) == "ACKNOWLEDGED"
    assert not store.finish(job, claim, "FAILED", error="executor_failed")
    assert restart.submit("request", "video", "local", {}) == (job, False)


@pytest.mark.parametrize("phase", ["QUEUED", "CLAIMED", "RUNNING"])
def test_cancel_semantics(sessions, phase):
    store = MediaJobs(sessions, "a")
    job, _ = store.submit("request", "video", "local", {})
    with pytest.raises(MediaJobError, match="illegal_state"):
        store.acknowledge(job)
    if phase != "QUEUED":
        _, claim = store.claim("local", ["video"])
    if phase == "RUNNING":
        assert store.start(job, claim)
        assert not store.finish(job, claim, "CANCELLED")
        assert store.cancel(job) == "CANCEL_REQUESTED"
        assert store.finish(job, claim, "CANCELLED")
    else:
        assert store.cancel(job) == "CANCELLED"
    assert store.cancel(job) == "CANCELLED"
    assert store.claim("local", ["video"]) is None



def test_process_worker_lock_and_crash_recovery(sessions, tmp_path):
    import subprocess
    import sys

    from backend.application.media_worker import exclusive_worker

    job, _ = MediaJobs(sessions, "a").submit("request", "lesson", "local", {})
    path = tmp_path / "worker.lock"
    source = """
import os, sys
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.application.media_jobs import MediaJobs
from backend.application.media_worker import exclusive_worker, WorkerBusy
try:
    with exclusive_worker(sys.argv[2]):
        jobs = MediaJobs(sessionmaker(bind=create_engine(sys.argv[1])), 'a')
        job, claim = jobs.claim('local', ['lesson'])
        assert jobs.start(job, claim)
        os._exit(23)
except WorkerBusy:
    raise SystemExit(19)
"""
    args = [sys.executable, "-c", source, str(sessions.kw["bind"].url), str(path)]
    with exclusive_worker(path):
        assert subprocess.run(args, timeout=10, check=False).returncode == 19
    assert subprocess.run(args, timeout=10, check=False).returncode == 23
    restart = MediaJobs(sessions, "a")
    assert restart.get(job).state == "RUNNING"
    with exclusive_worker(path):
        assert restart.recover_exclusive("local") == 1
    assert restart.get(job).state == "UNCERTAIN"


def _pdf():
    from io import BytesIO
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(width=50, height=50)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_owned_transport_lost_response_completed_artifacts_and_boundaries(sessions, tmp_path):
    from threading import Event

    from fastapi.testclient import TestClient
    from backend.api.local_media import compose_media_app

    called, release = Event(), Event()

    def execute(kind, payload, stage, cancelled):
        assert kind == "compilation"
        assert payload["latex_code"] == "synthetic"
        assert stage.is_dir()
        called.set()
        assert release.wait(5)
        return {"pdf": _pdf()}

    def app(actor, executors=None):
        return compose_media_app(sessions, actor, tmp_path, tmp_path / "worker.lock", executors)

    body = {"request_id": "stable", "kind": "compilation", "payload": {"latex_code": "synthetic"}}
    base = "/api/v1/media"
    with TestClient(app("a", {"compilation": execute}), base_url="http://localhost") as client:
        try:
            first = client.post(base + "/jobs", json=body)
            assert first.status_code == 202, first.text
            job = first.json()["job_id"]
            assert called.wait(5)
            recovered = client.get(base + "/requests/stable")
            assert recovered.json()["job_id"] == job
            assert recovered.json()["state"] == "RUNNING"
            assert client.post(base + "/jobs", json=body).status_code == 200
            assert client.get(base + "/requests/stable", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
            assert client.post(base + "/jobs", json={**body, "target": "cloud"}).status_code == 422
        finally:
            release.set()
    with TestClient(app("a"), base_url="http://localhost") as client:
        status = client.get(base + "/jobs/" + job).json()
        assert status["state"] == "SUCCEEDED"
        artifact = status["artifacts"][0]
        path = base + f"/jobs/{job}/artifacts/{artifact['id']}"
        assert client.get(path).content == _pdf()
        assert client.head(path).headers["content-length"] == str(len(_pdf()))
        part = client.get(path, headers={"Range": "bytes=0-3"})
        assert part.status_code == 206 and part.content == b"%PDF"
        assert client.get(path, headers={"Range": "bytes=999999999-"}).status_code == 416
        with TestClient(app("b"), base_url="http://localhost") as foreign:
            assert foreign.get(path).status_code == 404
            assert foreign.get(base + "/jobs/" + job).status_code == 404
            assert foreign.get(base + "/requests/stable").status_code == 404
        claim = MediaJobs(sessions, "a").get(job).claim
        published = tmp_path / "media-job-artifacts" / job / claim / artifact["id"]
        published.write_bytes(b"changed")
        assert client.get(path).status_code == 410
        published.unlink()
        assert client.get(path).status_code == 410
        assert client.post(base + "/jobs", json=body).status_code == 200
        assert client.post(base + "/jobs", json={**body, "request_id": "new"}).status_code == 503



@pytest.mark.parametrize(("outcome", "state", "code"), [
    ("failed", "FAILED", "executor_failed"),
    ("timeout", "UNCERTAIN", "execution_unconfirmed"),
    ("partial", "FAILED", "artifact_invalid"),
    ("invalid", "FAILED", "artifact_invalid"),
    ("cancelled", "CANCELLED", None),
])
def test_worker_preserves_partial_outputs_and_redacts(sessions, tmp_path, outcome, state, code):
    from threading import Event

    from backend.application.media_artifacts import MediaArtifacts
    from backend.application.media_worker import ConfirmedCancellation, ExecutionFailed, Worker

    jobs = MediaJobs(sessions, "a")
    job, _ = jobs.submit("request", "compilation", "local", {})

    def execute(kind, payload, stage, cancelled):
        (stage / "partial").write_text("synthetic retained state")
        if outcome == "failed":
            raise ExecutionFailed("private diagnostics")
        if outcome == "timeout":
            raise TimeoutError("private diagnostics")
        if outcome == "cancelled":
            assert jobs.cancel(job) == "CANCEL_REQUESTED"
            assert cancelled()
            raise ConfirmedCancellation
        return {} if outcome == "partial" else {"pdf": b"fake PDF"}

    Worker(jobs, MediaArtifacts(tmp_path), "local", {"compilation": execute},
           tmp_path / "worker.lock").serve(Event(), once=True)
    row = jobs.get(job)
    assert row.state == state and row.error_code == code
    assert row.result is None
    assert (tmp_path / "media-job-artifacts" / job / row.claim / "staging" / "partial").is_file()


def test_invalid_input_and_stateless_isolation(sessions, tmp_path):
    from fastapi.testclient import TestClient
    from backend.api.v1 import create_app
    from backend.api.local_media import compose_media_app
    from shared.contracts.owned_media import MAX_BODY

    path = "/api/v1/media/jobs"
    app = compose_media_app(sessions, "a", tmp_path, tmp_path / "worker.lock")
    with TestClient(create_app(), base_url="http://127.0.0.1") as default:
        assert default.get("/api/v1/media/capabilities").status_code == 404
    with TestClient(app, base_url="http://127.0.0.1") as client:
        def submit(kind, payload):
            return client.post(path, json={"request_id": "request", "kind": kind, "payload": payload})
        assert submit("lesson", {"pdf_path": "C:/private.pdf"}).json() == {"detail": "invalid_media_input"}
        assert submit("lesson", {"source_pdf_b64": "bad"}).status_code == 422
        assert submit("lesson", {"output_type": "executable"}).status_code == 422
        assert submit("lesson", {"subject_id": "sb"}).status_code == 404
        assert submit("compilation", {"latex_code": "hello", "output_path": "../outside.pdf"}).status_code == 422
        assert client.post(path, content=b"x" * (MAX_BODY + 1),
                           headers={"Content-Type": "application/json"}).status_code == 413
        assert client.post(path, data={"request_id": "request"}).status_code == 415
        assert client.get("/api/v1/media/capabilities", headers={"Host": "remote.example"}).status_code == 400


def test_canonical_adapters_translate_without_constructing_providers(tmp_path):
    import base64
    from backend.application.media_adapters import compilation_adapter, latex_adapter, lesson_adapter
    from backend.video_generation.models import JobStatus

    job_id = "b" * 32
    stage = tmp_path / job_id / "claim" / "staging"
    stage.mkdir(parents=True)
    fixture = _pdf()

    def fake_lesson(job):
        assert job.job_id == job_id and job.output_type == "notes"
        from pathlib import Path
        assert Path(job.pdf_path).read_bytes() == fixture
        assert job.board_selection.board_id == "board"
        job.status = JobStatus.DONE
        path = tmp_path / f"Notes_{job.job_id}.md"
        path.write_text("Synthetic Markdown")
        job.video_path = str(path)
        return job

    data = {"output_type": "notes", "source_pdf_b64": base64.b64encode(fixture).decode(),
            "selection_payload": {"board_id": "board"}}
    assert lesson_adapter(fake_lesson, tmp_path)("lesson", data, stage, lambda: False) == {
        "md": b"Synthetic Markdown",
    }

    def fake_latex(job):
        assert job.job_id == job_id and job.mode == "VIEWPORT_DOCUMENT"
        job.final_tex_code = "Synthetic TeX"
        job.status = JobStatus.DONE
        return job

    assert latex_adapter(fake_latex, tmp_path)(
        "latex", {"image_b64": "mock", "mode": "VIEWPORT_DOCUMENT"}, stage, lambda: False,
    ) == {"tex": b"Synthetic TeX"}

    def fake_compile(source, output):
        assert source.read_text() == "Synthetic TeX"
        output.write_bytes(fixture)

    assert compilation_adapter(fake_compile)("compilation", {"latex_code": "Synthetic TeX"}, stage,
                                             lambda: False) == {"pdf": fixture}



def test_lesson_artifact_formats_are_not_interchangeable(sessions, tmp_path):
    from threading import Event
    from backend.application.media_artifacts import MediaArtifacts
    from backend.application.media_worker import Worker

    def box(kind, data):
        return (len(data) + 8).to_bytes(4, "big") + kind + data

    # A structural transport fixture, intentionally not a playable video.
    container = box(b"ftyp", b"isom") + box(b"moov", b"fixture") + box(b"mdat", b"bytes")
    store, artifacts = MediaJobs(sessions, "a"), MediaArtifacts(tmp_path)
    fixtures = {
        "video": ("mp4", container),
        "notes": ("md", b"# Synthetic notes"),
        "corrupt": ("mp4", container[:-1]),
        "wrong-type": ("md", b"not a video"),
    }
    for case, (kind, data) in fixtures.items():
        output = "notes" if case == "notes" else "video"
        job_id, _ = store.submit(case, "lesson", "local", {"output_type": output, "fixture": case})
        configured = Worker(store, artifacts, "local", {"lesson": lambda *_: {kind: data}},
                            tmp_path / "lock")
        configured.serve(Event(), once=True)
        job = store.get(job_id)
        if case in {"video", "notes"}:
            import json
            artifact_id = next(iter(json.loads(job.result)))
            assert artifacts.read(job, artifact_id)[0] == data
        else:
            assert job.state == "FAILED" and job.error_code == "artifact_invalid"
