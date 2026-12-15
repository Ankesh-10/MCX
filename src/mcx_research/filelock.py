"""Cross-process exclusive lock on a small sidecar file (Windows only, uses msvcrt).

The lock is one byte-range lock on byte 0 of the file. The operating system releases it when
the holding process exits or crashes, so a dead process never leaves the lock held and no
stale-lock cleanup is needed. The lock file itself is never deleted (deleting it would let two
processes lock two different files). Lock a sidecar file, not the data file: on Windows a
byte-range lock is mandatory and would block other processes from reading the locked file.

Used by the rate guard around its read-modify-write of the shared state file, and by the
update run lock.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

try:  # the project runs on Windows; the import only fails elsewhere
    import msvcrt
except ImportError:  # pragma: no cover - non-Windows
    msvcrt = None  # type: ignore[assignment]


class FileLock:
    """Exclusive lock on ``path``. ``acquire()`` returns False when it is not obtained in ``wait_s``."""

    def __init__(self, path: Path, *, wait_s: float = 0.0, poll_s: float = 0.05) -> None:
        self.path = Path(path)
        self.wait_s = wait_s
        self.poll_s = poll_s
        self._fd: int | None = None

    def acquire(self) -> bool:
        if msvcrt is None:  # pragma: no cover - non-Windows
            raise RuntimeError("FileLock needs Windows (msvcrt)")
        if self._fd is not None:
            raise RuntimeError(f"lock {self.path} is already held by this object")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT)
        deadline = time.monotonic() + self.wait_s
        while True:
            try:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            except OSError:
                if time.monotonic() >= deadline:
                    os.close(fd)
                    return False
                time.sleep(self.poll_s)
                continue
            self._fd = fd
            return True

    def release(self) -> None:
        fd, self._fd = self._fd, None
        if fd is None:
            return
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass  # closing the handle releases it anyway
        finally:
            os.close(fd)

    def __enter__(self) -> bool:
        return self.acquire()

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()
