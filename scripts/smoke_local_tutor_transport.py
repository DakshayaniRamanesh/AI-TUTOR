"""Synthetic desktop tutor transport smoke through migrated SQLite and real Uvicorn."""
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
    from backend.api.local_tutor import create_local_tutor_app
    from backend.infrastructure.persistence.database import User, Subject, Notebook, get_engine, get_session_factory
    from backend.infrastructure.persistence import api_state, learning
    from backend.infrastructure.persistence.repositories import MemoryRepository
    from app.workers.local_tutor_transport import LocalTutorTransport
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
        repo = MemoryRepository(session_factory)
        session_id = repo.start_learning_session("smoke-board", "smoke-actor", "smoke-subject")
        attempt_id = repo.start_problem_attempt(session_id)
        app = create_local_tutor_app()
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
                settings = {**os.environ, "KESTREL_TUTOR_API_PORT": str(port)}
                request = ContextRequest(
                    request_id="smoke-check", user_id="smoke-actor", subject_id="smoke-subject",
                    notebook_id="smoke-board", session_id=session_id, attempt_id=attempt_id,
                    canvas_revision=0, tutor_mode="CHECK_STEP", user_query="2x=4",
                )
                response = LocalTutorTransport(settings).process_request(request)
                assert response.request_id == request.request_id and response.verdict.value == "UNKNOWN"
                with session_factory() as db:
                    assert db.query(learning.ReasoningStep).count() == 1
                assert not list(Path(data).glob("desktop-tutor-pending-*.json"))
                for mode in ("ASK", "EXPLAIN"):
                    guidance = request.model_copy(update={
                        "request_id": "smoke-" + mode.lower(),
                        "tutor_mode": mode,
                    })
                    answer = LocalTutorTransport(settings).process_request(guidance)
                    assert answer.request_id == guidance.request_id
                    assert answer.tutor_mode.value == mode and answer.source_mode == "OFFLINE_LOCAL"
                    assert answer.verdict is None and answer.spoken_text
                with session_factory() as db:
                    assert db.query(learning.ReasoningStep).count() == 1
                assert not list(Path(data).glob("desktop-tutor-pending-*.json"))
                print("Loopback Uvicorn Check Step, Ask and Explain passed; only Check Step wrote reasoning.")
            finally:
                server.should_exit = True
                thread.join(8)
                assert not thread.is_alive()
    finally:
        engine.dispose()
        # sqlite3 context managers finish transactions; collect any released
        # lexical-reader handles before Windows removes the disposable DB.
        gc.collect()
