"""Portable resources: synthetic bytes, real SQL, explicit offline status."""
from io import BytesIO

import pytest
from PIL import Image
from pypdf import PdfWriter
from sqlalchemy import select

from backend.infrastructure.persistence.database import Material, SubjectChunk
from test_owned_subjects import subjects


BASE = '/api/v1/subjects/c/resources'


def png():
    buf = BytesIO()
    Image.new('RGB',(2,2),'teal').save(buf,format='PNG')
    return buf.getvalue()


def pdf():
    buf = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=50,height=50)
    writer.write(buf)
    return buf.getvalue()


def send(api, data, *, route=BASE, key='upload', name='sample.png', mime='image/png'):
    return api.post(route,headers={'Idempotency-Key':key},files={'file':(name,data,mime)})


@pytest.mark.parametrize('name,mime,content', [('sample.png','image/png',png),('sample.pdf','application/pdf',pdf)])
def test_upload_is_stored_but_not_indexed_and_download_is_identical(subjects,name,mime,content):
    api, _, factory = subjects
    data = content()
    uploaded = send(api,data,name=name,mime=mime)
    assert uploaded.status_code == 201, uploaded.text
    item = uploaded.json()
    assert item['ingestion_status']=='STORED' and item['chunk_count']==0
    assert item['file_size'] == len(data) and 'file_path' not in item
    assert api.get(BASE).json()['items']==[item]
    assert api.get(BASE+'/'+item['id']).json()==item
    ready = api.get(BASE+'/'+item['id']+'/content')
    assert ready.content == data and ready.headers['content-type']==mime
    with factory() as db:
        assert not list(db.scalars(select(SubjectChunk)))


def test_foreign_context_rejected_before_staging_and_nested_lookup(subjects):
    api, service, _ = subjects
    forbidden = send(api,png(),route='/api/v1/subjects/b/resources')
    missing = send(api,png(),route='/api/v1/subjects/missing/resources')
    assert forbidden.status_code == missing.status_code == 404 and forbidden.json() == missing.json()
    assert not (service.root/'workspace-materials').exists()
    assert api.get(BASE+'/material').status_code == 404


@pytest.mark.parametrize('data,name,mime,result', [
    (b'', 'empty.png','image/png',422),
    (b'not an image','malformed.png','image/png',422),
    (b'not a PDF','wrong.pdf','image/png',415),
    (b'not permitted','unsupported.txt','text/plain',415),
    (b'bad display name','../name.png','image/png',422),
])
def test_upload_returns_bounded_portable_errors(subjects,data,name,mime,result):
    api, service, _ = subjects
    reply = send(api,data,name=name,mime=mime)
    assert reply.status_code == result, reply.text
    assert not list((service.root/'workspace-materials').glob('.upload-*'))
    assert api.get(BASE).json()['items'] == []


def test_media_origin_and_streamed_total_size_guards(subjects,monkeypatch):
    from backend.api import owned_resources
    api, _, _ = subjects
    assert api.post(BASE,headers={'Idempotency-Key':'bad'},json={}).status_code == 415
    assert api.post(BASE,headers={'Idempotency-Key':'bad','Origin':'https://foreign.invalid'},
                    files={'file':('x.png',png(),'image/png')}).status_code == 403
    monkeypatch.setattr(owned_resources,'MAX_UPLOAD',16)
    # Omit Content-Length to exercise actual received bytes, not header trust.
    boundary='synthetic'
    chunks=(b'--synthetic\r\nContent-Disposition: form-data; name="file"; filename="x.png"\r\nContent-Type: image/png\r\n\r\n',
            b'x'*65536, b'\r\n--synthetic--\r\n')
    reply=api.post(BASE,headers={'Idempotency-Key':'overflow','Content-Type':f'multipart/form-data; boundary={boundary}'},
                   content=iter(chunks))
    assert reply.status_code == 413, reply.text


def test_upload_retries_and_atomic_delete(subjects):
    api, service, factory = subjects
    data=png()
    item=send(api,data).json()
    assert send(api,data).json() == item
    assert send(api,data,key='same-content').json() == item
    assert send(api,data,key='upload',name='changed.png').status_code==409
    target=BASE+'/'+item['id']
    for _ in range(2):
        assert api.request('DELETE',target,json={'request_id':'delete'}).status_code==204
    assert api.get(target).status_code==404
    assert not list((service.root/'workspace-materials').iterdir())
    with factory() as db:
        assert db.get(Material,item['id']) is None
    assert send(api,data).status_code==404  # Prior receipt cannot recreate a deleted row.


def test_commit_failure_rolls_back_and_drops_unreferenced_file(subjects,monkeypatch):
    api, service, factory = subjects
    original=service._receipt
    def fail(db, *args):
        result=original(db,*args)
        if len(args)==4:
            raise RuntimeError('sensitive diagnostic')
        return result
    monkeypatch.setattr(service,'_receipt',fail)
    response=send(api,png())
    assert response.status_code==500 and 'diagnostic' not in response.text
    assert not list((service.root/'workspace-materials').iterdir())
    with factory() as db:
        assert not list(db.scalars(select(Material).where(Material.subject_id=='c')))
    monkeypatch.setattr(service,'_receipt',original)
    assert send(api,png()).status_code==201


def test_missing_artifact_and_indexed_deletion_are_explicit(subjects):
    api, service, factory = subjects
    item=send(api,png()).json()
    target=BASE+'/'+item['id']
    with factory.begin() as db:
        row=db.get(Material,item['id'])
        db.add(SubjectChunk(id='synthetic-chunk',subject_id='c',material_id=row.id,chunk_index=0,text='synthetic'))
    reply=api.request('DELETE',target,json={'request_id':'not-authorized-cascade'})
    assert reply.status_code==409 and reply.json()['code']=='RESOURCE_HAS_DERIVATIVES'
    with factory() as db:
        assert db.get(SubjectChunk,'synthetic-chunk')
    (service.root/'workspace-materials'/(item['id']+'.png')).unlink()
    assert api.get(target+'/content').json()['code']=='ARTIFACT_MISSING'



def test_partial_file_cleanup_has_a_durable_same_request_retry(subjects,monkeypatch):
    from pathlib import Path
    api, service, _ = subjects
    item=send(api,png()).json()
    target=BASE+'/'+item['id']
    path=service.root/'workspace-materials'/(item['id']+'.png')
    unlink=Path.unlink
    def blocked(self,*args,**kwargs):
        if self==path:
            raise PermissionError('synthetic file lock')
        return unlink(self,*args,**kwargs)
    monkeypatch.setattr(Path,'unlink',blocked)
    response=api.request('DELETE',target,json={'request_id':'cleanup'})
    assert response.status_code==409 and response.json()['code']=='RESOURCE_CLEANUP_PENDING'
    assert api.get(target).status_code==404 and path.is_file()
    monkeypatch.setattr(Path,'unlink',unlink)
    assert api.request('DELETE',target,json={'request_id':'cleanup'}).status_code==204
    assert not path.exists()


def test_opt_in_resource_picker_pdf_viewer_and_delete_use_the_api(subjects,monkeypatch,tmp_path):
    import time
    from types import SimpleNamespace
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication
    from app.ui.views import subject_detail_view as ui
    from app.workers.workspace_client import WorkspaceClient
    from shared.contracts.graph_contracts import GraphSnapshot

    qt = QApplication.instance() or QApplication([])
    api, service, _ = subjects
    settings = {'KESTREL_API_ACTOR_ID':'actor','KESTREL_DATA_ROOT':str(service.root)}
    monkeypatch.setattr(ui, 'get_subject_details',
        lambda subject_id, owner_id=None: SimpleNamespace(notebooks=[],videos=[]) if owner_id=='actor' else None)
    monkeypatch.setattr(ui.GraphQueryService,'get_subject_snapshot',
        lambda self,sid:GraphSnapshot(scope='SUBJECT',scope_id=sid,revision=1,nodes=[],edges=[]))
    monkeypatch.setattr(ui.QMessageBox, 'warning', lambda *args: pytest.fail(str(args[2])))
    monkeypatch.setattr(ui.QMessageBox, 'question', lambda *_: ui.QMessageBox.StandardButton.Yes)
    source=tmp_path/'synthetic.pdf'
    source.write_bytes(pdf())
    monkeypatch.setattr(ui.QFileDialog,'getOpenFileNames',lambda *_:([str(source)],'PDF'))
    def bridge(self,method,route,body=None,*,extra_headers=None,binary=False):
        kwargs={'headers':extra_headers or {}}
        if isinstance(body,bytes):
            kwargs['content']=body
        elif body is not None:
            kwargs['json']=body
        r=api.request(method,'/api/v1/'+route,**kwargs)
        assert r.is_success, r.text
        return r.content if binary else (None if r.status_code==204 else r.json())
    monkeypatch.setattr(WorkspaceClient,'_request',bridge)
    view=ui.SubjectDetailView()
    view.workspace=WorkspaceClient('actor',settings)
    opened=[]
    view.open_pdf_in_viewer.connect(opened.append)
    def finish():
        deadline=time.monotonic()+8
        while view._workspace_job is not None and time.monotonic()<deadline:
            QTest.qWait(10)
        assert view._workspace_job is None
    try:
        view.load_subject('c')
        finish()
        assert view.lbl_title.text()=='Gamma'
        view._on_upload_material()
        finish()
        row=view._cached_subject.materials[0]
        assert row.ingestion_status=='STORED'
        view._on_open_material(row.id)
        finish()
        assert len(opened)==1 and __import__('pathlib').Path(opened[0]).read_bytes()==source.read_bytes()
        view._on_delete_material(row.id)
        finish()
        assert view._cached_subject.materials==[]
    finally:
        finish()
        view.close()
        if view._download_cache is not None:
            view._download_cache.cleanup()
