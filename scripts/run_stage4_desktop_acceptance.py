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
            # Calling the real entry point exercises the splash, bootstrap and MainWindow.
            runpy.run_path(str(repo / "app" / "main.py"), run_name="__main__")
        finally:
            crash_log = root / "crash.log"
            if crash_log.is_file():
                print(crash_log.read_text(encoding="utf-8"), file=sys.stderr, flush=True)
            os.chdir(previous_cwd)
            get_engine().dispose()


if __name__ == "__main__":
    launch("direct")
