"""Explicit, loopback-only media composition. Default: inspect existing jobs; no executor."""
from contextlib import asynccontextmanager
import os
from pathlib import Path


def compose_media_app(sessions, actor, root, lock, executors=None):
    from backend.api.owned_media import register_media_routes
    from backend.api.v1 import create_app
    from backend.application.media_artifacts import MediaArtifacts
    from backend.application.media_jobs import MediaJobs
    from backend.application.media_worker import Worker, background_worker

    executors = dict(executors or {})
    if not executors.keys() <= {"lesson", "latex", "compilation"}:
        raise RuntimeError("Unknown local media executor kind.")
    jobs, artifacts = MediaJobs(sessions, actor), MediaArtifacts(root)
    app = create_app(media_exposed=True)
    if executors:
        worker = Worker(jobs, artifacts, "local", executors, lock)

        @asynccontextmanager
        async def lifespan(_app):
            with background_worker(worker):
                yield

        app.router.lifespan_context = lifespan
    register_media_routes(app, jobs, artifacts, executors)
    return app


def create_local_media_app():
    """Uvicorn factory. Never starts generation, loads credentials, or migrates."""
    root_value = os.environ.get("KESTREL_DATA_ROOT", "")
    actor = os.environ.get("KESTREL_API_ACTOR_ID", "").strip()
    root = Path(root_value).expanduser()
    if not root_value or not root.is_absolute() or not actor:
        raise RuntimeError("Configure an explicit absolute local data root and existing actor.")
    root = root.resolve()
    from sqlalchemy import inspect
    from sqlalchemy.engine import make_url
    url = make_url(os.environ.get("KESTREL_DATABASE_URL") or f"sqlite:///{(root / 'kestrel.db').as_posix()}")
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        raise RuntimeError("Local media requires an existing SQLite file.")
    path = Path(url.database).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise RuntimeError("The media database must exist inside the explicit data root.")

    from backend.infrastructure.persistence.database import User, get_engine, get_session_factory
    engine, sessions = get_engine(), get_session_factory()
    if engine.url.get_backend_name() != "sqlite" or Path(engine.url.database).resolve() != path:
        raise RuntimeError("Start a fresh process with the requested database configuration.")
    if not inspect(engine).has_table("media_jobs"):
        raise RuntimeError("Migrate a disposable copy explicitly before starting the media API.")
    with sessions() as db:
        if db.get(User, actor) is None:
            raise RuntimeError("Configured local media actor is unavailable.")
    return compose_media_app(sessions, actor, root, path.with_suffix(path.suffix + ".media.lock"))
