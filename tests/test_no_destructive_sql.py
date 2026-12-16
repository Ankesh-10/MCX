"""Static scan: destructive SQL cannot enter src/ without a red test (D-03, D-04).

Scans string literals in src/**/*.py (docstrings excluded) and every
src/**/migrations/*.sql (comments stripped). Each literal or migration is scanned
as a whole text, so a statement split over several lines (DELETE, newline, FROM x) is
caught, and `"DELETE " + "FROM x"` concatenations of string constants are joined
and scanned too (WR-07). Migration statement bodies may not contain UPDATE or
DELETE at all. Tests are not scanned, so the guard tests may still issue
destructive statements on purpose.
"""

import ast
import re
from pathlib import Path

from mcx_research.db import load_migrations
from mcx_research.paths import ROOT

SRC = ROOT / "src"

DESTRUCTIVE = {
    "DELETE FROM": re.compile(r"\bDELETE\s+FROM\b", re.IGNORECASE),
    "DROP": re.compile(r"\bDROP\s+(TABLE|INDEX|TRIGGER|VIEW|COLUMN)\b", re.IGNORECASE),
    "TRUNCATE": re.compile(r"\bTRUNCATE\b", re.IGNORECASE),
    "REPLACE INTO": re.compile(r"\bREPLACE\s+INTO\b", re.IGNORECASE),
    "OR REPLACE": re.compile(r"\bOR\s+REPLACE\b", re.IGNORECASE),
    "RENAME": re.compile(r"\bRENAME\s+(TO|COLUMN)\b", re.IGNORECASE),
    "ALTER TABLE .. DROP": re.compile(r"\bALTER\s+TABLE\s+\S+\s+DROP\b", re.IGNORECASE),
}

ADDITIVE_PREFIX = re.compile(
    r"^\s*(CREATE\s+(UNIQUE\s+)?(TABLE|INDEX|TRIGGER|VIEW)\b"
    r"|ALTER\s+TABLE\s+\S+\s+ADD\s+COLUMN\b"
    r"|INSERT\s+INTO\b)",
    re.IGNORECASE,
)


def _py_files() -> list[Path]:
    return sorted(SRC.rglob("*.py"))


def _sql_files() -> list[Path]:
    return sorted(SRC.rglob("migrations/*.sql"))


def _docstring_nodes(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            body = node.body
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                ids.add(id(body[0].value))
    return ids


def _flatten_concat(node: ast.AST) -> str:
    """Join the string pieces of a `+` chain or f-string; anything else is '?'."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _flatten_concat(node.left) + _flatten_concat(node.right)
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(_flatten_concat(v) for v in node.values)
    return "?"


def _literals_from_source(source: str, filename: str = "<source>") -> list[tuple[int, str]]:
    """Every string a module can build from literals: each constant, each `+`
    concatenation of constants, and each f-string (placeholders become '?')."""
    tree = ast.parse(source, filename=filename)
    skip = _docstring_nodes(tree)
    found = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in skip
        ):
            found.append((node.lineno, node.value))
        elif isinstance(node, ast.JoinedStr) or (
            isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add)
        ):
            joined = _flatten_concat(node)
            if joined != "?":
                found.append((node.lineno, joined))
    return found


def _string_literals(path: Path) -> list[tuple[int, str]]:
    return _literals_from_source(path.read_text(encoding="utf-8"), str(path))


def _strip_sql_comments(text: str) -> str:
    """Drop `--` line comments, keeping the newlines so line numbers still match."""
    return re.sub(r"--[^\n]*", "", text)


def _scan(label: str, lineno: int, text: str, hits: list[str]) -> None:
    """Scan the whole text (not line by line): the patterns use \\s+, which spans
    newlines. The reported line is the one where the match starts."""
    for name, pattern in DESTRUCTIVE.items():
        for match in pattern.finditer(text):
            line = lineno + text.count("\n", 0, match.start())
            hits.append(f"{label}:{line}: {name}: {match.group(0)!r}")


# A trigger's event clause names UPDATE/DELETE as the event it guards
# (BEFORE DELETE ON events). That is the guard design, not a statement in the
# body, so exactly this clause is removed before the body check. Nothing else is
# allow-listed: a body or WHEN condition containing UPDATE or DELETE fails.
_TRIGGER_EVENT_CLAUSE = re.compile(
    r"\b(?:BEFORE|AFTER|INSTEAD\s+OF)\s+(?:DELETE|INSERT|UPDATE(?:\s+OF\s+[\w\s,]+?)?)\s+ON\b",
    re.IGNORECASE,
)
_SQL_STRING = re.compile(r"'(?:[^']|'')*'")
_CREATE_TRIGGER = re.compile(r"^\s*CREATE\s+TRIGGER\b", re.IGNORECASE)
_UPDATE_OR_DELETE = re.compile(r"\b(UPDATE|DELETE)\b", re.IGNORECASE)


def find_write_keywords(statement: str) -> list[str]:
    """UPDATE/DELETE keywords in a migration statement, outside string literals and
    outside a trigger's own event clause."""
    code = _SQL_STRING.sub("''", _strip_sql_comments(statement))
    if _CREATE_TRIGGER.match(code):
        code = _TRIGGER_EVENT_CLAUSE.sub(" ", code, count=1)
    return [m.group(1).upper() for m in _UPDATE_OR_DELETE.finditer(code)]


def test_no_destructive_sql_in_src():
    hits: list[str] = []
    for path in _py_files():
        rel = path.relative_to(ROOT).as_posix()
        for lineno, text in _string_literals(path):
            _scan(rel, lineno, text, hits)
    for path in _sql_files():
        rel = path.relative_to(ROOT).as_posix()
        _scan(rel, 1, _strip_sql_comments(path.read_text(encoding="utf-8")), hits)
    assert not hits, "destructive SQL found:\n" + "\n".join(hits)


def test_migration_bodies_have_no_update_or_delete():
    bad = []
    for migration in load_migrations():
        for statement in migration.statements:
            for keyword in find_write_keywords(statement):
                head = _strip_sql_comments(statement).split()[:3]
                bad.append(f"{migration.name}: {keyword} in {' '.join(head)} ...")
    assert not bad, "UPDATE/DELETE inside migration statements:\n" + "\n".join(bad)


def test_scan_catches_multiline_and_concatenated_statements():
    hits: list[str] = []
    _scan("fixture", 10, "DELETE\nFROM events", hits)
    assert hits == ["fixture:10: DELETE FROM: 'DELETE\\nFROM'"]

    triple = 'sql = """\n    SELECT 1;\n    DELETE\n      FROM events\n"""\n'
    literals = _literals_from_source(triple)
    hits = []
    for lineno, text in literals:
        _scan("fixture.py", lineno, text, hits)
    assert len(hits) == 1 and hits[0].startswith("fixture.py:3: DELETE FROM")

    concatenated = 'q = "DELETE " + "FROM events"\nr = f"DROP " "TABLE {t}"\n'
    hits = []
    for lineno, text in _literals_from_source(concatenated):
        _scan("fixture.py", lineno, text, hits)
    assert any("DELETE FROM" in h for h in hits)
    assert any("DROP" in h for h in hits)

    # A comment is not code; a multi-line statement in a .sql text is.
    sql = "-- DELETE FROM events (old)\nCREATE TABLE t (a);\nDELETE\nFROM t;\n"
    hits = []
    _scan("m.sql", 1, _strip_sql_comments(sql), hits)
    assert len(hits) == 1 and hits[0].startswith("m.sql:3: DELETE FROM")


def test_migration_body_check_flags_bodies_but_not_event_clauses():
    guard = (
        "CREATE TRIGGER g BEFORE UPDATE OF a, b ON t\n"
        "WHEN NEW.a IS NOT OLD.a\n"
        "BEGIN SELECT RAISE(ABORT, 'rows are never deleted or UPDATE d'); END;"
    )
    delete_guard = "CREATE TRIGGER d BEFORE DELETE ON t BEGIN SELECT RAISE(ABORT, 'no'); END;"
    assert find_write_keywords(guard) == []
    assert find_write_keywords(delete_guard) == []
    body = "CREATE TRIGGER x AFTER INSERT ON t BEGIN\n  UPDATE t SET a = 1;\nEND;"
    assert find_write_keywords(body) == ["UPDATE"]
    multiline = "CREATE TRIGGER y AFTER INSERT ON t BEGIN\n  DELETE\n  FROM t;\nEND;"
    assert find_write_keywords(multiline) == ["DELETE"]
    assert find_write_keywords("CREATE TABLE u (a); -- UPDATE later") == []
    # The event clause of a second trigger-looking statement is not special-cased.
    assert find_write_keywords("INSERT INTO t SELECT 1 WHERE 1 UPDATE 2") == ["UPDATE"]


def test_no_replace_or_script_calls_in_src():
    replace_call = re.compile(r"if_exists\s*=\s*[\"']replace[\"']")
    script_call = re.compile(r"\.executescript\s*\(")
    hits = []
    for path in _py_files():
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(ROOT).as_posix()
        for lineno, line in enumerate(text.splitlines(), 1):
            if replace_call.search(line):
                hits.append(f"{rel}:{lineno}: to_sql if_exists='replace'")
            if script_call.search(line):
                hits.append(f"{rel}:{lineno}: executescript call (non-atomic)")
    assert not hits, "\n".join(hits)


def test_migrations_are_additive_only():
    bad = []
    for migration in load_migrations():
        for statement in migration.statements:
            code = "\n".join(
                ln for ln in statement.splitlines() if not ln.strip().startswith("--")
            )
            if not ADDITIVE_PREFIX.match(code):
                bad.append(f"{migration.name}: {code.splitlines()[0][:80]!r}")
    assert not bad, "non-additive migration statements:\n" + "\n".join(bad)


def test_sql_only_in_store():
    allowed_file = SRC / "mcx_research" / "db.py"
    allowed_dir = SRC / "mcx_research" / "store"
    offenders = []
    for path in _py_files():
        if path == allowed_file or allowed_dir in path.parents:
            continue
        rel = path.relative_to(ROOT).as_posix()
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text, filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import) and any(
                a.name.split(".")[0] == "sqlite3" for a in node.names
            ):
                offenders.append(f"{rel}:{node.lineno}: imports sqlite3")
            if (
                isinstance(node, ast.ImportFrom)
                and (node.module or "").split(".")[0] == "sqlite3"
            ):
                offenders.append(f"{rel}:{node.lineno}: imports from sqlite3")
        for lineno, line in enumerate(text.splitlines(), 1):
            if re.search(r"\bread_sql(_query)?\s*\(", line):
                offenders.append(f"{rel}:{lineno}: pandas read_sql call")
    assert not offenders, "SQL outside db.py / store/ (D-03):\n" + "\n".join(offenders)
