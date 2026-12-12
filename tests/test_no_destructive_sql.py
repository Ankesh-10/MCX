"""Static scan: destructive SQL cannot enter src/ without a red test (D-03, D-04).

Scans string literals in src/**/*.py (docstrings excluded) and every
src/**/migrations/*.sql (comments stripped). Tests are not scanned, so the
guard tests may still issue destructive statements on purpose.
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


def _string_literals(path: Path) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    skip = _docstring_nodes(tree)
    found = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in skip
        ):
            found.append((node.lineno, node.value))
    return found


def _strip_sql_comment(line: str) -> str:
    return re.sub(r"--.*$", "", line)


def _scan(label: str, lineno: int, text: str, hits: list[str]) -> None:
    for offset, line in enumerate(text.splitlines() or [text]):
        for name, pattern in DESTRUCTIVE.items():
            match = pattern.search(line)
            if match:
                hits.append(f"{label}:{lineno + offset}: {name}: {match.group(0)!r}")


def test_no_destructive_sql_in_src():
    hits: list[str] = []
    for path in _py_files():
        rel = path.relative_to(ROOT).as_posix()
        for lineno, text in _string_literals(path):
            _scan(rel, lineno, text, hits)
    for path in _sql_files():
        rel = path.relative_to(ROOT).as_posix()
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            _scan(rel, lineno, _strip_sql_comment(line), hits)
    assert not hits, "destructive SQL found:\n" + "\n".join(hits)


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
