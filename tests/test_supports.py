"""Language support matrix: docs/languages/<lang>/SUPPORTS.md is the spec.

Each SUPPORTS.md row marked as supported names an index kind (sym:<kind> or
ref:<kind>). This test indexes the matching fixture under
tests/fixtures/languages/<lang>/ and asserts every such kind is produced, so
the docs cannot claim more than the extractor delivers.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

from privrepomap.index import Index

REPO = Path(__file__).resolve().parents[1]
FIXTURES = REPO / "tests" / "fixtures" / "languages"
DOCS = REPO / "docs" / "languages"
LANGS = ["swift", "gdscript", "python", "javascript", "c", "cpp"]
SUPPORTED = "✅"
_ROW = re.compile(
    r"^\|\s*(?P<feature>[^|]+?)\s*\|\s*(?P<status>[^|]*?)\s*\|\s*\x60(?P<kind>(?:sym|ref):\w+)\x60")


def _claims(lang: str):
    text = (DOCS / lang / "SUPPORTS.md").read_text(encoding="utf-8")
    for line in text.splitlines():
        m = _ROW.match(line)
        if m and SUPPORTED in m.group("status"):
            yield m.group("feature"), m.group("kind")


@pytest.fixture(scope="module")
def indexes(tmp_path_factory):
    out = {}
    for lang in LANGS:
        dst = tmp_path_factory.mktemp(lang) / "repo"
        shutil.copytree(FIXTURES / lang, dst)
        ix = Index(str(dst))
        ix.refresh(full=True)
        out[lang] = ix
    yield out
    for ix in out.values():
        ix.close()


@pytest.mark.parametrize("lang", LANGS)
def test_supports_doc_matches_extractor(lang, indexes):
    ix = indexes[lang]
    sym_kinds = {k for (k,) in ix.conn.execute("SELECT DISTINCT kind FROM symbols")}
    ref_kinds = {k for (k,) in ix.conn.execute("SELECT DISTINCT kind FROM refs")}
    claims = list(_claims(lang))
    assert len(claims) >= 4, f"too few supported rows parsed from {lang} SUPPORTS.md"
    missing = []
    for feature, kind in claims:
        table, k = kind.split(":")
        have = sym_kinds if table == "sym" else ref_kinds
        if k not in have:
            missing.append(f"{feature} ({kind})")
    assert not missing, f"{lang}: documented as supported but not extracted: {missing}"


def test_every_documented_language_has_a_fixture():
    for lang in LANGS:
        assert (FIXTURES / lang).is_dir()
        assert (DOCS / lang / "SUPPORTS.md").is_file()
