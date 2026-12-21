"""Real loopback transport, real stored PDF bytes, no real media generation."""
from io import BytesIO
import os
from pathlib import Path
import socket
import sys
import sysconfig
import tempfile
from threading import Thread
import time

sys.path.insert(0, str(Path.cwd()))
for key in list(os.environ):
    if key.upper() not in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP"}:
        del os.environ[key]
os.environ["PYTHON_DOTENV_DISABLED"] = "1"


def main(root):
    os.environ["KESTREL_DATA_ROOT"] = str(root)
    url = "sqlite:///" + (root / "kestrel.db").as_posix()
    os.environ["KESTREL_DATABASE_URL"] = url
    from alembic import command
    from alembic.config import Config
    from pypdf import PdfWriter
    import uvicorn

    from app.workers.media_client import MediaClient, owned_request_id
    from backend.api.local_media import compose_media_app
    from backend.infrastructure.persistence.database import User, get_engine, get_session_factory

    engine, sessions = get_engine(), get_session_factory()
    try:
        cfg = Config("alembic.ini")
        cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
        command.upgrade(cfg, "head")
        actor = "synthetic-media"
        with sessions.begin() as db:
            db.add(User(id=actor, username=actor))
        fixture = BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=80, height=60)
        writer.write(fixture)

        def compile_fixture(kind, payload, staging, cancelled):
            assert kind == "compilation" and payload["latex_code"] == "synthetic only"
            assert staging.is_relative_to(root) and not cancelled()
            return {"pdf": fixture.getvalue()}

        app = compose_media_app(sessions, actor, root, root / "worker.lock", {"compilation": compile_fixture})
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(12)
            address = listener.getsockname()
            real_connect, real_connect_ex = socket.socket.connect, socket.socket.connect_ex
            stdlib = (Path(sysconfig.get_path("stdlib")) / "socket.py").resolve()

            def guarded(sock, target):
                if target == address:
                    return real_connect(sock, target)
                frame = sys._getframe(1)
                if (frame.f_code.co_name == "_fallback_socketpair"
                        and Path(frame.f_code.co_filename).resolve() == stdlib
                        and isinstance(target, tuple) and target[0] in {"127.0.0.1", "::1"}):
                    return real_connect(sock, target)
                raise AssertionError("Unexpected network connection in synthetic loopback smoke")

            def deny(*_):
                raise AssertionError("Unexpected alternate network connection")

            socket.socket.connect, socket.socket.connect_ex = guarded, deny
            server = uvicorn.Server(uvicorn.Config(app, host=address[0], port=address[1], proxy_headers=False,
                                                   log_level="warning"))
            thread = Thread(target=lambda: server.run(sockets=[listener]), daemon=True)
            thread.start()
            try:
                for _ in range(100):
                    if server.started:
                        break
                    time.sleep(.03)
                assert server.started
                settings = {"KESTREL_DATA_ROOT": str(root), "KESTREL_API_ACTOR_ID": actor,
                            "KESTREL_MEDIA_API_PORT": str(address[1])}
                alias = owned_request_id()
                first = MediaClient(actor, settings)
                result = first.run(alias, "compilation", {"latex_code": "synthetic only"}, pause=time.sleep)
                assert result["pdf"] == fixture.getvalue()
                resumed = MediaClient(actor, settings)
                assert resumed.run(alias, pause=time.sleep) == result
                assert first._read(alias)["job_id"] == resumed._read(alias)["job_id"]
                assert not any(name in sys.modules for name in ("backend.local_server", "backend.modal_app",
                                                                "shared.ai_client", "backend.video_generation.graph"))
                print("Owned media loopback smoke passed: disposable schema, injected compiler, verified PDF, same-job reconnect.")
            finally:
                server.should_exit = True
                thread.join(10)
                socket.socket.connect, socket.socket.connect_ex = real_connect, real_connect_ex
    finally:
        engine.dispose()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="kestrel-media-smoke-") as path:
        main(Path(path))
