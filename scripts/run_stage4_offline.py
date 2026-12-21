import os
from pathlib import Path
import socket
import sys
import sysconfig
import tempfile

sys.path.insert(0, str(Path.cwd()))
windows = {'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'TMPDIR', 'SYSTEMDRIVE', 'COMSPEC'}
for key in list(os.environ):
    if key.upper() not in windows:
        del os.environ[key]
os.environ["PATH"] = str(Path(os.environ["SYSTEMROOT"]) / "System32") if "SYSTEMROOT" in os.environ else os.defpath
os.environ.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD='1', PYTHON_DOTENV_DISABLED='1', QT_QPA_PLATFORM='offscreen')
stdlib_socket = (Path(sysconfig.get_path('stdlib')) / 'socket.py').resolve()
real_connect = socket.socket.connect

def guard(sock, address):
    frame = sys._getframe(1)
    if (frame.f_code.co_name == '_fallback_socketpair'
            and Path(frame.f_code.co_filename).resolve() == stdlib_socket
            and isinstance(address, tuple) and address[0] in {'127.0.0.1', '::1'}):
        return real_connect(sock, address)
    raise AssertionError('External connections forbidden in this synthetic test run')

def forbid(*args, **kwargs):
    raise AssertionError('External connections forbidden in this synthetic test run')

socket.socket.connect = guard
socket.socket.connect_ex = forbid
socket.create_connection = forbid

import pytest
with tempfile.TemporaryDirectory(prefix='kestrel-stage4-') as data:
    os.environ['KESTREL_DATA_ROOT'] = data
    os.environ['KESTREL_DATABASE_URL'] = 'sqlite:///' + (Path(data) / 'isolated.db').as_posix()
    try:
        result = pytest.main(sys.argv[1:])
    finally:
        # Tests may leave the shared embedded vector store cached. Release its
        # SQLite handle before Windows removes this runner's disposable root.
        vectors = sys.modules.get('backend.infrastructure.retrieval.subject_vector_store')
        if vectors is not None:
            client = vectors._LOCAL_PERSISTENT_CLIENTS.pop(str(Path(data) / 'qdrant'), None)
            if client is not None:
                client.close()
    raise SystemExit(result)
