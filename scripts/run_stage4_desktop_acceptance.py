"""Launch the actual Windows desktop entry point with disposable data and no provider connections.

This is a test launcher, not a sandbox for arbitrary input. Native system libraries
are not intercepted by Python. Only reviewed local Git commands are permitted as children.
"""
from pathlib import Path
import os
import runpy
import shutil
import socket
import subprocess
import sys
import tempfile
import sysconfig


def _install_notebook_smoke():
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
                    self.exit(0)

            timer.timeout.connect(check)
            timer.start()
            return super().exec()

    QtWidgets.QApplication = AcceptanceApplication


def launch(mode):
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

    def guard(sock, address):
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
    with tempfile.TemporaryDirectory(prefix="kestrel-native-accept-") as tmp:
        root = Path(tmp).resolve()
        private_git = root / "git_notes_repo"
        no_hooks = root / "no-hooks"
        no_hooks.mkdir()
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
        previous_cwd = Path.cwd()
        os.chdir(root)
        try:
            if mode == "notebook-smoke":
                # The notebook test does not exercise vectors; avoid leaving an embedded
                # Qdrant SQLite file open across Windows temporary-directory cleanup.
                os.environ.update(QT_QPA_PLATFORM="offscreen", QDRANT_URL=":memory:")
                _install_notebook_smoke()
            # Calling the real entry point exercises the splash, bootstrap and MainWindow.
            runpy.run_path(str(repo / "app" / "main.py"), run_name="__main__")
        finally:
            crash_log = root / "crash.log"
            if crash_log.is_file():
                print(crash_log.read_text(encoding="utf-8"), file=sys.stderr, flush=True)
            os.chdir(previous_cwd)
            get_engine().dispose()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--notebook-smoke", action="store_true", help="Offscreen notebook save/reopen test.")
    launch("notebook-smoke" if parser.parse_args().notebook_smoke else "direct")
