"""Portable inputs for the opt-in local media transport."""
import base64
from io import BytesIO
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from .latex import LatexGenerationRequest
from .video import VideoGenerationRequest

ROOT = "/api/v1/media"
MAX_BODY = 12 * 1024 * 1024
MAX_SOURCE_PDF = 8 * 1024 * 1024
MAX_IMAGE = 4 * 1024 * 1024
MediaKind = Literal["lesson", "latex", "compilation"]
MediaId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.-]{1,128}$")]


class SubmitMedia(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: MediaId
    kind: MediaKind
    target: Literal["local"] = "local"
    payload: dict
    session_id: MediaId | None = None


def _image(value):
    from PIL import Image
    raw = base64.b64decode(value, validate=True)
    if not 0 < len(raw) <= MAX_IMAGE:
        raise ValueError("image size")
    with Image.open(BytesIO(raw), formats=["PNG", "JPEG"]) as image:
        if not 0 < image.width * image.height <= 8_000_000:
            raise ValueError("image dimensions")
        image.verify()
    return base64.b64encode(raw).decode("ascii")


def _pdf(value):
    from pypdf import PdfReader
    raw = base64.b64decode(value, validate=True)
    if not 0 < len(raw) <= MAX_SOURCE_PDF or not raw.startswith(b"%PDF-"):
        raise ValueError("PDF format")
    pdf = PdfReader(BytesIO(raw), strict=True)
    if pdf.is_encrypted or not 1 <= len(pdf.pages) <= 500:
        raise ValueError("PDF pages")
    return base64.b64encode(raw).decode("ascii")


def _check_selection(value, notebook_id):
    allowed = {"board_id", "board_revision", "bbox", "lasso_polygon", "selected_items",
               "nearby_items", "image_b64", "user_instruction"}
    if not isinstance(value, dict) or not value.keys() <= allowed:
        raise ValueError("selection")
    if value.get("board_id") and value["board_id"] != notebook_id:
        raise ValueError("board context")
    if value.get("image_b64"):
        value["image_b64"] = _image(value["image_b64"])
    for group, limit in (("selected_items", 80), ("nearby_items", 30), ("lasso_polygon", 2400)):
        if group in value and (not isinstance(value[group], list) or len(value[group]) > limit):
            raise ValueError("selection size")

    def visit(item, depth=0):
        if depth > 14:
            raise ValueError("selection depth")
        if isinstance(item, dict):
            for key, child in item.items():
                normal = key.lower()
                if (normal in {"path", "filename", "source", "url", "src", "href"}
                        or normal.endswith(("_path", "_url"))):
                    raise ValueError("nonportable selection")
                visit(child, depth + 1)
        elif isinstance(item, list):
            for child in item:
                visit(child, depth + 1)

    for group in ("selected_items", "nearby_items"):
        visit(value.get(group, []))
    return value



class CompileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    latex_code: str = Field(min_length=1, max_length=256 * 1024)
    subject_id: MediaId | None = None
    notebook_id: MediaId | None = None


def normalize(submission: SubmitMedia):
    value = dict(submission.payload)
    if "request_id" in value and value["request_id"] != submission.request_id:
        raise ValueError("request identity")
    if submission.kind == "compilation":
        data = CompileInput.model_validate(value).model_dump(mode="json")
        if not data["latex_code"].strip() or "\x00" in data["latex_code"]:
            raise ValueError("invalid TeX")
    else:
        value["request_id"] = submission.request_id
        if submission.kind == "latex":
            data = LatexGenerationRequest.model_validate(value).model_dump(mode="json")
            data["image_b64"] = _image(data["image_b64"])
            if len(data["anchor"]["selected_item_ids"]) > 160 or len(data["anchor"]["selected_stroke_ids"]) > 160:
                raise ValueError("anchor size")
        else:
            pdf = value.pop("source_pdf_b64", None)
            material_id = value.pop("material_id", None)
            if value.get("pdf_path") is not None or (pdf and material_id):
                raise ValueError("nonportable source")
            data = VideoGenerationRequest.model_validate(value).model_dump(mode="json")
            data.pop("pdf_path")
            data["output_type"] = data["output_type"].strip().lower()
            if data["output_type"] not in {"video", "notes"}:
                raise ValueError("unsupported output")
            if pdf is not None:
                data["source_pdf_b64"] = _pdf(pdf)
            if material_id is not None:
                import re
                if not isinstance(material_id, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", material_id):
                    raise ValueError("material id")
                data["material_id"] = material_id
            if data["selection_payload"] is not None:
                data["selection_payload"] = _check_selection(data["selection_payload"], data["notebook_id"])
        data.pop("request_id", None)
    for name in ("subject_id", "notebook_id"):
        if data.get(name) is not None and len(data[name]) > 128:
            raise ValueError("scope id")
    if submission.session_id:
        data["session_id"] = submission.session_id
    return data
