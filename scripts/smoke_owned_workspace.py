"""Synthetic owned workspace transport smoke through migrated SQLite and real Uvicorn."""
import gc
import os
from pathlib import Path
import socket
import threading
import time
import tempfile
import sys
import sysconfig

sys.path.insert(0, str(Path.cwd()))
for key in list(os.environ):
    if key.upper() not in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP"}:
        del os.environ[key]
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["KESTREL_API_ACTOR_ID"] = "smoke-actor"
with tempfile.TemporaryDirectory(prefix="kestrel-loopback-smoke-") as data:
    os.environ["KESTREL_DATA_ROOT"] = data
    from backend.api.local_workspace import create_local_workspace_app
    from backend.infrastructure.persistence.database import ConceptNode, Material, SubjectChunk, User, Subject, Notebook, get_engine, get_session_factory
    from backend.infrastructure.persistence import api_state, learning
    from backend.infrastructure.persistence.repositories import MemoryRepository
    from app.workers.workspace_client import WorkspaceClient
    from pypdf import PdfWriter
    from shared.contracts.context import ContextRequest
    import uvicorn
    engine = get_engine()
    try:
        from alembic import command
        from alembic.config import Config
        config = Config("alembic.ini")
        config.set_main_option("sqlalchemy.url", "sqlite:///" + (Path(data) / "kestrel.db").as_posix())
        command.upgrade(config, "head")
        session_factory = get_session_factory()
        with session_factory() as db:
            db.add_all([
                User(id="smoke-actor", username="synthetic-smoke"),
                Subject(id="smoke-subject", name="Synthetic math", user_id="smoke-actor"),
                Notebook(id="smoke-board", name="Synthetic board", subject_id="smoke-subject"),
            ])
            db.commit()
        with session_factory.begin() as db:
            db.add(Material(id="indexed-synthetic", subject_id="smoke-subject", filename="Index fixture.pdf",
                            file_path="synthetic-only-not-opened", ingestion_status="READY", chunk_count=1))
            db.flush()
            db.add(SubjectChunk(id="indexed-chunk", subject_id="smoke-subject", material_id="indexed-synthetic",
                                chunk_index=0, text="The synthetic sensor measures current.",
                                document_title="Index fixture", page_number=3))
        with session_factory.begin() as db:
            db.add(ConceptNode(id="smoke-concept", subject_id="smoke-subject", canonical_key="test",
                               display_name="Synthetic concept", node_type="CONCEPT"))
        repo = MemoryRepository(session_factory)
        session_id = repo.start_learning_session("smoke-board", "smoke-actor", "smoke-subject")
        attempt_id = repo.start_problem_attempt(session_id)
        step_id = repo.append_reasoning_step(attempt_id, recognized_text="2x=4")
        repo.update_step_validation(step_id, "UNKNOWN", "Synthetic first step")
        app = create_local_workspace_app()
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(20)
            port = listener.getsockname()[1]
            real_connect = socket.socket.connect
            stdlib_socket = (Path(sysconfig.get_path("stdlib")) / "socket.py").resolve()

            def guarded_connect(sock, address):
                frame = sys._getframe(1)
                if address == ("127.0.0.1", port):
                    return real_connect(sock, address)
                if (frame.f_code.co_name == "_fallback_socketpair"
                        and Path(frame.f_code.co_filename).resolve() == stdlib_socket
                        and address[0] in {"127.0.0.1", "::1"}):
                    return real_connect(sock, address)
                raise AssertionError("Test connection is outside the synthetic loopback server")

            def deny_connect_ex(*args):
                raise AssertionError("Unexpected alternate network connection in the smoke test")

            socket.socket.connect = guarded_connect
            socket.socket.connect_ex = deny_connect_ex
            server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, proxy_headers=False, log_level="warning"))
            thread = threading.Thread(target=lambda: server.run(sockets=[listener]), daemon=True)
            thread.start()
            try:
                for _ in range(80):
                    if server.started:
                        break
                    time.sleep(0.05)
                assert server.started
                settings = {**os.environ, "KESTREL_WORKSPACE_API_PORT": str(port)}
                client = WorkspaceClient("smoke-actor", settings)
                assert [row.id for row in client.subjects()] == ["smoke-subject"]
                subject = client.create_subject("Synthetic uploaded resources")
                paper = Path(data) / "synthetic.pdf"
                writer = PdfWriter()
                writer.add_blank_page(width=50, height=50)
                writer.write(str(paper))
                resource = client.upload(subject["id"], paper)
                assert resource["ingestion_status"] == "STORED"
                assert client.resources(subject["id"])[0].id == resource["id"]
                assert client.resource_content(subject["id"], resource["id"]) == paper.read_bytes()
                client.delete_resource(subject["id"], resource["id"])
                assert client.resources(subject["id"]) == []
                results = client._request("POST", "subjects/smoke-subject/search", {"query": "sensor"})
                assert results["items"][0]["chunk_id"] == "indexed-chunk"
                assert results["items"][0]["page_number"] == 3
                assert client.subject_graph(subject["id"]).nodes == []
                assert {node.subject_id for node in client.global_graph().nodes} == {"smoke-subject", subject["id"]}
                client.save_layout("smoke-subject", "smoke-concept", 80, 90)
                assert client.subject_graph("smoke-subject").layout["smoke-concept"].x == 80
                history_path = f"notebooks/smoke-board/learning-sessions/{session_id}/attempts/{attempt_id}/steps"
                history = client._request("GET", history_path)
                assert history["items"][0]["id"] == step_id and history["items"][0]["validation_verdict"] == "UNKNOWN"
                events = client._request("GET", history_path + f"/{step_id}/validations")
                assert events["items"][0]["verdict"] == "UNKNOWN"
                print("Real loopback subjects, resources, lexical search, graph, and learning history passed.")
            finally:
                server.should_exit = True
                thread.join(8)
                assert not thread.is_alive()
    finally:
        engine.dispose()
        # sqlite3 context managers finish transactions; collect any released
        # lexical-reader handles before Windows removes the disposable DB.
        gc.collect()
