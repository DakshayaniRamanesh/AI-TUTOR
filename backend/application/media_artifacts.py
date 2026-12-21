"""Bounded media artifacts published only through a committed job manifest."""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re

from .media_jobs import MediaJobError

ARTIFACTS = {
    "mp4": ("video/mp4", 64 * 1024 * 1024),
    "pdf": ("application/pdf", 16 * 1024 * 1024),
    "tex": ("text/plain; charset=utf-8", 256 * 1024),
    "md": ("text/plain; charset=utf-8", 512 * 1024),
}
KEY = re.compile(r"[0-9a-f]{32}")


def required_output(kind, payload):
    if kind == "lesson":
        return {"md"} if payload.get("output_type") == "notes" else {"mp4"}
    return {"tex"} if kind == "latex" else {"pdf"}


def allowed_output(kind, payload):
    required = required_output(kind, payload)
    return required | ({"pdf"} if kind == "latex" else set())


def _validate(kind, data):
    if kind not in ARTIFACTS or not data or len(data) > ARTIFACTS[kind][1]:
        raise MediaJobError("artifact_invalid")
    try:
        if kind == "pdf":
            from pypdf import PdfReader
            reader = PdfReader(BytesIO(data), strict=True)
            if not data.startswith(b"%PDF-") or reader.is_encrypted or not 1 <= len(reader.pages) <= 500:
                raise ValueError
        elif kind == "mp4":
            # Container sanity, not a codec decode. Require complete top-level boxes.
            offset, types = 0, set()
            while offset < len(data):
                if offset + 8 > len(data):
                    raise ValueError
                size = int.from_bytes(data[offset:offset + 4], "big")
                if size < 8 or offset + size > len(data) or (offset == 0 and data[4:8] != b"ftyp"):
                    raise ValueError
                types.add(data[offset + 4:offset + 8])
                offset += size
            if not {b"ftyp", b"moov", b"mdat"} <= types:
                raise ValueError
        elif not data.decode("utf-8").strip() or b"\x00" in data:
            raise ValueError
    except Exception:
        raise MediaJobError("artifact_invalid") from None


class MediaArtifacts:
    def __init__(self, root):
        self.root = Path(root).resolve() / "media-job-artifacts"

    def _directory(self, job_id, claim):
        if not KEY.fullmatch(job_id) or not KEY.fullmatch(claim):
            raise MediaJobError("not_found")
        directory = self.root / job_id / claim
        if directory.resolve() != directory:
            raise MediaJobError("not_found")
        return directory

    def staging(self, job_id, claim):
        directory = self._directory(job_id, claim)
        directory.mkdir(parents=True, exist_ok=False)
        stage = directory / "staging"
        stage.mkdir()
        return stage

    def publish(self, job, claim, outputs):
        payload = json.loads(job.payload)
        if not required_output(job.kind, payload) <= outputs.keys() <= allowed_output(job.kind, payload):
            raise MediaJobError("artifact_invalid")
        directory = self._directory(job.id, claim)
        manifest = {}
        # Validate the whole set before publishing any artifact.
        for kind, data in outputs.items():
            _validate(kind, data)
        for kind, data in outputs.items():
            import uuid
            artifact_id = uuid.uuid4().hex
            temporary = directory / (artifact_id + ".part")
            with temporary.open("xb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            # Linking is atomic and cannot overwrite an existing published name.
            os.link(temporary, directory / artifact_id)
            temporary.unlink()
            manifest[artifact_id] = {"type": kind, "size": len(data), "sha256": sha256(data).hexdigest()}
        return manifest

    def read(self, job, artifact_id):
        if job.state != "SUCCEEDED" or not KEY.fullmatch(artifact_id):
            raise MediaJobError("not_found")
        meta = json.loads(job.result).get(artifact_id)
        if meta is None:
            raise MediaJobError("not_found")
        limit = ARTIFACTS[meta["type"]][1]
        path = self._directory(job.id, job.claim) / artifact_id
        try:
            if path.resolve() != path:
                raise OSError
            with path.open("rb") as handle:
                data = handle.read(limit + 1)
        except OSError:
            raise MediaJobError("artifact_unavailable") from None
        if len(data) > limit or len(data) != meta["size"] or sha256(data).hexdigest() != meta["sha256"]:
            raise MediaJobError("artifact_unavailable")
        return data, ARTIFACTS[meta["type"]][0], meta["type"]
