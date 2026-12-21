"""Adapters around canonical job objects, without importing providers or runners on import."""
import base64
from pathlib import Path

from .media_artifacts import ARTIFACTS
from .media_worker import ConfirmedCancellation, ExecutionFailed, OutcomeUncertain


def _read_output(path, root, extension, *, job_marker=None):
    if not path:
        raise ExecutionFailed
    candidate = Path(path).absolute()
    real = candidate.resolve()
    if (candidate != real or not real.is_relative_to(root)
            or real.suffix.lower() != "." + extension
            or (job_marker and job_marker not in real.stem)):
        raise ExecutionFailed
    with real.open("rb") as file:
        raw = file.read(ARTIFACTS[extension][1] + 1)
    if not raw or len(raw) > ARTIFACTS[extension][1]:
        raise ExecutionFailed
    return raw


def lesson_adapter(run_pipeline, artifact_root, load_owned_material=None):
    """Wrap a deliberately supplied canonical VideoGenerationPipeline.run_pipeline callable."""
    artifact_root = Path(artifact_root).resolve()

    def execute(_kind, data, stage, cancelled):
        from backend.video_generation.models import BoardSelection, JobStatus, VideoJob

        if cancelled():
            raise ConfirmedCancellation
        pdf = data.get("source_pdf_b64")
        if data.get("material_id"):
            if load_owned_material is None:
                raise ExecutionFailed
            source = load_owned_material(data)
        else:
            source = base64.b64decode(pdf, validate=True) if pdf else b""
        path = ""
        if source:
            if not source.startswith(b"%PDF-") or len(source) > 8 << 20:
                raise ExecutionFailed
            file = stage / "source.pdf"
            with file.open("xb") as handle:
                handle.write(source)
            path = str(file)
        board = BoardSelection.from_dict(data.get("selection_payload"))
        if board is None and data.get("anchor_bbox"):
            box = data["anchor_bbox"]
            board = BoardSelection(board_id=data.get("notebook_id") or "",
                                   bbox={key: box[key] for key in ("x", "y", "width", "height")},
                                   user_instruction=data["explanation_goal"])
        job = VideoJob(
            job_id=stage.parent.parent.name,
            user_prompt=data.get("explanation_goal") or "Explain this content.",
            document_text=data.get("recognized_content") or "",
            pdf_path=path, subject_id=data.get("subject_id"), material_id=data.get("material_id"),
            page_range=data.get("page_range"), emphasis_note=data.get("emphasis_note"),
            output_type=data["output_type"], board_selection=board,
        )
        final = run_pipeline(job)
        if final.job_id != job.job_id or final.status != JobStatus.DONE:
            raise OutcomeUncertain
        extension = "md" if job.output_type == "notes" else "mp4"
        return {extension: _read_output(final.video_path, artifact_root, extension, job_marker=job.job_id)}

    return execute


def latex_adapter(run_pipeline, artifact_root):
    """Wrap a deliberately supplied canonical LatexGenerationPipeline.run_pipeline callable."""
    artifact_root = Path(artifact_root).resolve()

    def execute(_kind, data, stage, cancelled):
        from backend.video_generation.models import JobStatus, LatexJob

        if cancelled():
            raise ConfirmedCancellation
        job = LatexJob(
            job_id=stage.parent.parent.name, image_b64=data["image_b64"],
            mode=data["mode"], classroom_action=data.get("classroom_action") or "Solve Question",
            template_type=data.get("template_type") or
            ("Document" if data["mode"] == "VIEWPORT_DOCUMENT" else "Selection"),
        )
        final = run_pipeline(job)
        if final.job_id != job.job_id or final.status != JobStatus.DONE:
            raise OutcomeUncertain
        tex = final.final_tex_code or final.structured_latex or final.raw_transcription
        if not tex:
            raise ExecutionFailed
        outputs = {"tex": tex.encode("utf-8")}
        if final.pdf_path:
            outputs["pdf"] = _read_output(final.pdf_path, artifact_root, "pdf", job_marker=job.job_id)
        return outputs

    return execute


def compilation_adapter(compile_offline):
    """Wrap an explicitly supplied, filesystem/network-restricted compiler callback."""
    def execute(_kind, data, stage, cancelled):
        if cancelled():
            raise ConfirmedCancellation
        source, output = stage / "input.tex", stage / "output.pdf"
        with source.open("x", encoding="utf-8") as file:
            file.write(data["latex_code"])
        compile_offline(source, output)
        return {"pdf": _read_output(output, stage, "pdf")}

    return execute
