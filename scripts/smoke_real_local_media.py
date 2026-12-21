"""Run fixed synthetic fixtures through real executables and the durable loopback API.

Never register these acceptance executors in the default API factory. The fixtures
are intentionally independent of any provider, and arbitrary input is rejected.
"""
import argparse
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import sysconfig
import tempfile
from threading import Thread
import time


TEX = r"""\documentclass[12pt]{article}
\begin{document}
Kestrel Stage Four synthetic acceptance.
\end{document}
"""
BAD_TEX = r"""\documentclass[12pt]{article}
\begin{document}
\KestrelIntentionallyUndefined
\end{document}
"""
VIDEO_PROMPT = "Kestrel fixed synthetic video acceptance"


def executable(value):
    path = Path(value)
    if not path.is_absolute() or path.drive.startswith("\\\\") or not path.is_file():
        raise ValueError("Supply an existing local executable by absolute path.")
    return path.resolve()


def run(command, work, env, *, timeout=20):
    # Fixed call sites below pass no shell, URLs, user filenames/filters or arbitrary source.
    return subprocess.run(command, cwd=work, env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=timeout, check=False,
                          creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)


def run_smoke(root, ffmpeg, tectonic=None, bundle=None, *, widgets=False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    for key in tuple(os.environ):
        if key.upper() not in {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "TEMP", "TMP", "COMSPEC"}:
            del os.environ[key]
    os.environ["PATH"] = str(Path(os.environ["SYSTEMROOT"]) / "System32") if os.name == "nt" else os.defpath
    database = "sqlite:///" + (root / "accept.db").as_posix()
    os.environ.update(PYTHON_DOTENV_DISABLED="1", KESTREL_DATA_ROOT=str(root), KESTREL_DATABASE_URL=database)
    child = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "SYSTEMDRIVE") if key in os.environ}
    child.update(TEMP=str(root), TMP=str(root), TECTONIC_CACHE_DIR=str(root / "tex-cache"),
                 TECTONIC_UNTRUSTED_MODE="1")
    if tectonic:
        shutil.copyfile(bundle, root / "bundle.zip")
        (root / "tex-cache").mkdir()

    from alembic import command
    from alembic.config import Config
    from pypdf import PdfReader
    from io import BytesIO
    import uvicorn

    from app.workers.media_client import MediaClient, MediaClientError, owned_request_id
    from backend.api.local_media import compose_media_app
    from backend.application.media_adapters import compilation_adapter
    from backend.application.media_worker import ConfirmedCancellation, ExecutionFailed
    from backend.infrastructure.persistence.database import Notebook, Subject, User, get_engine, get_session_factory

    engine, sessions = get_engine(), get_session_factory()
    counts = {"video": 0, "compile": 0}

    def compile_fixture(source, output):
        if source.read_text().strip() not in {TEX.strip(), BAD_TEX.strip()}:
            raise ExecutionFailed
        counts["compile"] += 1
        local_bundle = source.parent / "bundle.zip"
        shutil.copyfile(root / "bundle.zip", local_bundle)
        result = run([str(tectonic), "-X", "compile", "--only-cached", "--untrusted",
                      "--bundle", "bundle.zip", "--outdir", ".", source.name], source.parent, child)
        if result.returncode:
            print("fixed Tectonic fixture exit:", result.returncode, result.stderr.decode(errors="replace")[:350])
            raise ExecutionFailed
        source.with_suffix(".pdf").replace(output)

    def render_fixture(kind, payload, stage, cancelled):
        if kind != "lesson" or payload.get("explanation_goal") != VIDEO_PROMPT or payload.get("output_type") != "video":
            raise ExecutionFailed
        if cancelled():
            raise ConfirmedCancellation
        counts["video"] += 1
        output = stage / "fixture.mp4"
        # One fixed generated lavfi source, software H.264, no audio or other inputs.
        result = run([str(ffmpeg), "-nostdin", "-n", "-v", "error",
                      "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24",
                      "-t", "2", "-an", "-c:v", "libx264", "-threads", "1", "-pix_fmt", "yuv420p",
                      "-movflags", "+faststart", output.name], stage, child)
        if result.returncode or not output.is_file() or not 0 < output.stat().st_size < (2 << 20):
            raise ExecutionFailed
        return {"mp4": output.read_bytes()}

    executors = {"lesson": render_fixture}
    if tectonic:
        executors["compilation"] = compilation_adapter(compile_fixture)
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", database.replace("%", "%%"))
    try:
        command.upgrade(cfg, "head")
        with sessions.begin() as db:
            db.add_all([User(id="accept", username="accept"), User(id="foreign", username="foreign")])
            db.flush()
            db.add(Subject(id="fixture-media-subject", name="Media acceptance", user_id="accept"))
            db.flush()
            db.add(Notebook(id="fixture-media-notebook", subject_id="fixture-media-subject", name="Media board"))
        app = compose_media_app(sessions, "accept", root, root / "accept.lock", executors)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(12)
            address = listener.getsockname()
            real_connect = socket.socket.connect
            stdlib = (Path(sysconfig.get_path("stdlib")) / "socket.py").resolve()

            def guarded(sock, target):
                frame = sys._getframe(1)
                if target == address or (frame.f_code.co_name == "_fallback_socketpair"
                        and Path(frame.f_code.co_filename).resolve() == stdlib
                        and isinstance(target, tuple) and target[0] in {"127.0.0.1", "::1"}):
                    return real_connect(sock, target)
                raise AssertionError("Non-loopback Python connection")

            socket.socket.connect = guarded
            def deny(*_):
                raise AssertionError("Unexpected alternate Python socket call")
            socket.socket.connect_ex = deny
            server = uvicorn.Server(uvicorn.Config(app, host=address[0], port=address[1],
                                                   proxy_headers=False, log_level="warning"))
            thread = Thread(target=lambda: server.run(sockets=[listener]), daemon=True)
            thread.start()
            try:
                for _ in range(100):
                    if server.started:
                        break
                    time.sleep(.04)
                assert server.started
                settings = {"KESTREL_DATA_ROOT": str(root), "KESTREL_API_ACTOR_ID": "accept",
                            "KESTREL_MEDIA_API_PORT": str(address[1])}
                client = MediaClient("accept", settings)
                alias = owned_request_id()
                payload = {"explanation_goal": VIDEO_PROMPT, "output_type": "video"}
                result = client.run(alias, "lesson", payload, pause=time.sleep)
                assert len(result["mp4"]) > 4096
                reopened = MediaClient("accept", settings)
                assert reopened.run(alias, pause=time.sleep) == result and counts["video"] == 1
                job = client._read(alias)["job_id"]
                status = client._request("GET", "/jobs/" + job)
                assert status["state"] == "SUCCEEDED" and len(status["artifacts"]) == 1
                import http.client
                from shared.contracts.owned_media import ROOT
                artifact = status["artifacts"][0]["id"]
                conn = http.client.HTTPConnection(*address, timeout=3)
                conn.request("GET", ROOT + f"/jobs/{job}/artifacts/{artifact}", headers={"Range": "bytes=0-11"})
                response = conn.getresponse()
                assert response.status == 206 and response.read() == result["mp4"][:12]
                conn.close()

                output = root / "downloaded.mp4"
                output.write_bytes(result["mp4"])
                check = run([str(ffmpeg), "-nostdin", "-v", "info", "-protocol_whitelist", "file,pipe",
                             "-i", output.name, "-map", "0:v:0", "-f", "null", "-"], root, child)
                inspection = check.stderr.decode(errors="replace")
                assert check.returncode == 0 and "Duration: 00:00:02.00" in inspection
                assert "Video: h264" in inspection and "320x180" in inspection and "24 fps" in inspection
                assert "Audio:" not in inspection
                print(f"Real local MP4 job={job} bytes={len(result['mp4'])}: decoded H.264 320x180, 24 fps, 2s, no audio.")


                if widgets:
                    os.environ["QT_QPA_PLATFORM"] = "offscreen"
                    from PyQt6.QtCore import QUrl
                    from PyQt6.QtTest import QTest
                    from PyQt6.QtWidgets import QApplication
                    from app.ui.items.video_float_item import VideoPlayerWidget

                    qapp = QApplication([])
                    player = VideoPlayerWidget(title="Synthetic acceptance", video_url_or_path=str(output))
                    assert Path(player.video_path).is_relative_to(root / "videos")
                    player.show()
                    frames = []
                    sink = player.player.videoSink()
                    sink.videoFrameChanged.connect(
                        lambda frame: frames.append(frame.size()) if frame.isValid() else None
                    )
                    player.player.play()
                    for _ in range(50):
                        if frames and player.player.position() > 100:
                            break
                        QTest.qWait(50)
                    assert frames and frames[-1].width() == 320 and frames[-1].height() == 180
                    assert player.player.position() > 100
                    player.player.stop()
                    player.player.setSource(QUrl())
                    player.close()
                    qapp.processEvents()
                    print("Existing Qt video widget decoded real frames and advanced playback offscreen.")

                if tectonic:
                    compile_alias = owned_request_id()
                    transport = client._request

                    def drop_reply(method, route, body=None, **kwargs):
                        answer = transport(method, route, body, **kwargs)
                        if method == "POST" and route == "/jobs":
                            raise MediaClientError("synthetic lost HTTP reply after acceptance")
                        return answer

                    client._request = drop_reply
                    pdf = client.run(compile_alias, "compilation", {"latex_code": TEX.strip()}, pause=time.sleep)["pdf"]
                    report = PdfReader(BytesIO(pdf), strict=True)
                    assert len(report.pages) == 1 and "Kestrel Stage Four synthetic acceptance." in report.pages[0].extract_text()
                    assert reopened.run(compile_alias, pause=time.sleep)["pdf"] == pdf and counts["compile"] == 1
                    pdf_job = client._read(compile_alias)["job_id"]
                    row = reopened._request("GET", "/jobs/" + pdf_job)
                    assert row["state"] == "SUCCEEDED"
                    try:
                        reopened.run(owned_request_id(), "compilation", {"latex_code": BAD_TEX}, pause=time.sleep)
                    except MediaClientError as error:
                        assert "failed" in str(error).lower()
                    else:
                        raise AssertionError("Invalid TeX unexpectedly succeeded")
                    assert counts["compile"] == 2
                    print(f"Real local PDF job={pdf_job} bytes={len(pdf)}: 1 page, expected text, no recompilation after lost reply.")
                    if widgets:
                        from app.ui.widgets.latex_editor_widget import LatexEditorWidget

                        os.environ.update(KESTREL_MEDIA_TRANSPORT="local-api", **settings)
                        editor = LatexEditorWidget()
                        editor.media_context = lambda: ("accept", {})
                        editor.set_latex_code(TEX)
                        destination = root / "editor-export.pdf"
                        assert editor._compile_for_export(TEX.strip(), str(destination)) == (True, str(destination))
                        assert destination.read_bytes() == pdf and counts["compile"] == 2
                        assert editor.load_pdf(str(destination))
                        for _ in range(40):
                            if editor.pdf_doc.pageCount() > 0:
                                break
                            QTest.qWait(50)
                        assert editor.pdf_doc.pageCount() == 1
                        prior_temp = tempfile.tempdir
                        tempfile.tempdir = str(root)
                        try:
                            editor.recompile_preview()
                            for _ in range(100):
                                if editor._recompile_worker is None:
                                    break
                                QTest.qWait(50)
                            preview = Path(editor.pdf_file_path)
                            assert preview.name.endswith("_preview.pdf") and preview.is_relative_to(root)
                            assert preview.read_bytes() == pdf and editor.pdf_doc.pageCount() == 1
                            assert counts["compile"] == 2
                        finally:
                            tempfile.tempdir = prior_temp
                        from PyQt6 import sip
                        # The preview has an existing delayed button-label reset.
                        # Let it run before destroying the widget and its PDF handle.
                        QTest.qWait(1600)
                        editor.pdf_view.setDocument(None)
                        editor.pdf_doc.close()
                        editor.close()
                        sip.delete(editor)
                        qapp.processEvents()
                        print("Existing Qt LaTeX export and preview workers retrieved the real PDF offscreen.")

                        from app.workers.latex_recovery import LatexRecoveryWorker

                        saved_board = "fixture-media-notebook"
                        saved_scope = MediaClient.document_hash(["fixture-media-subject", saved_board, []])
                        saved_alias = owned_request_id()
                        client.save_latex_draft(saved_board, TEX.strip())
                        # Simulate the old desktop closing before it can observe the
                        # successful POST. No earlier accepted job ID is in its journal.
                        lost = []

                        def abandon_ack(method, path, body=None, **kwargs):
                            output = transport(method, path, body, **kwargs)
                            if method == "POST":
                                lost.append(output["job_id"])
                                raise MediaClientError("Fixture: desktop closed after POST.")
                            return output

                        client._request = abandon_ack
                        assert client.run(saved_alias, "compilation",
                                          {"latex_code": TEX.strip(), "notebook_id": saved_board,
                                           "subject_id": "fixture-media-subject"},
                                          pause=time.sleep, stopped=lambda: bool(lost),
                                          restore_scope=saved_scope) is None
                        assert len(lost) == 1 and client._read(saved_alias)["job_id"] is None
                        restored_editor = LatexEditorWidget()
                        worker = LatexRecoveryWorker("accept", saved_board, saved_scope)
                        restored = []

                        def show_restored(source, path, error):
                            restored.append((source, path, error))
                            if path:
                                restored_editor.set_latex_code(source)
                                restored_editor.load_pdf(path)

                        worker.recovered.connect(show_restored)
                        worker.start()
                        try:
                            for _ in range(240):
                                if restored and restored_editor.pdf_doc.pageCount():
                                    break
                                QTest.qWait(50)
                            assert restored and restored[0][0] == TEX.strip() and not restored[0][2], restored
                            restored_pdf = Path(restored[0][1])
                            assert restored_pdf.is_relative_to(root / "media-desktop-playback")
                            assert restored_editor.pdf_doc.pageCount() == 1
                            assert client._read(saved_alias)["job_id"] == lost[0] and counts["compile"] == 3
                        finally:
                            worker.requestInterruption()
                            assert worker.wait(10000)
                            restored_editor.pdf_view.setDocument(None)
                            restored_editor.pdf_doc.close()
                            restored_editor.close()
                            sip.delete(restored_editor)
                            qapp.processEvents()
                        print("Real Tectonic result reattached from prior request after lost reply; no duplicate compile.")
            finally:
                server.should_exit = True
                thread.join(10)
                socket.socket.connect = real_connect
    finally:
        engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ffmpeg", type=executable, required=True)
    parser.add_argument("--tectonic", type=executable)
    parser.add_argument("--bundle", type=executable, help="Existing reviewed local bundle ZIP; never downloaded here.")
    parser.add_argument("--widgets", action="store_true", help="Check existing Qt media widgets offscreen.")
    args = parser.parse_args()
    if bool(args.tectonic) != bool(args.bundle) or (args.bundle and args.bundle.suffix.lower() != ".zip"):
        parser.error("For PDF, supply both an explicit Tectonic executable and a local bundle ZIP.")
    with tempfile.TemporaryDirectory(prefix="kestrel-real-media-") as tmp:
        run_smoke(Path(tmp), args.ffmpeg, args.tectonic, args.bundle, widgets=args.widgets)
