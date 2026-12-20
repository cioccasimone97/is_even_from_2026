"""Advisory lock released by the operating system on process exit."""
import os
from contextlib import contextmanager


@contextmanager
def exclusive(root):
    with (root / ".parity.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("Cannot acquire parity generator lock") from exc
        yield
