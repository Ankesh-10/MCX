"""Atomic gzip archive of raw fetched bytes under data/raw (D-05).

The raw page is saved before any parsing so a parser bug never loses a day that cannot be
fetched again. The file name is built only from generated values (the UTC time and random
hex), never from anything in the response, so it cannot be steered into another folder
(T-02-28). The write goes to a temp file in the same folder and is moved into place with an
atomic rename, so a crash never leaves a half-written archive under the final name.

No SQL here. Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import gzip
import hashlib
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

from mcx_research.paths import RAW_DIR


def save_gz(
    data: bytes,
    *,
    root: Path = RAW_DIR,
    subdir: str = "mcx_bhavcopy",
    stem: str = "bhavcopy_page",
    suffix: str = ".html.gz",
    now: datetime | None = None,
) -> tuple[str, str]:
    """Write data gzipped to root/subdir/YYYY-MM/<stem>_<UTC time>_<6 hex><suffix>.

    Returns (path relative to root with "/" separators, sha256 hex of the compressed bytes).
    subdir, stem and suffix are code constants of the caller, not response content.
    """
    moment = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    folder = root / subdir / moment.strftime("%Y-%m")
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{stem}_{moment.strftime('%Y%m%dT%H%M%S')}_{secrets.token_hex(3)}{suffix}"
    path = folder / name
    compressed = gzip.compress(data, compresslevel=6, mtime=0)
    temp = folder / (name + ".tmp")
    try:
        temp.write_bytes(compressed)
        os.replace(temp, path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    return path.relative_to(root).as_posix(), hashlib.sha256(compressed).hexdigest()
