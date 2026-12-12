"""One process may own the companion's writers or its offline maintenance."""
from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path


DATA_ROOT = Path(__file__).resolve().parents[3] / "data"


@contextmanager
def exclusive_data(root: Path):
    root.mkdir(exist_ok=True, parents=True)
    # Do not unlink the lock file: another process may already have opened its inode.
    with (root / ".companion.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("Aiko or another maintenance operation is using this data.") from exc
        yield
