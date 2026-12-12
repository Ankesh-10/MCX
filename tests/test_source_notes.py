"""Completeness checks for the data notes in docs/sources/ (no network).

Each note must have the same seven sections, carry the framing line, and point
to a committed fixture and a sha256. The MCX notes must state the facts that the
live capture showed.
"""

import re

from mcx_research import FRAMING_LINE
from mcx_research.paths import ROOT

NOTES_DIR = ROOT / "docs" / "sources"
SOURCE_NOTES = [
    "mcx_spot.md",
    "mcx_bhavcopy.md",
    "yahoo.md",
    "google_news.md",
    "rbi_rss.md",
    "pib_rss.md",
    "sebi_rss.md",
]
REQUIRED_SECTIONS = [
    "Columns",
    "Units",
    "Earliest date",
    "Rows per day",
    "Quirks",
    "How to refetch",
    "Raw sample",
]
PAST_DATE_LINE = re.compile(
    r"^Past-date bhavcopy:\s*(works|does not work|blocked, untested|untested)\b",
    re.MULTILINE,
)


def _existing_notes():
    return [NOTES_DIR / name for name in SOURCE_NOTES if (NOTES_DIR / name).exists()]


def _sections(text):
    """Map each '## ' heading to the lines under it, up to the next heading."""
    sections = {}
    current = None
    for line in text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            sections[current] = []
        elif current is not None:
            sections[current].append(line)
    return sections


def test_every_source_has_a_note():
    missing = [n for n in SOURCE_NOTES + ["README.md"] if not (NOTES_DIR / n).exists()]
    assert missing == []


def test_required_sections():
    for note in _existing_notes():
        sections = _sections(note.read_text(encoding="utf-8"))
        for name in REQUIRED_SECTIONS:
            assert name in sections, f"{note.name}: missing section '{name}'"
            body = [ln for ln in sections[name] if ln.strip()]
            assert body, f"{note.name}: section '{name}' is empty"
        order = [h for h in sections if h in REQUIRED_SECTIONS]
        assert order == REQUIRED_SECTIONS, f"{note.name}: sections out of order: {order}"


def test_framing_line():
    files = _existing_notes()
    readme = NOTES_DIR / "README.md"
    if readme.exists():
        files.append(readme)
    for note in files:
        assert FRAMING_LINE in note.read_text(encoding="utf-8"), note.name


def test_mcx_spot_facts():
    note = NOTES_DIR / "mcx_spot.md"
    text = note.read_text(encoding="utf-8")
    for needle in ("2019-03-01", "2021-03-01", "THANE", "RAIPUR", "UTC"):
        assert needle in text, f"mcx_spot.md lacks {needle}"
    assert any("one price" in line for line in text.splitlines())


def test_mcx_bhavcopy_facts():
    note = NOTES_DIR / "mcx_bhavcopy.md"
    text = note.read_text(encoding="utf-8")
    for needle in ("GetDateWiseBhavCopy", "ALUMINI", "ALUMINIUM", "MM/DD/YYYY"):
        assert needle in text, f"mcx_bhavcopy.md lacks {needle}"
    assert PAST_DATE_LINE.search(text), "no valid 'Past-date bhavcopy:' line"


def test_raw_sample_points_to_fixture():
    for note in _existing_notes():
        sections = _sections(note.read_text(encoding="utf-8"))
        raw = "\n".join(sections.get("Raw sample", []))
        paths = re.findall(r"tests/fixtures/[A-Za-z0-9_./-]+", raw)
        assert paths, f"{note.name}: Raw sample names no tests/fixtures/ path"
        for rel in paths:
            assert (ROOT / rel).is_file(), f"{note.name}: {rel} does not exist"
        assert re.search(r"\b[0-9a-f]{64}\b", raw), f"{note.name}: no sha256 in Raw sample"


def test_readme_records_policies():
    text = (NOTES_DIR / "README.md").read_text(encoding="utf-8")
    for needle in ("N1", "N4", "mcx-data 1.2.0"):
        assert needle in text, f"README.md lacks {needle}"
    for name in SOURCE_NOTES:
        assert f"]({name})" in text, f"README.md has no link to {name}"
