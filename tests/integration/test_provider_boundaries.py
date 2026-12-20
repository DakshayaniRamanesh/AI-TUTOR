from types import SimpleNamespace

import pytest

from backend.infrastructure.providers.handwriting_ocr import recognize_handwriting
from backend.infrastructure.providers.image_extraction import ImageExtractionAdapter
from backend.application.recognition.vision_recognizer import VisionRecognizer, LegacyProviderClient
from shared.contracts.recognition import RecognitionRequest, RecognitionResult
from shared.contracts.tutoring import EngineFailure, ErrorCode


def test_injected_ocr_preserves_transcription_without_solving():
    calls=[]
    def generate(*args,**kwargs):
        calls.append(kwargs)
        return '{"text":"2(x+3)=10", "latex":"2(x+3)=10", "content_type":"EQUATION", "confidence":0.97}'
    result=recognize_handwriting(b64_image='synthetic-image',provider=SimpleNamespace(generate_content=generate))
    assert result['text']=='2(x+3)=10'
    assert calls[0]['image_b64']=='synthetic-image'
    assert calls[0]['temperature']==0


def test_invalid_ocr_and_provider_timeout_are_not_math_verdicts():
    request=RecognitionRequest(request_id='r',board_id='b',group_id='g',group_revision=3,
        source_stroke_ids=['ink'],image_b64='synthetic')
    def timeout(image):raise TimeoutError('controlled timeout')
    result=VisionRecognizer(SimpleNamespace(execute=timeout)).recognize(request)
    assert isinstance(result,EngineFailure)
    assert result.error_code is ErrorCode.NETWORK_TIMEOUT
    assert result.is_retryable
    result=VisionRecognizer(LegacyProviderClient()).recognize(request)
    assert isinstance(result,EngineFailure)
    assert result.error_code is ErrorCode.PARSE_FAILED


def test_injected_image_extraction_keeps_file_provenance(tmp_path):
    path=tmp_path/'synthetic.png';path.write_bytes(b'synthetic-only-not-a-real-image')
    provider=SimpleNamespace(generate_content=lambda *a,**kw:'Synthetic transcription: x=2')
    chunks=ImageExtractionAdapter(provider=provider).extract(str(path),'subject',document_title='Synthetic notes')
    assert chunks[0]['document_title']=='Synthetic notes'
    assert chunks[0]['page_number']==1
    assert chunks[0]['text']=='Synthetic transcription: x=2'
