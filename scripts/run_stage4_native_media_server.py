"""Loopback-only acceptance compiler for the fixed synthetic TeX fixture."""
import argparse
import os
from pathlib import Path
import shutil
import socket
import sys
import sysconfig
import tempfile
import time

from smoke_real_local_media import TEX, BAD_TEX, executable, run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("marker")
    parser.add_argument("port", type=int)
    parser.add_argument("tectonic")
    parser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    if (args.root != root or root.parent != Path(tempfile.gettempdir()).resolve()
            or not root.name.startswith("kestrel-media-native-")
            or not (root / "acceptance-marker").is_file()
            or (root / "acceptance-marker").read_text() != args.marker
            or not (root / "accept.db").is_file()
            or not 1024 <= args.port <= 65535):
        parser.error("Use a marked disposable native-media database.")
    tectonic = executable(args.tectonic)
    bundle = args.bundle.resolve(strict=True)
    if not bundle.is_file():
        parser.error("A reviewed local bundle ZIP is required.")

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    for key in tuple(os.environ):
        if key.upper() not in {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "TEMP", "TMP", "COMSPEC"}:
            del os.environ[key]
    os.environ["PATH"] = str(Path(os.environ["SYSTEMROOT"]) / "System32") if os.name == "nt" else os.defpath
    os.environ.update(PYTHON_DOTENV_DISABLED="1", KESTREL_DATA_ROOT=str(root),
                      KESTREL_DATABASE_URL="sqlite:///" + (root / "accept.db").as_posix())
    child = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "SYSTEMDRIVE") if key in os.environ}
    cache = root / "native-tex-cache"
    cache.mkdir(exist_ok=True)
    child.update(TEMP=str(root), TMP=str(root), TECTONIC_CACHE_DIR=str(cache), TECTONIC_UNTRUSTED_MODE="1")

    real = socket.socket.connect
    stdlib = (Path(sysconfig.get_path("stdlib")) / "socket.py").resolve()

    def guarded(sock, target):
        frame = sys._getframe(1)
        if (frame.f_code.co_name == "_fallback_socketpair" and Path(frame.f_code.co_filename).resolve() == stdlib
                and isinstance(target, tuple) and target[0] in {"127.0.0.1", "::1"}):
            return real(sock, target)
        raise RuntimeError("No outgoing Python connections allowed in this synthetic server.")

    socket.socket.connect = guarded
    from sqlalchemy import select
    import uvicorn
    from backend.api.local_media import compose_media_app
    from backend.application.media_worker import ConfirmedCancellation, ExecutionFailed
    from backend.infrastructure.persistence.database import User, get_session_factory

    sessions = get_session_factory()
    with sessions() as db:
        actor = db.scalar(select(User.id).where(User.username == "student_01"))
        if not actor:
            parser.error("Start the disposable owned desktop fixture first.")

    def fixed_compilation(kind, payload, stage, cancelled):
        code = (payload.get("latex_code") or "").strip()
        if kind != "compilation" or code not in {TEX.strip(), BAD_TEX.strip()}:
            raise ExecutionFailed
        print("fixture claimed, waiting at before-compiler gate", flush=True)
        deadline = time.monotonic() + 90
        while not (root / "release-compiler.marker").is_file():
            if cancelled():
                print("fixture cancelled before compiler", flush=True)
                raise ConfirmedCancellation
            if time.monotonic() > deadline:
                raise ExecutionFailed
            time.sleep(0.05)
        if cancelled():
            raise ConfirmedCancellation
        source = stage / "input.tex"
        source.write_text(code, encoding="utf-8")
        shutil.copyfile(bundle, stage / "bundle.zip")
        print("invoking real cached compiler on fixed fixture", flush=True)
        result = run([str(tectonic), "-X", "compile", "--only-cached", "--untrusted",
                      "--bundle", "bundle.zip", "--outdir", ".", source.name], stage, child)
        if result.returncode or not source.with_suffix(".pdf").is_file():
            raise ExecutionFailed
        return {"pdf": source.with_suffix(".pdf").read_bytes()}

    app = compose_media_app(sessions, actor, root, root / "accept.db.media.lock",
                            executors={"compilation": fixed_compilation})
    uvicorn.run(app, host="127.0.0.1", port=args.port, proxy_headers=False)


if __name__ == "__main__":
    main()
