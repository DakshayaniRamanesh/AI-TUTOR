"""Controlled file storage for the local workspace upload boundary."""
import hashlib
from pathlib import Path
import re
import tempfile

from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from .owned_workspace import WorkspaceError


MAX_UPLOAD = 20 * 1024 * 1024
TYPES = {'.pdf': ('application/pdf','PDF','.pdf'), '.png': ('image/png','IMAGE','.png'),
         '.jpg': ('image/jpeg','IMAGE','.jpg'), '.jpeg': ('image/jpeg','IMAGE','.jpg')}
MIME_EXTENSIONS = {mime: ext for mime, kind, ext in TYPES.values()}


def file_type(filename, mime):
    if (not filename or len(filename) > 240 or filename in {'.','..'} or '/' in filename or
            chr(92) in filename or any(ord(char) < 32 for char in filename)):
        raise WorkspaceError(422,'INVALID_FILENAME','Use a plain resource filename.')
    detected = TYPES.get(Path(filename).suffix.lower())
    if not detected or mime != detected[0]:
        raise WorkspaceError(415,'UNSUPPORTED_RESOURCE','Use a PDF, PNG, or JPEG with its matching media type.')
    return detected


def artifact_root(root, *, create=False):
    if root is None:
        raise WorkspaceError(409,'STORAGE_UNAVAILABLE','The local workspace storage root is unavailable.')
    root = Path(root).resolve()
    folder = root / 'workspace-materials'
    if create:
        folder.mkdir(exist_ok=True)
    if folder.resolve() != folder or not folder.is_dir():
        raise WorkspaceError(409,'STORAGE_UNAVAILABLE','The controlled artifact directory is unavailable.')
    return folder


def read_bounded(source, root, filename, mime):
    mime, kind, ext = file_type(filename, mime)
    with tempfile.NamedTemporaryFile(prefix='.upload-', suffix='.part', dir=artifact_root(root, create=True),
                                     delete=False) as target:
        path = Path(target.name)
        try:
            size = 0
            digest = hashlib.sha256()
            while data := source.read(65536):
                size += len(data)
                if size > MAX_UPLOAD:
                    raise WorkspaceError(413,'UPLOAD_TOO_LARGE','Resource exceeds the 20 MiB upload limit.')
                digest.update(data)
                target.write(data)
        except Exception:
            target.close()
            path.unlink(missing_ok=True)
            raise
    try:
        if size == 0:
            raise WorkspaceError(422,'INVALID_RESOURCE','The uploaded file is empty.')
        if kind == 'PDF':
            with path.open('rb') as stream:
                if not stream.read(5) == b'%PDF-':
                    raise ValueError('format')
                stream.seek(0)
                doc = PdfReader(stream, strict=True)
                if doc.is_encrypted or not len(doc.pages):
                    raise ValueError('empty or encrypted')
        else:
            with Image.open(path) as image:
                if image.format != ('PNG' if mime == 'image/png' else 'JPEG'):
                    raise ValueError('format')
                if image.width * image.height > 24_000_000:
                    raise ValueError('pixel count')
                image.verify()
        return path, size, digest.hexdigest(), kind, ext
    except WorkspaceError:
        path.unlink(missing_ok=True)
        raise
    except (OSError, ValueError, PyPdfError, UnidentifiedImageError, Image.DecompressionBombError) as error:
        path.unlink(missing_ok=True)
        raise WorkspaceError(422,'INVALID_RESOURCE','Resource content is invalid or unsupported.') from error
    except Exception:
        path.unlink(missing_ok=True)
        raise


def managed_path(folder, material_id, extension):
    if not re.fullmatch(r'[a-f0-9]{32}', material_id) or extension not in MIME_EXTENSIONS.values():
        raise WorkspaceError(409,'ARTIFACT_UNMANAGED','This artifact is not managed by the local workspace API.')
    path = folder / (material_id + extension)
    if path.resolve() != path:
        raise WorkspaceError(409,'ARTIFACT_UNMANAGED','This artifact is not managed by the local workspace API.')
    return path
