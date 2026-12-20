# Kestrel — Backend API Reference (post-rashad2)

Updated: 20 December 2026. Current source: `main` at `270dfee57f8fea809c7d606741cb8d811534a8a8`, merged from `rashad2` (`45651ed`) and pushed to `origin/main`. Comparison baseline: `72ee982` from the 16 December audit.

**The current assessment below supersedes the original audit wherever they differ.** The original report is preserved in a collapsed historical section at the end, with its original source links and verification results. Historical findings are not claims about the merged version.

This update involved source comparison and focused checks, not a new end-to-end product certification. No further application-source fixes were made during this documentation update. See TECHNICAL_DEBT.md for the complete issue disposition and test limits.

## Current API changes — breaking differences from the baseline

The local application still has thirteen explicit route handlers. The seven Modal endpoints remain a separate deployment surface. No new FastAPI OCR/search/graph/history/user-CRUD or unified tutor route was found. Authentication/ownership checks are still absent from the local interface.

### POST /generate

Now binds shared.contracts.video.VideoGenerationRequest via Body and returns VideoJobCreated. The earlier manual JSON/form/multipart parser and base64-PDF document_text handling are gone. Clients must send the new JSON shape; old prompt/user_prompt/selection_json form submissions should not be documented as supported local inputs.

Required request_id becomes job_id. explanation_goal becomes user_prompt (default Explain this content); recognized_content becomes document_text. pdf_path/page_range/emphasis_note/output_type/subject_id/selection_payload are forwarded; anchor_bbox can synthesize a BoardSelection. Return fields are schema_version, request_id, job_id, **status_url** (not the previous backend/status_endpoint response).

Source: [backend/local_server.py · generate](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/local_server.py#L122); [shared/contracts/video.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/shared/contracts/video.py#L1).

The new in-memory cache key includes prompt, subject, bbox, PDF path/range, emphasis/output/selection, but omits recognized_content and evidence_ids/citations. Therefore two requests with different recognized text can share a key when the included fields match. Cached artifact reuse needs a complete semantic input key before it is considered correct. This is a newly identified issue, not a closed baseline finding.

Recognized content now reaches the default LaTeX pipeline. PDF file reading and notes branching still do not occur in that pipeline; a pdf_path accepted by the API does not establish PDF-grounded output. There is no replacement remote PDF upload handler in the new /generate code.

### POST /generate_latex

Now binds shared.contracts.latex.LatexGenerationRequest. Required: request_id, mode, anchor, image_b64. Modes are SELECTION_EXACT and VIEWPORT_DOCUMENT; anchor contains selected item/stroke IDs, scene bbox and image dimensions. Subject/notebook/canvas revision and evidence IDs are available. job_id=request_id; mode.value is forwarded to LatexJob. Response remains job_id/backend/status_endpoint. Baseline requests with only image_b64/template_type are insufficient for this route.

Source: [backend/local_server.py · generate_latex](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/local_server.py#L319); [shared/contracts/latex.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/shared/contracts/latex.py#L1).

### Other routes

The status, artifact/video/PDF, annotation, compile, diagnostics and ask routes retain their overall roles. `/api/ask` is now defined before the __main__ Uvicorn block, fixing startup-mode registration. It remains a plain question/mode provider endpoint, not the structured TutorOrchestrator.process_request interface. Status wire fields still use status/step/progress_percentage while shared VideoJobStatus defines state/progress_percent/result; the declared contract is not automatically the actual status response.

### Modal compatibility

modal_app.py was unchanged by rashad2. It still expects legacy user_prompt/document_text(base64 PDF)/board_selection, and returns its older response fields. The desktop client now sends the new shared JSON payload to both local and Modal submission endpoints. That mismatch remains. Undefined MODAL_ENDPOINT_URL was removed, but the fallback status URL still appends /job_id to the configured status endpoint whereas Modal reads a job_id query parameter. Do not mark cloud fallback fixed solely because the NameError is gone.

Sources: [backend/modal_app.py · generate](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/modal_app.py#L228); [backend/modal_app.py · status](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/modal_app.py#L307); [app/services/tutoring/video_gen_client.py · _submit_video_request](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/app/services/tutoring/video_gen_client.py#L91).

## Current route inventory

| File | Decorator | Handler |
|---|---|---|
| [backend/local_server.py · generate](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/local_server.py#L122) | `app.post('/generate', response_model=VideoJobCreated)` | generate |
| [backend/local_server.py · status](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/local_server.py#L199) | `app.get('/status/{job_id}')` | status |
| [backend/local_server.py · annotate](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/local_server.py#L239) | `app.post('/annotate')` | annotate |
| [backend/local_server.py · serve_artifact](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/local_server.py#L285) | `app.api_route('/artifacts/{filename}', methods=['GET', 'HEAD'])` | serve_artifact |
| [backend/local_server.py · serve_video](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/local_server.py#L294) | `app.api_route('/video/{filename}', methods=['GET', 'HEAD'])` | serve_video |
| [backend/local_server.py · generate_latex](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/local_server.py#L319) | `app.post('/generate_latex', response_model=LatexGenerationResponse)` | generate_latex |
| [backend/local_server.py · latex_status](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/local_server.py#L344) | `app.get('/latex_status/{job_id}')` | latex_status |
| [backend/local_server.py · compile_pdf](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/local_server.py#L368) | `app.post('/compile_pdf')` | compile_pdf |
| [backend/local_server.py · serve_pdf](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/local_server.py#L411) | `app.api_route('/pdf/{filename}', methods=['GET', 'HEAD'])` | serve_pdf |
| [backend/local_server.py · test_groq](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/local_server.py#L426) | `app.get('/api/diagnostics/groq')` | test_groq |
| [backend/local_server.py · test_gemini](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/local_server.py#L443) | `app.get('/api/diagnostics/gemini')` | test_gemini |
| [backend/local_server.py · test_tectonic](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/local_server.py#L465) | `app.get('/api/diagnostics/tectonic')` | test_tectonic |
| [backend/local_server.py · ask_ai](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/local_server.py#L488) | `app.post('/api/ask')` | ask_ai |
| [backend/modal_app.py · generate](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/modal_app.py#L228) | `modal.fastapi_endpoint(method='POST')` | generate |
| [backend/modal_app.py · annotate](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/modal_app.py#L297) | `modal.fastapi_endpoint(method='POST')` | annotate |
| [backend/modal_app.py · status](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/modal_app.py#L307) | `modal.fastapi_endpoint(method='GET')` | status |
| [backend/modal_app.py · generate_latex](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/modal_app.py#L333) | `modal.fastapi_endpoint(method='POST')` | generate_latex |
| [backend/modal_app.py · latex_status](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/modal_app.py#L357) | `modal.fastapi_endpoint(method='GET')` | latex_status |
| [backend/modal_app.py · stream_status](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/modal_app.py#L374) | `modal.fastapi_endpoint(method='GET')` | stream_status |
| [backend/modal_app.py · get_artifact](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/backend/modal_app.py#L410) | `modal.fastapi_endpoint(method='GET')` | get_artifact |

## Current request and result declarations

The following are extracted from merged source. They describe declared schemas; only binding a response_model enforces a particular route response.

Source: [shared/contracts/video.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/shared/contracts/video.py#L1).

```python
class VideoJobState(str, Enum):
    QUEUED = 'QUEUED'
    PLANNING = 'PLANNING'
    RENDERING = 'RENDERING'
    READY = 'READY'
    FAILED = 'FAILED'
    CANCELLED = 'CANCELLED'

class VideoGenerationRequest(ContractModel):
    request_id: StableId
    subject_id: Optional[StableId] = None
    notebook_id: Optional[StableId] = None
    anchor_bbox: Optional[CanvasBBox] = None
    recognized_content: str = ''
    tutor_mode: str = 'EXPLAIN'
    explanation_goal: str = ''
    evidence_ids: List[StableId] = Field(default_factory=list)
    citations: List[CitationChip] = Field(default_factory=list)
    requested_duration: Optional[int] = None
    style: Optional[str] = None
    pdf_path: Optional[str] = None
    page_range: Optional[str] = None
    emphasis_note: Optional[str] = None
    output_type: str = 'video'
    selection_payload: Optional[dict] = None

class VideoJobCreated(ContractModel):
    request_id: StableId
    job_id: StableId
    status_url: str

class VideoGenerationResult(ContractModel):
    request_id: StableId
    job_id: StableId
    subject_id: Optional[StableId] = None
    notebook_id: Optional[StableId] = None
    video_path: Optional[str] = None
    error_message: Optional[str] = None
    citations_used: List[CitationChip] = Field(default_factory=list)

class VideoJobStatus(ContractModel):
    job_id: StableId
    state: VideoJobState
    progress_percent: int = 0
    message: str = ''
    result: Optional[VideoGenerationResult] = None
```

Source: [shared/contracts/latex.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/270dfee57f8fea809c7d606741cb8d811534a8a8/shared/contracts/latex.py#L1).

```python
class LatexGenerationMode(str, Enum):
    SELECTION_EXACT = 'SELECTION_EXACT'
    VIEWPORT_DOCUMENT = 'VIEWPORT_DOCUMENT'

class LatexSourceAnchor(ContractModel):
    selected_item_ids: List[StableId] = Field(default_factory=list)
    selected_stroke_ids: List[StableId] = Field(default_factory=list)
    scene_bbox: Optional[CanvasBBox] = None
    image_width: int = 0
    image_height: int = 0

class LatexGenerationRequest(ContractModel):
    request_id: StableId
    subject_id: Optional[StableId] = None
    notebook_id: Optional[StableId] = None
    canvas_revision: Optional[int] = None
    mode: LatexGenerationMode
    anchor: LatexSourceAnchor
    image_b64: str
    template_type: Optional[str] = 'Homework'
    classroom_action: Optional[str] = 'Solve Question'
    evidence_ids: List[StableId] = Field(default_factory=list)
    created_at: float = Field(default_factory=lambda: 0.0)

class LatexCompilationResult(ContractModel):
    status: str
    warnings: List[str] = Field(default_factory=list)
    error_message: Optional[str] = None
    output_pdf_path: Optional[str] = None

class LatexGenerationResult(ContractModel):
    request_id: StableId
    subject_id: Optional[StableId] = None
    notebook_id: Optional[StableId] = None
    canvas_revision: Optional[int] = None
    generated_latex: str
    is_document: bool = False
    provider_used: str = 'local'
    compilation: Optional[LatexCompilationResult] = None
```

Embedded collaboration remains a separate unauthenticated desktop websocket service, not a FastAPI route. See the historical protocol description for unchanged message names, and TECHNICAL_DEBT.md for current limitations. No live HTTP or Modal deployment was exercised.

<details>
<summary>Historical baseline — original 16 December audit (superseded where corrected above)</summary>

# Kestrel — Existing Backend API Reference

Audit date: 16 December 2026. Repository: `DakshayaniRamanesh/AI-TUTOR`, branch `main`, commit `72ee98230d31db8eea44e08392f336e9a732825d` (commit date 25 September 2026). All source links are pinned to this snapshot.

This is a read-only source audit, not a production certification. “Implemented” means a concrete code path exists; it does not mean an end-to-end feature was exercised. Runtime checks and their limits are recorded in TECHNICAL_DEBT.md. No source files were changed. Proposed architecture is explicitly distinguished from existing behavior.

## Contract scope and deployment caveats

This reference describes handlers read from source, not a live OpenAPI capture. The local FastAPI application declares 13 route handlers (three accept both GET and HEAD), plus FastAPI's default docs/OpenAPI routes. Modal declares seven independently hosted endpoint functions. No FastAPI WebSocket routes, subject CRUD APIs, document-search APIs, OCR APIs, or reasoning-history APIs were found. Root scratch scripts containing route text are development scripts, not mounted routers.

Local base URL is `BACKEND_URL` or `http://127.0.0.1:8000`, configured in [backend/config.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/config.py#L1). The direct-script launcher binds all interfaces and may choose 8888/5050/5000/9000 if the desired port is unavailable. Advertised localhost URLs are not usable as-is from a tablet. `/api/ask` is declared below `uvicorn.run` and is only available during normal module import, not while the direct-script entry is blocked in Uvicorn. [backend/local_server.py · ask_ai](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/local_server.py#L518).

**Authentication:** no route-level authentication, token checks, ownership checks, or authentication middleware is implemented on the inspected local app. CORS permits all origins/methods/headers with credentials enabled. Modal endpoint decorators also do not specify application-level authentication. Actual platform access controls are unknown. Treat this as a local prototype interface pending hardening.

## Local HTTP endpoints

| Method | Path | Handler | Request | Success | Errors / execution |
|---|---|---|---|---|---|
| POST | `/generate` | `generate` | JSON or form/multipart; fields below | 200 `VideoGenerationResponse` | Stores mutable in-memory job, queues synchronous pipeline via BackgroundTasks; parse errors not normalized |
| GET | `/status/{job_id}` | `status` | Path ID | 200 status object below | 404 `{"error":"Job not found"}` |
| POST | `/annotate` | `annotate` | JSON dictionary: job_id, annotations | 200 job_id/status/version/video_url | 404 unknown job; synchronous heavy processing inside async handler; no background acceptance |
| GET, HEAD | `/artifacts/{filename}` | `serve_artifact` | Filename | FileResponse with guessed MIME | 404 `Artifact not found` |
| GET, HEAD | `/video/{filename}` | `serve_video` | Filename | Artifact file, else job.video_path basename match | 404 `Video file not found` |
| POST | `/generate_latex` | `generate_latex` | `LatexGenerationRequest` | 200 `LatexGenerationResponse` | Pydantic invalid request normally 422; background job |
| GET | `/latex_status/{job_id}` | `latex_status` | Path ID | 200 LaTeX status object | 404 `Job not found` |
| POST | `/compile_pdf` | `compile_pdf` | JSON dictionary with latex_code | 200 `{"status":"ok","pdf_b64":"…"}` | 400 empty input; 500 compile/timeout/runtime error; `message` string |
| GET, HEAD | `/pdf/{filename}` | `serve_pdf` | Filename | Artifact file, else latex job PDF basename match | 404 `PDF file not found` |
| GET | `/api/diagnostics/groq` | `test_groq` | None | 200 status=ok/message | 400 missing/placeholder key; 500 provider/import error; makes billable/provider request |
| GET | `/api/diagnostics/gemini` | `test_gemini` | None | 200 status=ok/message | 400 missing/placeholder GOOGLE_API_KEY; 500 all model attempts fail |
| GET | `/api/diagnostics/tectonic` | `test_tectonic` | None | 200 status=ok/message | 500 unavailable or unsuccessful binary; process timeout 5 s |
| POST | `/api/ask` | `ask_ai` | question: required string; mode: string default study | 200 status=ok/raw_output/asked_explain | 422 invalid typed request; 500 missing/failing providers; startup caveat above |

All handlers above: [backend/local_server.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/local_server.py#L1). Request/response class definitions: [backend/video_generation/models.py · VideoGenerationRequest](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/models.py#L298).

### POST /generate: accepted wire fields

| Field | Default / format | Actual handling |
|---|---|---|
| user_prompt / prompt | empty string | user_prompt takes precedence; both accepted |
| pdf_path | empty string | Server filesystem path, not an Android content URI; no ownership boundary |
| document_text | empty string | Despite its name, handler base64-decodes it into a temporary PDF when pdf_path is absent; it is **not ordinary extracted text** |
| pdf | multipart uploaded file | Read entirely into memory, written to delete=False temporary .pdf |
| page_range | null / optional string | Stored in VideoJob; consumed by alternate Manim embedder, not default LaTeX pipeline |
| emphasis_note | null / optional string | Stored; effective in legacy embedder, not assembled into default LaTeX context |
| output_type | video | Stored; notes branching exists only in alternate Manim graph |
| subject_id | null | Stored; not authenticated owner binding |
| board_selection / selection_json | null; dictionary or JSON string | Parsed via BoardSelection.from_dict; malformed content can raise rather than return a uniform validation error |

`VideoGenerationRequest` exists but is **not** bound as this route's input model: the handler reads Request.json/form itself. Required fields and Pydantic validation in that model do not enforce this route's wire inputs. JSON document content is reset to `document_text=""` on the constructed job; uploaded file context depends on a pipeline that actually opens `pdf_path`. [backend/local_server.py · generate](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/local_server.py#L114); [backend/latex_video/pipeline.py · _obtain_educational_latex](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/latex_video/pipeline.py#L124).

`BoardSelection` contains board_id, optional board_revision, bbox (x/y/width/height), lasso_polygon coordinate pairs, selected_items, nearby_items, image_b64, and user_instruction. Native item dictionaries are primary context; raster is supplementary. Its dataclass conversion is not the same strict validation as `shared/contracts`. [backend/video_generation/models.py · BoardSelection](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_generation/models.py#L41).

Example of a request valid for the current JSON handler (illustrative; not sent during audit):

```json
{
  "user_prompt": "Explain the derivative of x squared",
  "output_type": "video",
  "board_selection": {
    "board_id": "board_demo",
    "board_revision": "3",
    "selected_items": [{"type":"TextBoxItem","text":"f(x)=x^2","item_id":"text_1"}],
    "nearby_items": [],
    "user_instruction": "Explain the derivative"
  }
}
```

Acceptance response fields are `job_id`, `backend="local"`, and absolute `status_endpoint`. Acceptance does not mean the render succeeded. `status_endpoint` is constructed from server config rather than request origin.

### GET /status response

Fields returned are: job_id, status, step, progress_percentage, friendly_step, friendly_error, topic_subject, model_used, render_quality, source_document, pipeline_version, video_url, video_local_path, error_message, version, story_script, metadata. `status` is pending/processing/done/error according to JobStatus, with occasional string error assignments in exception handlers. `video_url` is synthesized from an existing video_path basename when necessary; `video_local_path` is a server path and unsuitable as the primary Android result. There is no output discriminant for note artifacts, no durable retry identifier, and no standard cancellation state. Source: [backend/local_server.py · status](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/local_server.py#L202).

The declared `VideoJobStatusResponse` is not attached to this handler, so its smaller field set should not be mistaken for the actual response. `friendly_error` maps selected internal strings to messages, while raw error details remain exposed separately.

### POST /annotate and media retrieval

Request: `{"job_id":"…","annotations":[{"timestamp":12.5,"frame_image":"base64…","paths":[{"points":[[1,2],[3,4]],"stroke_color":"#ef4444","stroke_width":3}],"comment":"Why?"}]}`.

Annotations are sorted by timestamp. The handler attempts frame description, retrieval or Tavily fallback, Manim clarification clips, and FFmpeg stream-copy stitching. It returns `status="updated"` regardless of whether clips were successfully added. `AnnotationHandler` can put a stitched filesystem path in `video_url`, but the local route subsequently constructs a URL from the original `video_path`, potentially advertising the original video. Modal reconstructs a job without a source `video_path`, so its stitching condition cannot succeed without additional work. [backend/local_server.py · annotate](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/local_server.py#L242); [backend/video_qa/annotation_handler.py · process_annotations](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/video_qa/annotation_handler.py#L37); [backend/modal_app.py · _process_annotation_job](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/modal_app.py#L125).

File-serving routes join user-supplied names to the artifact directory without explicit resolved-path containment checks or ownership authorization. The `{filename}` path parameter normally excludes `/`, but that alone is not a complete platform-independent path policy. The audit did not probe traversal exploits.

### LaTeX generation and compilation

`LatexGenerationRequest` requires image_b64 and template_type strings; mode defaults to study; classroom_action defaults to Solve Question. The response contains job_id, backend=local, status_endpoint. The background pipeline is transcribe → structure → template_apply → compile_check with bounded compile repair. [backend/math_engine/latex_graph.py · build_latex_graph](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/math_engine/latex_graph.py#L61).

`/latex_status` returns job_id, status, step, progress_percentage, pdf_url, latex_code, raw_transcription, structured_latex, error_message. `latex_code` chooses final_tex_code, structured_latex, raw_transcription, or empty. No pdf_b64 is returned by this local status handler. The declared LatexJobStatusResponse instead names final_tex_code, so wire/model parity needs correction.

`/compile_pdf` writes submitted text to a temporary directory, invokes bundled `tectonic.exe` if present or PATH tectonic, runs the process through asyncio.to_thread with a 300-second timeout, returns the entire PDF as base64, and cleans that temporary directory in finally. It has no input length/page/resource budget or durable job ID. Other generation upload temporary files are not similarly cleaned by the local handler.

### Ask AI

The endpoint selects concise classroom output or a short study explanation, tries Groq then Gemini, and returns raw text plus a keyword-derived asked_explain flag. It does not invoke TutorOrchestrator, ContextBuilder, SubjectSearchService, or learning-session persistence. No board/document/session fields are accepted. Provider calls are synchronous inside the async handler. This endpoint is an incomplete starting point for the Android tutor contract.

## Modal endpoint surface

Modal exposes separate function URLs, not one local-style base URL with path segments. Configuration predicts URLs via workspace/app/endpoint strings; actual deployed URLs must be obtained from a deployment. The configured default app name and `modal.App("manim-app")` differ. Do not assert a live URL from these templates. [backend/config.py · _build_modal_url](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/config.py#L21); [backend/modal_app.py](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/backend/modal_app.py#L1).

| Function | Method / parameters | Request / response differences |
|---|---|---|
| generate | POST JSON | user_prompt, document_text=base64 PDF, page_range, emphasis_note, output_type, subject_id, board_selection; optional caller job_id. Returns processing/job_id/video_url/estimated_seconds/cache_hit/whiteboard_selection, or done cached result. Malformed JSON becomes empty body; malformed base64 becomes empty bytes. Spawns background function. |
| status | GET job_id query | Returns job_id/status/current_stage/video_url/story_script/error_message/cache_hit/board_topic. Unknown ID reports processing rather than 404. |
| annotate | POST JSON | job_id and annotations; performs `.remote(...)` call and returns completion result with annotation_results/stitch_strategy, not a separate annotation job handle. |
| generate_latex | POST JSON | Caller job_id optional; image_b64 default empty, template_type default Homework; returns job_id/status/message; spawns task. |
| latex_status | GET job_id query | Returns status/step/progress_percentage/pdf_b64/error_message; unknown ID is status=error in JSON, not explicitly HTTP 404. No LaTeX source field. |
| stream_status | GET job_id query | SSE `text/event-stream`, event data every 2 seconds, at most 120 iterations, stops on done/error; no event IDs, resume cursor, or heartbeat type. |
| get_artifact | GET filename parameter | FileResponse from mounted artifact directory; 404 JSON otherwise; filename passed as parameter rather than local /artifacts/path contract. |

Spawned generation writes Modal Dict at initial acceptance and completion. Source does not persist each intermediate pipeline transition to Dict, so polling/SSE may repeat “processing/pipeline” rather than show real progress. The artifact Volume is mounted, but explicit commit/reload and generated URL correctness need deployment validation. The default LaTeX output URL is based on BACKEND_URL and the local `/artifacts/` convention, which is not automatically a Modal get_artifact URL.

Desktop `video_gen_client.request_video_generation` references undefined `MODAL_ENDPOINT_URL` after a successful Modal response; its poller also assumes local `/status/{id}` paths. Cloud fallback therefore needs repair before reuse. [app/services/tutoring/video_gen_client.py · request_video_generation](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/services/tutoring/video_gen_client.py#L50).

## Embedded collaboration protocol

This is **not** a backend FastAPI route. CollabServer binds a separate websocket listener, default port 8765 (tries successive ports), max message 20 MiB, ping interval/timeout 20 seconds. JSON envelope: version=1.0, type, client_id, timestamp, plus message-specific keys. [app/collaboration/collab_protocol.py · make_collab_message](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/collaboration/collab_protocol.py#L177); [app/collaboration/collab_server.py · _start_server_async](https://github.com/DakshayaniRamanesh/AI-TUTOR/blob/72ee98230d31db8eea44e08392f336e9a732825d/app/collaboration/collab_server.py#L108).

| Message | Purpose |
|---|---|
| join / welcome | User name/color; assigned_id/peer list/room_code reply |
| sync_request / sync_response | Full board snapshot under board |
| item_add / item_update / item_delete | Serialized item or item IDs; client scene applies changes |
| cursor_move | Client position/name/color awareness |
| canvas_clear / bg_change | Whole-board operations |
| peer_joined / peer_left | Participant notifications |
| ping / pong | Application liveness |

No authenticated identity, ownership/version enforcement, acknowledgments, durable operation log, conflict resolution, or server-side whitelist of item payloads is established. Room codes encode address/port and are not access control. Generated widget code may be deserialized by the scene, making trusted-content boundaries especially important.

## Missing remote capabilities and Android readiness

| Capability | Existing callable implementation | What must be added before Android parity |
|---|---|---|
| Subjects/materials/notebooks | database_ops and desktop storage | Authenticated CRUD/upload/download and stable IDs |
| Subject ingestion/search/citations | SubjectIngestionService/SearchService/CitationService | Durable ingestion jobs, typed search/citation API |
| OCR/group feedback | VisionRecognizer, TutorOrchestrator | Server-owned provider keys, typed recognition/step endpoints, revision protection |
| Sessions/history/mastery | MemoryRepository and ORM models | User-scoped sessions/history APIs; actual mastery update semantics |
| Graph Studio | Desktop NumPy/Qt renderer | Native interaction; optional safe numeric compute API |
| Knowledge graph | DB and tag parsers | Provenance-aware graph/query API |
| Job cancellation/recovery | None durable in local server | Persistent job state, worker queue, idempotency and cancellation |
| Multi-device notebooks | Local JSON and embedded websocket | Versioned import/export, ownership and synchronization protocol |

Suggested new contracts are proposals in ANDROID_MIGRATION_SPEC.md; they are not present endpoints. No SDK/model availability, service auth, or cloud deployment was validated by this static reference.


</details>
