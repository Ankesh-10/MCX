"""Static scan: no test names the live database or opens the database by its default path.

The conftest redirect protects runtime; this scan stops the mistake being written.
"""

import re
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent

# The database file named as a quoted string or path part. The module import
# `from mcx_research.db import connect` has no quote or slash next to it.
NAME_RE = re.compile(r"""["'/\\]mcx_research\.db|mcx_research\.db["']""")

# connect() with the default path, or with DB_PATH. A method call such as
# deps.connect() is not matched; the conftest redirect covers it.
CONNECT_RES = (
    re.compile(r"(?<![\w.])connect\(\s*\)"),
    re.compile(r"\bdb\.connect\(\s*\)"),
    re.compile(r"connect\(\s*(paths\.)?DB_PATH"),
)

# Files that may name the file or call connect() on purpose.
NEVER_SCANNED = {"conftest.py", "test_no_live_db.py"}
NAME_ALLOWED = {
    "test_skeleton.py": "compares the constant, never opens it",
    "test_calendar.py": "asserts the analysis modules never name it, never opens it",
}


def find_live_db_references(text: str, *, check_name: bool = True) -> list[tuple[int, str]]:
    """Return (line number, line) for every line that names or opens the live database."""
    found = []
    for number, line in enumerate(text.splitlines(), start=1):
        if check_name and NAME_RE.search(line):
            found.append((number, line.strip()))
        elif any(rx.search(line) for rx in CONNECT_RES):
            found.append((number, line.strip()))
    return found


def test_no_test_names_the_live_database():
    problems = []
    for file in sorted(TESTS_DIR.glob("*.py")):
        if file.name in NEVER_SCANNED:
            continue
        text = file.read_text(encoding="utf-8")
        hits = find_live_db_references(text, check_name=file.name not in NAME_ALLOWED)
        problems.extend(f"{file.name}:{number}: {line}" for number, line in hits)
    assert not problems, "tests must not reach the live database:\n" + "\n".join(problems)


def test_scanner_catches_a_bad_line():
    assert find_live_db_references("conn = connect()")
    assert find_live_db_references("conn = db.connect( )")
    assert find_live_db_references("conn = connect(DB_PATH)")
    assert find_live_db_references("conn = connect(paths.DB_PATH)")
    assert find_live_db_references("p = Path('data/mcx_research.db')")
    assert find_live_db_references('p = "mcx_research.db"')


def test_scanner_ignores_safe_lines():
    assert not find_live_db_references("from mcx_research.db import connect")
    assert not find_live_db_references("conn = connect(tmp_path / 't.db')")
    assert not find_live_db_references("conn = sqlite3.connect(path)")
    assert not find_live_db_references("conn = deps.connect()")
