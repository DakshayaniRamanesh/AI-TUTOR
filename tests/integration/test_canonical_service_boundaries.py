import importlib
import os
import subprocess
import sys

import pytest


@pytest.mark.parametrize('legacy,canonical',[
    ('app.services.reasoning.context_builder','backend.application.context.context_builder'),
    ('app.services.tutoring.orchestrator','backend.application.tutoring.orchestrator'),
    ('app.services.knowledge.graph_query_service','backend.application.knowledge.graph_query_service'),
    ('app.services.knowledge.graph_reconciliation_service','backend.application.knowledge.graph_reconciliation_service'),
    ('app.services.knowledge.graph_extraction_service','backend.application.knowledge.graph_extraction_service'),
    ('app.services.knowledge.semantic_graph_extractor','backend.application.knowledge.semantic_graph_extractor'),
    ('app.services.recognition.vision_recognizer','backend.application.recognition.vision_recognizer'),
    ('app.services.recognition.stroke_grouper','backend.application.recognition.stroke_grouper'),
    ('app.services.recognition.semantic_canvas_builder','backend.application.recognition.semantic_canvas_builder'),
    ('app.services.recognition.handwriting_ocr','backend.infrastructure.providers.handwriting_ocr'),
    ('app.services.document.image_extraction','backend.infrastructure.providers.image_extraction'),
    ('backend.workspace.subject_search_service','backend.infrastructure.retrieval.subject_search_service'),
    ('backend.workspace.subject_vector_store','backend.infrastructure.retrieval.subject_vector_store'),
    ('shared.ai_client','backend.infrastructure.providers.ai_client'),
    ('shared.ai_config','backend.infrastructure.providers.ai_config'),
])
def test_compatibility_paths_share_module_identity(legacy,canonical):
    assert importlib.import_module(legacy) is importlib.import_module(canonical)


def test_headless_import_and_real_tutor_operation_without_desktop_or_renderer(tmp_path):
    code='''
import importlib.abc, sys
from types import SimpleNamespace
class DenyDesktop(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in {'app','PyQt6','matplotlib','manim'} or fullname.startswith('backend.latex_video'):
            raise ImportError('Forbidden desktop/render dependency: '+fullname)
sys.meta_path.insert(0,DenyDesktop())
from backend.application.context.context_builder import ContextBuilder
from backend.application.tutoring.orchestrator import TutorOrchestrator
from backend.application.recognition.vision_recognizer import VisionRecognizer
from backend.application.knowledge.graph_extraction_service import KnowledgeGraphExtractionService
from backend.application.reasoning.stem_solver import clean_math_query
from backend.workspace.subject_ingestion_service import SubjectIngestionService
from shared.contracts.context import ContextRequest
repo=SimpleNamespace()
builder=ContextBuilder(repo, search_service=SimpleNamespace(search=lambda **kw:[]),
    graph_service=SimpleNamespace(get_one_hop_context=lambda **kw:{}))
response=TutorOrchestrator(repo,builder).process_request(ContextRequest(request_id='headless',user_query='2x=4'))
assert response.verdict.value=='UNKNOWN'
assert response.source_mode=='OFFLINE_LOCAL'
assert not any(n=='app' or n.startswith('app.') or n.startswith('PyQt6') for n in sys.modules)
'''
    env=os.environ.copy();env['KESTREL_DATA_ROOT']=str(tmp_path)
    env['KESTREL_DATABASE_URL']='sqlite:///' + (tmp_path/'headless.db').as_posix()
    result=subprocess.run([sys.executable,'-B','-c',code],env=env,capture_output=True,text=True,timeout=30)
    assert result.returncode==0,result.stdout+result.stderr
