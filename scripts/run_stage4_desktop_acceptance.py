"""Launch the actual Windows desktop entry point with disposable data and no provider connections.

This is a test launcher, not a sandbox for arbitrary input. Native system libraries
are not intercepted by Python. Only reviewed local Git commands are permitted as children.
"""
from pathlib import Path
from contextlib import nullcontext
import json
import os
import runpy
import shutil
import socket
import subprocess
import sys
import tempfile
import sysconfig


def _install_notebook_smoke(restart_root=None, *, reopen=False):
    """Exercise the real MainWindow in Qt's offscreen test platform."""
    import traceback
    from PyQt6 import QtCore, QtTest, QtWidgets

    class AcceptanceApplication(QtWidgets.QApplication):
        def exec(self):
            start = QtCore.QElapsedTimer()
            start.start()
            timer = QtCore.QTimer(self)
            timer.setInterval(100)

            def check():
                main = next((w for w in self.topLevelWidgets()
                             if w.windowTitle() == "Kestrel" and w.isVisible()
                             and hasattr(w, "home_view")), None)
                if main is None and start.elapsed() < 15000:
                    return
                timer.stop()
                try:
                    assert main is not None, "Kestrel did not expose its actual MainWindow"
                    from app.ui.items.sticky_note import StickyNote
                    title = "Synthetic Stage 4 notebook"
                    marker = "Acceptance: notebook survives reopening"
                    if reopen:
                        expected = json.loads((restart_root / "expected.json").read_text())
                        board_id, title = expected["id"], expected["title"]
                        assert main._current_notebook_id is None
                    else:
                        QtTest.QTest.mouseClick(main.home_view.btn_blank, QtCore.Qt.MouseButton.LeftButton)
                        assert main._current_notebook_id is None
                        main.scene.addItem(StickyNote(text=marker))
                        original = QtWidgets.QInputDialog.getText
                        QtWidgets.QInputDialog.getText = lambda *args, **kwargs: (title, True)
                        try:
                            main._on_toolbar_save()
                        finally:
                            QtWidgets.QInputDialog.getText = original
                        board_id = main._current_notebook_id
                        assert board_id and main.lbl_save_status.text() == "Saved"
                        title = "Renamed synthetic Stage 4 notebook"
                        main.title_edit.setFocus()
                        main.title_edit.setText(title)
                        main._on_toolbar_save()
                        assert main._current_notebook_id == board_id and main.lbl_save_status.text() == "Saved"
                        if restart_root is not None:
                            (restart_root / "expected.json").write_text(json.dumps({"id": board_id, "title": title}))
                        # Leave the saved scene before reopening through visible navigation.
                        main._on_canvas_back_clicked()
                        QtTest.QTest.mouseClick(main.home_view.btn_blank, QtCore.Qt.MouseButton.LeftButton)
                        assert main._current_notebook_id is None
                        assert not any(item.get("text") == marker for item in main.scene.to_dict_list())
                    QtTest.QTest.mouseClick(main._sidebar_btn_map["notebooks"], QtCore.Qt.MouseButton.LeftButton)
                    QtTest.QTest.mouseClick(main.subjects_list_view.btn_standalone, QtCore.Qt.MouseButton.LeftButton)
                    assert main.main_stack.currentWidget() is main.notebooks_panel
                    from app.ui.views.notebooks_panel import NotebookRowWidget
                    row = next(item for item in main.notebooks_panel.findChildren(NotebookRowWidget)
                               if item.notebook_id == board_id and item.isVisible())
                    QtTest.QTest.mouseClick(row.findChild(QtWidgets.QPushButton, "BtnOpen"),
                                            QtCore.Qt.MouseButton.LeftButton)
                    assert main._current_notebook_id == board_id
                    assert main.current_board.title == title
                    assert any(item.get("text") == marker for item in main.scene.to_dict_list())
                    if reopen:
                        print(f"Fresh desktop process reopened the same standalone notebook {board_id} and its saved note.",
                              flush=True)
                    else:
                        print("Qt notebook round trip passed: new canvas, real save, leave, visible standalone list, reopen.", flush=True)
                    title_edit = main.title_edit
                    toolbar = title_edit.parentWidget()
                    long_title = "Stage 4 Unicode title | " + "A" * 120 + " தமிழ் "
                    for width, height in ((1280, 800), (900, 600)):
                        main.resize(width, height)
                        self.processEvents()
                        for _ in range(2):
                            title_edit.setText(long_title)
                            self.processEvents()
                            assert title_edit.text() == long_title and title_edit.cursorPosition() == 0
                            controls = [toolbar.layout().itemAt(i).widget() for i in range(toolbar.layout().count())]
                            visible = [w for w in controls if w is not None and w.isVisible()]
                            clipped = [w.toolTip() or w.objectName() or type(w).__name__ for w in visible
                                       if w.mapTo(main, w.rect().topRight()).x() >= main.width()]
                            print(f"Qt toolbar {main.width()}x{main.height()}: title width {title_edit.width()}, "
                                  f"clipped controls: {clipped}", flush=True)
                            main.btn_theme_toggle.click()
                    title_edit.setText(title)
                    self.processEvents()
                except Exception:
                    traceback.print_exc()
                    self.exit(1)
                else:
                    assert self.quitOnLastWindowClosed()
                    QtCore.QTimer.singleShot(4000, lambda: self.exit(1))
                    main.close()

            timer.timeout.connect(check)
            timer.start()
            return super().exec()

    QtWidgets.QApplication = AcceptanceApplication


def _install_fixed_recognition():
    """Keep the real GUI event, worker and tutor transport; only recognition is fixed."""
    from backend.application.recognition import vision_recognizer
    from shared.contracts.recognition import RecognitionResult

    class FixedRecognizer:
        def __init__(self, client):
            pass

        def recognize(self, request):
            body = request.model_dump(exclude={"image_b64", "expected_type"})
            body.update(status="SUCCESS", content_type="EQUATION", confidence=1.0,
                        plain_text="x=2" if request.is_auto_check else "2x=4",
                        provider_name="synthetic-fixture")
            print(f"synthetic recognition auto={request.is_auto_check}", flush=True)
            return RecognitionResult(**body)

    vision_recognizer.RealProviderClient = object
    vision_recognizer.VisionRecognizer = FixedRecognizer


def _seed_legacy_resource(root, actor):
    """Build the historical file layout and embedded Qdrant using synthetic content."""
    import hashlib
    from contextlib import closing
    from uuid import uuid4

    from qdrant_client import QdrantClient
    from qdrant_client.models import Distance, PointStruct, VectorParams
    from backend.application.legacy_resource_cleanup import COLLECTION
    from backend.infrastructure.persistence.database import Material, Subject, SubjectChunk, get_session_factory
    from backend.workspace.pdf_hierarchical_parser import PdfHierarchicalParser

    folder = root / "materials"
    folder.mkdir()
    sid, mid, name = "legacy-native-fixture", uuid4().hex, "Legacy lecture.pdf"
    path = folder / f"{sid}_{name}"
    shutil.copyfile(root / "Plant Energy Synthetic.pdf", path)
    data = path.read_bytes()
    chunks = PdfHierarchicalParser().parse(str(path), sid)
    assert chunks
    with get_session_factory().begin() as db:
        db.add(Subject(id=sid, user_id=actor, name="Legacy cleanup acceptance"))
        db.flush()
        db.add(Material(id=mid, subject_id=sid, filename=name, file_path=str(path),
                        ingestion_status="READY", chunk_count=len(chunks),
                        content_hash=hashlib.sha256(data).hexdigest(), file_size=len(data)))
        db.flush()
        points = []
        for i, chunk in enumerate(chunks):
            body, page = chunk["text"], chunk["page_number"]
            cid = hashlib.md5(f"{sid}_{mid}_{page}_{i}_{body}".encode()).hexdigest()
            digest = hashlib.md5(body.encode()).hexdigest()
            db.add(SubjectChunk(id=cid, subject_id=sid, material_id=mid, chunk_index=i, page_number=page,
                                document_title=name, text=body, content_hash=digest))
            points.append(PointStruct(id=str(uuid4()), vector=[1.] + [0.] * 3071, payload={
                "subject_id": sid, "material_id": mid, "chunk_id": cid, "content_hash": digest}))
    with closing(QdrantClient(path=str(root / "qdrant"))) as client:
        client.create_collection(COLLECTION, vectors_config=VectorParams(size=3072, distance=Distance.COSINE))
        client.upsert(COLLECTION, points)
    os.environ["KESTREL_LEGACY_LOCAL_CLEANUP"] = "exclusive"
    print(f"legacy acceptance artifact={path}", flush=True)


def launch(mode, restart_root=None, *, reopen=False, fixed_recognition=False, media_port=None,
           legacy_resource_fixture=False):
    import faulthandler
    faulthandler.enable()
    repo = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(repo))
    git = shutil.which("git")
    if not git or not Path(git).is_file():
        raise RuntimeError("The actual desktop notebook history requires a local Git executable.")
    kept = {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "TEMP", "TMP"}
    for key in tuple(os.environ):
        if key.upper() not in kept:
            del os.environ[key]
    system = Path(os.environ["SYSTEMROOT"])
    os.environ["PATH"] = str(system / "System32")
    real_connect = socket.socket.connect
    stdlib_socket = (Path(sysconfig.get_path("stdlib")) / "socket.py").resolve()

    loopbacks = set()

    def guard(sock, address):
        if isinstance(address, tuple) and address in loopbacks:
            return real_connect(sock, address)
        caller = sys._getframe(1)
        if (caller.f_code.co_name == "_fallback_socketpair"
                and Path(caller.f_code.co_filename).resolve() == stdlib_socket
                and isinstance(address, tuple) and address[0] in {"127.0.0.1", "::1"}):
            return real_connect(sock, address)
        raise RuntimeError("External connection denied in synthetic desktop test.")

    def deny(*args, **kwargs):
        raise RuntimeError("External process or network path denied in synthetic desktop test.")

    socket.socket.connect = guard
    socket.socket.connect_ex = deny
    directory = (nullcontext(str(restart_root)) if restart_root is not None
                 else tempfile.TemporaryDirectory(prefix="kestrel-native-accept-"))
    with directory as tmp:
        root = Path(tmp).resolve()
        private_git = root / "git_notes_repo"
        no_hooks = root / "no-hooks"
        no_hooks.mkdir(exist_ok=True)
        allowed = {"init", "branch", "status", "log", "add", "commit",
                   "diff", "show", "tag", "rev-list", "reset", "checkout"}

        class LocalGitOnly(subprocess.Popen):
            def __init__(self, args, **kwargs):
                if (not isinstance(args, list) or len(args) < 2 or args[0] != "git"
                        or kwargs.get("shell") or "env" in kwargs or "executable" in kwargs
                        or Path(kwargs.get("cwd") or "").resolve() != private_git):
                    deny()
                cmd = args[1]
                if cmd == "config":
                    if args[2:] not in (["user.name", "AI Tutor Note-taker"],
                                        ["user.email", "aitutor@notes.local"]):
                        deny()
                elif cmd not in allowed or any(arg in {"-c", "-C", "--exec-path"} for arg in args[2:]):
                    deny()
                env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_CONFIG_GLOBAL": os.devnull, "GIT_ALLOW_PROTOCOL": "",
                       "GIT_TERMINAL_PROMPT": "0", "GIT_TEMPLATE_DIR": str(no_hooks)}
                super().__init__([git, "--no-pager", "-c", f"core.hooksPath={no_hooks}",
                                  "-c", "gc.auto=0", *args[1:]], env=env, **kwargs)

        subprocess.Popen = LocalGitOnly
        db = "sqlite:///" + (root / "accept.db").as_posix()
        os.environ.update(PYTHON_DOTENV_DISABLED="1", KESTREL_DATA_ROOT=tmp, KESTREL_DATABASE_URL=db,
                          USERPROFILE=tmp, HOME=tmp, APPDATA=tmp, LOCALAPPDATA=tmp)
        from alembic import command
        from alembic.config import Config
        from backend.infrastructure.persistence.database import get_engine

        cfg = Config(str(repo / "alembic.ini"))
        cfg.set_main_option("script_location", str(repo / "alembic").replace("%", "%%"))
        cfg.set_main_option("sqlalchemy.url", db.replace("%", "%%"))
        command.upgrade(cfg, "head")
        print(f"stage4 fixture mode={mode} root={tmp}", flush=True)
        servers = []
        previous_cwd = Path.cwd()
        os.chdir(root)
        try:
            if mode == "notebook-smoke":
                # The notebook test does not exercise vectors; avoid leaving an embedded
                # Qdrant SQLite file open across Windows temporary-directory cleanup.
                os.environ.update(QT_QPA_PLATFORM="offscreen", QDRANT_URL=":memory:")
                _install_notebook_smoke(restart_root, reopen=reopen)
            if mode == "owned-loopback":
                import threading
                import time
                import uvicorn
                from app.storage.database_ops import get_or_create_user
                from backend.api.local_tutor import create_local_tutor_app
                from backend.api.local_workspace import create_local_workspace_app
                from pypdf import PdfWriter

                user = get_or_create_user("student_01")
                os.environ.update(KESTREL_API_ACTOR_ID=user.id,
                                  KESTREL_TUTOR_TRANSPORT="local-api",
                                  KESTREL_WORKSPACE_TRANSPORT="local-api")
                writer = PdfWriter()
                writer.add_blank_page(width=72, height=72)
                writer.write(str(root / "Synthetic acceptance.pdf"))
                (root / "Synthetic malformed.pdf").write_bytes(b"not a PDF")
                import fitz
                with fitz.open() as document:
                    page = document.new_page()
                    page.insert_text((48, 50), "Plant Energy", fontsize=20)
                    page.insert_text((48, 75), "Light Reactions", fontsize=15)
                    page.insert_text((48, 103), "Chlorophyll transfers absorbed light energy into chemical reactions.", fontsize=10)
                    document.save(root / "Plant Energy Synthetic.pdf")
                if legacy_resource_fixture:
                    _seed_legacy_resource(root, user.id)
                for name, factory in (("TUTOR", create_local_tutor_app),
                                      ("WORKSPACE", create_local_workspace_app)):
                    listener = socket.socket()
                    listener.bind(("127.0.0.1", 0))
                    listener.listen(20)
                    address = listener.getsockname()
                    loopbacks.add(address)
                    os.environ[f"KESTREL_{name}_API_PORT"] = str(address[1])
                    server = uvicorn.Server(uvicorn.Config(
                        factory(), host=address[0], port=address[1], proxy_headers=False))
                    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
                    servers.append((server, thread, listener))
                    thread.start()
                    for _ in range(100):
                        if server.started or not thread.is_alive():
                            break
                        time.sleep(0.05)
                    if not server.started:
                        raise RuntimeError(f"The synthetic {name} service did not start.")
            if media_port is not None:
                loopbacks.add(("127.0.0.1", media_port))
                os.environ.update(KESTREL_MEDIA_TRANSPORT="local-api",
                                  KESTREL_MEDIA_API_PORT=str(media_port))
            if fixed_recognition:
                _install_fixed_recognition()
            # Calling the real entry point exercises the splash, bootstrap and MainWindow.
            runpy.run_path(str(repo / "app" / "main.py"), run_name="__main__")
        finally:
            for server, thread, listener in reversed(servers):
                server.should_exit = True
                thread.join(8)
                listener.close()
            crash_log = root / "crash.log"
            if crash_log.is_file():
                print(crash_log.read_text(encoding="utf-8"), file=sys.stderr, flush=True)
            os.chdir(previous_cwd)
            vectors = sys.modules.get("backend.infrastructure.retrieval.subject_vector_store")
            if vectors is not None:
                # The legacy desktop shares this embedded client until process exit.
                # Release the disposable directory before TemporaryDirectory cleans it.
                client = vectors._LOCAL_PERSISTENT_CLIENTS.pop(str(root / "qdrant"), None)
                if client is not None:
                    client.close()
            get_engine().dispose()


def _cold_restart_smoke():
    from uuid import uuid4
    with tempfile.TemporaryDirectory(prefix="kestrel-notebook-restart-") as tmp:
        root = Path(tmp).resolve()
        marker = uuid4().hex
        (root / "acceptance-marker").write_text(marker)
        for stage in ("save", "reopen"):
            subprocess.run([sys.executable, str(Path(__file__).resolve()),
                            "--restart-pass", stage, str(root), marker],
                           check=True, timeout=60)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    tests = parser.add_mutually_exclusive_group()
    tests.add_argument("--notebook-smoke", action="store_true", help="Offscreen notebook save/reopen test.")
    tests.add_argument("--cold-restart-smoke", action="store_true", help="Save and reopen in fresh processes.")
    tests.add_argument("--owned-loopback", action="store_true", help="Native UI with synthetic tutor/workspace APIs.")
    tests.add_argument("--restart-pass", nargs=3, help=argparse.SUPPRESS)
    parser.add_argument("--fixed-recognition", action="store_true",
                        help="Use fixed recognition for the native manual/automatic tutor dispatch only.")
    parser.add_argument("--native-media-fixture", nargs=3, metavar=("ROOT", "MARKER", "PORT"),
                        help="Reopen a marked disposable owned fixture with its separate localhost compiler.")
    parser.add_argument("--legacy-resource-fixture", action="store_true",
                        help="Verifiable synthetic legacy PDF and embedded vectors for the native deletion flow.")
    args = parser.parse_args()
    if args.legacy_resource_fixture and (not args.owned_loopback or args.native_media_fixture):
        parser.error("Legacy fixture requires a fresh --owned-loopback launch.")
    media_root, media_port = None, None
    if args.native_media_fixture:
        supplied, marker, supplied_port = args.native_media_fixture
        media_root = Path(supplied).resolve()
        try:
            media_port = int(supplied_port)
        except ValueError:
            parser.error("Use the owned fixture's verified localhost port.")
        if (not args.owned_loopback or Path(supplied) != media_root
                or media_root.parent != Path(tempfile.gettempdir()).resolve()
                or not media_root.name.startswith("kestrel-media-native-")
                or not (media_root / "acceptance-marker").is_file()
                or (media_root / "acceptance-marker").read_text() != marker
                or not 1024 <= media_port <= 65535):
            parser.error("Use a marked disposable native-media fixture with --owned-loopback.")
    if args.fixed_recognition and (args.notebook_smoke or args.cold_restart_smoke or args.restart_pass):
        parser.error("Fixed recognition is for a native interactive fixture.")
    if args.cold_restart_smoke:
        _cold_restart_smoke()
    elif args.restart_pass:
        stage, supplied, marker = args.restart_pass
        root = Path(supplied).resolve()
        if (stage not in {"save", "reopen"} or Path(supplied) != root
                or root.parent != Path(tempfile.gettempdir()).resolve()
                or not root.name.startswith("kestrel-notebook-restart-")
                or not (root / "acceptance-marker").is_file()
                or (root / "acceptance-marker").read_text() != marker):
            parser.error("Restart passes require the parent-created disposable fixture.")
        launch("notebook-smoke", root, reopen=stage == "reopen")
    else:
        launch("owned-loopback" if args.owned_loopback else
               "notebook-smoke" if args.notebook_smoke else "direct", media_root,
               fixed_recognition=args.fixed_recognition, media_port=media_port,
               legacy_resource_fixture=args.legacy_resource_fixture)
