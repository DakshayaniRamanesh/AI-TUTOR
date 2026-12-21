"""Nonblocking OS lock for a trusted local process sharing a filesystem."""
from contextlib import contextmanager
import os


class FileLockError(Exception):
    pass


@contextmanager
def exclusive_file_lock(path):
    try:
        handle = path.open('a+b')
    except OSError as error:
        raise FileLockError() from error
    with handle:
        try:
            handle.seek(0)
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise FileLockError() from error
        yield
