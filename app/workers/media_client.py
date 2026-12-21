"""Owned media desktop journal and loopback-only transport. No legacy fallback."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import sqlite3
import uuid

from shared.contracts.owned_media import MAX_BODY, ROOT

STATES = {
    "QUEUED": ("Queued", 10), "CLAIMED": ("Preparing", 25), "RUNNING": ("Generating", 60),
    "CANCEL_REQUESTED": ("Cancellation requested", 60), "SUCCEEDED": ("Complete", 100),
}
TERMINAL = {
    "FAILED": "The media job failed. Its details were retained.",
    "CANCELLED": "The media job was cancelled.",
    "UNCERTAIN": "The original media job may have run. It was not resubmitted.",
    "ACKNOWLEDGED": "The earlier uncertain outcome was acknowledged, not undone.",
}
SAFE = re.compile(r"[0-9a-f]{32}")
LIMITS = {"mp4": 64 << 20, "pdf": 16 << 20, "tex": 256 << 10, "md": 512 << 10}


class MediaClientError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def enabled():
    return os.environ.get("KESTREL_MEDIA_TRANSPORT") == "local-api"


def owned_request_id():
    return "media_" + uuid.uuid4().hex


class MediaClient:
    def __init__(self, actor, settings=None):
        settings = os.environ if settings is None else settings
        expected = settings.get("KESTREL_API_ACTOR_ID", "").strip()
        root_value = settings.get("KESTREL_DATA_ROOT", "")
        root = Path(root_value).expanduser()
        try:
            self.port = int(settings.get("KESTREL_MEDIA_API_PORT", "8767"))
        except ValueError:
            self.port = 0
        if (not actor or actor != expected or not root_value or not root.is_absolute()
                or not root.is_dir() or not 1 <= self.port <= 65535):
            raise MediaClientError("Configure the media API for the existing signed-in local actor.")
        self.root = root.resolve()
        self.actor = actor
        key = hashlib.sha256(f"{actor}\0{self.port}".encode()).hexdigest()
        self.path = self.root / f"media-desktop-{key}.sqlite"
        if self.path.resolve() != self.path:
            raise MediaClientError("The media journal location is invalid.")

    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE IF NOT EXISTS intents (id TEXT PRIMARY KEY, fingerprint TEXT, envelope TEXT,"
                     " job_id TEXT, retryable INTEGER NOT NULL DEFAULT 0)")
        conn.execute("CREATE TABLE IF NOT EXISTS aliases (alias TEXT PRIMARY KEY, id TEXT NOT NULL)")
        return conn

    @staticmethod
    def _encode(value):
        return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=True)

    @staticmethod
    def document_hash(value):
        return hashlib.sha256(MediaClient._encode(value).encode("ascii")).hexdigest()

    @staticmethod
    def _latex_tables(db):
        db.execute("CREATE TABLE IF NOT EXISTS latex_restore (seq INTEGER PRIMARY KEY AUTOINCREMENT,"
                   " alias TEXT UNIQUE NOT NULL, notebook TEXT NOT NULL, scope TEXT NOT NULL,"
                   " draft_hash TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS latex_drafts (notebook TEXT PRIMARY KEY, source TEXT NOT NULL)")

    def save_latex_draft(self, notebook, source):
        if not notebook or len(source.encode("utf-8")) > LIMITS["tex"]:
            raise MediaClientError("The LaTeX source could not be recorded for restart.")
        from contextlib import closing
        try:
            with closing(self._connect()) as db, db:
                self._latex_tables(db)
                db.execute("INSERT INTO latex_drafts VALUES (?, ?) ON CONFLICT(notebook) "
                           "DO UPDATE SET source=excluded.source", (notebook, source))
        except sqlite3.Error as error:
            raise MediaClientError("The local LaTeX draft was not saved.") from error

    def latex_recovery(self, notebook, scope):
        """Return the draft and newest compatible alias. Never promote older work."""
        from contextlib import closing
        try:
            with closing(self._connect()) as db:
                self._latex_tables(db)
                draft = db.execute("SELECT source FROM latex_drafts WHERE notebook=?", (notebook,)).fetchone()
                source = draft[0] if draft else None
                row = db.execute("SELECT r.*, i.envelope FROM latex_restore r JOIN aliases a ON a.alias=r.alias "
                                 "JOIN intents i ON i.id=a.id WHERE r.notebook=? ORDER BY r.seq DESC LIMIT 1",
                                 (notebook,)).fetchone()
                if (row is None or row["scope"] != scope or
                        row["draft_hash"] != self.document_hash(source)):
                    return source, None
                envelope = json.loads(row["envelope"])
                payload = envelope["payload"]
                if (envelope["kind"] not in {"latex", "compilation"} or envelope["target"] != "local"
                        or payload.get("notebook_id") != notebook):
                    raise MediaClientError("The original LaTeX job does not match this notebook.")
                if envelope["kind"] == "compilation" and (source is None or source.strip() != payload["latex_code"]):
                    return source, None
                return source, row["alias"]
        except (sqlite3.Error, KeyError, TypeError, ValueError) as error:
            raise MediaClientError("The local LaTeX journal could not be read safely.") from error

    def _reserve(self, alias, kind, payload, restore_scope=None):
        payload = dict(payload)
        payload.pop("request_id", None)
        semantic = self._encode([kind, payload])
        if len(semantic) > MAX_BODY - 512:
            raise MediaClientError("The media submission is too large.")
        fingerprint = hashlib.sha256(semantic.encode("ascii")).hexdigest()
        from contextlib import closing
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute("SELECT intents.* FROM aliases JOIN intents USING(id) WHERE alias=?", (alias,)).fetchone()
            if prior and prior["fingerprint"] != fingerprint:
                raise MediaClientError("The original media request has different content.")
            if prior is None:
                prior = db.execute("SELECT * FROM intents WHERE fingerprint=? AND retryable=0 LIMIT 1",
                                   (fingerprint,)).fetchone()
                if prior is None:
                    request_id = uuid.uuid4().hex
                    envelope = self._encode({"request_id": request_id, "kind": kind, "target": "local", "payload": payload})
                    db.execute("INSERT INTO intents VALUES (?, ?, ?, NULL, 0)", (request_id, fingerprint, envelope))
                    prior = db.execute("SELECT * FROM intents WHERE id=?", (request_id,)).fetchone()
                db.execute("INSERT INTO aliases VALUES (?, ?)", (alias, prior["id"]))
            if restore_scope is not None:
                notebook = payload.get("notebook_id")
                if kind not in {"latex", "compilation"} or not notebook:
                    raise MediaClientError("This LaTeX job has no saved notebook context.")
                self._latex_tables(db)
                draft = db.execute("SELECT source FROM latex_drafts WHERE notebook=?", (notebook,)).fetchone()
                source = draft[0] if draft else None
                if kind == "compilation" and (source is None or source.strip() != payload["latex_code"]):
                    raise MediaClientError("The saved LaTeX source changed before submission.")
                db.execute("INSERT OR IGNORE INTO latex_restore (alias, notebook, scope, draft_hash)"
                           " VALUES (?, ?, ?, ?)", (alias, notebook, restore_scope, self.document_hash(source)))
            return dict(prior)

    def _read(self, alias):
        from contextlib import closing
        with closing(self._connect()) as db:
            row = db.execute("SELECT intents.* FROM aliases JOIN intents USING(id) WHERE alias=?", (alias,)).fetchone()
            if row is None:
                raise MediaClientError("No durable record exists for this media request.")
            return dict(row)



    def _request(self, method, path, body=None, *, limit=128 << 10, binary=False):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            headers = {"X-Kestrel-Media-Actor": hashlib.sha256(self.actor.encode("utf-8")).hexdigest()}
            if body is not None:
                headers["Content-Type"] = "application/json"
            conn.request(method, ROOT + path, body.encode("ascii") if body is not None else None, headers)
            response = conn.getresponse()
            if response.status not in {200, 202}:
                message = {
                    403: "The local media API is bound to a different actor.",
                    404: "The original media request was not found.",
                    409: "The original media request conflicts with this submission.",
                    410: "The stored media output is missing or changed.",
                    413: "The media submission is too large.",
                    422: "The media API did not accept this input.",
                    503: "The local media service or its execution adapter is unavailable.",
                }.get(response.status, "The local media service did not complete this request.")
                raise MediaClientError(message, response.status)
            raw = response.read(limit + 1)
            if len(raw) > limit:
                raise ValueError("oversized response")
            return raw if binary else json.loads(raw)
        except (ValueError, OSError, http.client.HTTPException):
            raise MediaClientError("The local media API did not return a usable response.") from None
        finally:
            conn.close()

    def _verify(self, response, envelope, known_job):
        payload = envelope["payload"]
        if (not isinstance(response, dict)
                or any(response.get(name) != envelope[name] for name in ("request_id", "kind", "target"))
                or any(response.get(name) != payload.get(name)
                       for name in ("notebook_id", "subject_id", "canvas_revision", "session_id"))
                or not isinstance(response.get("job_id"), str) or not SAFE.fullmatch(response["job_id"])
                or (known_job and response["job_id"] != known_job)
                or response.get("state") not in (set(STATES) | set(TERMINAL))):
            raise MediaClientError("The media service returned mismatched request details.")
        return response

    def cancel(self, alias, context):
        """Ask the original owned job to stop, never a replacement or another scope."""
        try:
            record = self._read(alias)
            envelope = json.loads(record["envelope"])
            if envelope["payload"].get("notebook_id") != context[0]:
                raise MediaClientError("The media request does not belong to this board.")
            job = record["job_id"]
            status = self._request("GET", "/jobs/" + job if job else "/requests/" + record["id"])
            status = self._verify(status, envelope, job)
            if status["state"] not in {"QUEUED", "CLAIMED", "RUNNING"}:
                return status["state"]
            job = status["job_id"]
            self._remember(record["id"], job)
            return self._verify(self._request("POST", "/jobs/" + job + "/cancel", "{}"), envelope, job)["state"]
        except (sqlite3.Error, TypeError, ValueError, KeyError):
            raise MediaClientError("The original media job could not be identified safely.") from None

    def run(self, alias, kind=None, payload=None, *, stopped=lambda: False,
            pause, progress=lambda *_: None, context=None, restore_scope=None, observe_only=False):
        """Any repeat uses the same id and target; no fallback or automatic replacement."""
        try:
            if observe_only and kind:
                raise MediaClientError("Reopening must never submit new media work.")
            record = self._reserve(alias, kind, payload, restore_scope=restore_scope) if kind else self._read(alias)
            envelope = json.loads(record["envelope"])
            if context is not None and envelope["payload"].get("notebook_id") != context[0]:
                raise MediaClientError("The media request does not belong to this board.")
            job = record["job_id"]
            last = None
            for attempt in range(100):
                if stopped():
                    return None
                try:
                    if job:
                        response = self._request("GET", "/jobs/" + job)
                    else:
                        try:
                            response = self._request("GET", "/requests/" + record["id"])
                        except MediaClientError as error:
                            if observe_only and error.status == 404:
                                raise MediaClientError("No accepted job was found for this saved request. Nothing was resubmitted.", 404)
                            if error.status != 404 or stopped():
                                raise
                            response = self._request("POST", "/jobs", record["envelope"])
                    response = self._verify(response, envelope, job)
                    if not job:
                        job = response["job_id"]
                        self._remember(record["id"], job)
                    if stopped():
                        return None
                    state = response["state"]
                    if state in TERMINAL:
                        if state in {"FAILED", "CANCELLED"}:
                            self._remember(record["id"], job, retryable=True)
                        raise MediaClientError(TERMINAL[state], 409)
                    if state == "SUCCEEDED":
                        result = self._download(job, response.get("artifacts"), stopped)
                        if result is not None and not stopped():
                            progress(*STATES[state])
                        return result
                    progress(*STATES[state])
                    last = None
                except MediaClientError as error:
                    if error.status is not None or "mismatched" in str(error):
                        raise
                    last = error
                    if attempt >= 4:
                        break
                pause(min(5., 0.6 + 0.55 * attempt))
            if not stopped():
                raise MediaClientError("Could not finish checking the original media job. Its request was retained.") from last
            return None
        except (sqlite3.Error, TypeError, ValueError, KeyError):
            raise MediaClientError("The local media journal could not be read safely.") from None

    def _remember(self, identity, job, retryable=False):
        from contextlib import closing
        with closing(self._connect()) as db, db:
            changed = db.execute("UPDATE intents SET job_id=?, retryable=? WHERE id=? AND (job_id IS NULL OR job_id=?)",
                                 (job, int(retryable), identity, job))
            if changed.rowcount != 1:
                raise MediaClientError("The original media job no longer matches the journal.")

    def _download(self, job, entries, stopped):
        if not isinstance(entries, list) or not 1 <= len(entries) <= 2:
            raise MediaClientError("The media result has no usable artifact list.")
        output = {}
        for item in entries:
            if stopped():
                return None
            kind, identifier, size = item["type"], item["id"], item["size"]
            if (kind not in LIMITS or kind in output or not SAFE.fullmatch(identifier)
                    or type(size) is not int or not 0 < size <= LIMITS[kind]):
                raise MediaClientError("The media output does not match its manifest.")
            data = self._request("GET", f"/jobs/{job}/artifacts/{identifier}", limit=size, binary=True)
            if len(data) != size or hashlib.sha256(data).hexdigest() != item["sha256"]:
                raise MediaClientError("The downloaded media output could not be verified.")
            output[kind] = data
        return output

    def save_playback(self, alias, data, extension="mp4"):
        if extension not in {"mp4", "md", "pdf"}:
            raise MediaClientError("Unexpected playback artifact type.")
        directory = self.root / "media-desktop-playback"
        if directory.resolve() != directory:
            raise MediaClientError("The media playback location is invalid.")
        directory.mkdir(exist_ok=True)
        name = hashlib.sha256((self.actor + ":" + alias).encode()).hexdigest()
        target = directory / (name + "." + extension)
        self.write_output(target, data)
        return str(target)

    @staticmethod
    def write_output(target, data):
        target = Path(target)
        temporary = target.with_name(target.name + "." + uuid.uuid4().hex + ".part")
        try:
            with temporary.open("xb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
