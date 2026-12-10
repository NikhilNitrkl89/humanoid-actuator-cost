"""Checks of the Journal of Engineering Design version (src/build_jed_package.py) against the journal's rules:
word, abstract and keyword limits, double-anonymous review, required statements and citations.
The manuscript-dependent checks need paper/manuscript_jed.tex, written by the build script."""
import re
import zipfile
from pathlib import Path

import pytest

from src import build_jed_package as jed
from src.build_submission_package import macros

REPO = Path(__file__).resolve().parent.parent
PAPER = REPO / "paper"
OUT = REPO / "submission_jed"
MS = PAPER / "manuscript_jed.tex"
needs_build = pytest.mark.skipif(not MS.exists(), reason="run src/build_jed_package.py first")


def test_abstract_and_keywords_within_jed_limits():
    t = jed.jed_text()
    n = jed.plain_words(t["JEDAbstract"], macros())
    assert 150 <= n <= jed.ABSTRACT_LIMIT, f"abstract has {n} words (JED limit {jed.ABSTRACT_LIMIT})"
    kws = [k.strip() for k in t["JEDKeywords"].split(";") if k.strip()]
    assert jed.KEYWORDS_RANGE[0] <= len(kws) <= jed.KEYWORDS_RANGE[1], kws


def test_abstract_has_no_citations_or_unexpanded_macros():
    a = jed.jed_text()["JEDAbstract"]
    assert "\\cite" not in a
    m = macros()
    unknown = [x for x in re.findall(r"\\([A-Z][A-Za-z]+)", a) if x not in m]
    assert not unknown, f"abstract uses undefined macros {unknown}"


def test_natbib_conversion_keeps_non_author_words():
    s = jed.to_natbib("Following Hemsen et al.~\\cite{hemsen2023pmsm} and Field et al.~\\cite{field2007process}, "
                      "THK, HIWIN and Leaderdrive~\\cite{filings_2025} (x~\\cite{bls_eia_2026}).")
    assert "Following \\citet{hemsen2023pmsm}" in s and "and \\citet{field2007process}" in s
    assert "HIWIN and Leaderdrive~\\citep{filings_2025}" in s
    assert "; \\citealp{bls_eia_2026})" in s
    assert "\\cite{" not in s


@needs_build
def test_generated_manuscript_in_sync_with_sources():
    assert MS.read_text(encoding="utf-8") == jed.build_manuscript_tex(), \
        "paper/manuscript_jed.tex is stale: rerun src/build_jed_package.py"


@needs_build
def test_shared_sections_are_unchanged_except_citations():
    """Methods to Results and the Appendix match paper/manuscript.tex once citations, and up to two capitalised
    words (author names) written before them, are removed; and no author name is printed twice."""
    def norm(s: str) -> str:
        s = re.sub(r"(?m)^%.*$", "", s)
        s = re.sub(r";?\s*(?:[A-Z][\w\-]+ ){0,2}(?:et al\.|and [A-Z][\w\-]+)?~?\\cite[a-z]*\{[^}]*\}", "", s)
        return re.sub(r"\s+", " ", s).strip()

    def cut(s: str, a: str, b: str) -> str:
        return s[s.index(a): s.index(b)]

    src = (PAPER / "manuscript.tex").read_text(encoding="utf-8")
    out = MS.read_text(encoding="utf-8")
    assert norm(cut(src, "\\section{Methods}", "\\section{Discussion}")) == \
        norm(cut(out, "\\section{Methods}", "\\section{Discussion}"))
    assert norm(cut(src, "\\appendix", "\\section*{CRediT")) == norm(cut(out, "\\appendix", "\\end{document}"))
    dup = [mm.group(0) for mm in re.finditer(r"([A-Z][\w\-]+) (?:et al\.|and [A-Z][\w\-]+)~?\\cite[tp]\{([^},]*)\}", out)
           if mm.group(2).lower().startswith(mm.group(1).lower())]
    assert not dup, f"author names printed twice: {dup}"


@needs_build
def test_word_count_within_research_letter_limit():
    counts = dict(re.findall(r"\\newcommand\{\\JED(?:Words|Num)(\w+)\}\{([\d,]+)\}",
                             (PAPER / "jed_counts.tex").read_text(encoding="utf-8")))
    assert int(counts["Total"].replace(",", "")) <= jed.WORD_LIMIT
    assert int(counts["Abstract"]) <= jed.ABSTRACT_LIMIT
    tex = MS.read_text(encoding="utf-8")
    assert int(counts["Figures"]) == len(re.findall(r"\\includegraphics", tex))


@needs_build
def test_required_statements_present():
    tex = MS.read_text(encoding="utf-8")
    for head in ("Disclosure statement", "Funding", "Declaration of generative AI use", "Data availability statement"):
        assert f"\\section*{{{head}}}" in tex, head
    ai = jed.jed_text()["JEDAIStatement"]
    for tool in ("Antigravity", "Gemini 4 Neon", "Claude Code", "Claude Opus 5.5"):
        assert tool in ai
    assert "to be completed" not in ai
    assert "responsibility" in ai
    assert "no competing interests" in jed.jed_text()["JEDDisclosure"]
    assert "funding" in jed.jed_text()["JEDFunding"].lower()


@needs_build
def test_manuscript_and_supplement_sources_are_anonymous():
    for p in (MS, PAPER / "supplementary_material_anonymised.tex", PAPER / "jed" / "introduction.tex",
              PAPER / "jed" / "discussion.tex", PAPER / "jed" / "front.tex"):
        low = p.read_text(encoding="utf-8").lower()
        hits = [w for w in jed.IDENTIFYING if w in low]
        assert not hits, f"{p.name} contains {hits}"
    tex = MS.read_text(encoding="utf-8")
    assert "zenodo" not in tex.lower() and "github" not in tex.lower(), "repository link would reveal the authors"
    assert "pdfauthor={}" in tex


@needs_build
def test_all_citations_resolve():
    bib = (PAPER / "references.bib").read_text(encoding="utf-8")
    keys = set(re.findall(r"@\w+\{([^,\s]+),", bib))
    tex = MS.read_text(encoding="utf-8")
    cited = {k.strip() for g in re.findall(r"\\cite(?:t|p|alp)?\{([^}]+)\}", tex) for k in g.split(",")}
    assert cited and cited <= keys, sorted(cited - keys)
    assert "\\cite{" not in tex, "numeric \\cite left in the author-date manuscript"
    log_path = PAPER / "manuscript_jed.log"  # absent in a fresh clone until the manuscript is compiled
    if log_path.exists():
        log = log_path.read_text(encoding="latin-1")
        assert not re.search(r"Citation `[^']+' .*undefined|Reference `[^']+' .*undefined|Undefined control", log)


def test_image_descriptions_fill_and_cover_every_main_figure():
    s = jed.image_descriptions(macros())
    for stem in jed.MAIN_FIGS:
        assert f"({stem})" in s, stem
    assert not re.search(r"\{[A-Z][A-Za-z]+\}", s)


@pytest.mark.skipif(not (OUT / "code_and_data_anonymised.zip").exists(), reason="package not built")
def test_review_archives_are_anonymous():
    for name in ("code_and_data_anonymised.zip", "latex_source_anonymised.zip"):
        with zipfile.ZipFile(OUT / name) as z:
            for info in z.infolist():
                data = z.read(info).lower()
                hits = [w for w in jed.IDENTIFYING if w.encode() in data]
                assert not hits, f"{name}:{info.filename} contains {hits}"
            if name.startswith("code"):
                names = z.namelist()
                assert any(n.endswith("run_review.sh") for n in names)
                assert not any("datasheets/" in n or "literature_pdfs/" in n for n in names)


NAMED = PAPER / "manuscript_jed_named.tex"


@pytest.mark.skipif(not NAMED.exists(), reason="run src/build_jed_package.py first")
def test_named_manuscript_in_sync_and_carries_author_details():
    named = NAMED.read_text(encoding="utf-8")
    assert named == jed.build_manuscript_tex(named=True), "manuscript_jed_named.tex is stale"
    for s in ("Nikhil Kumar", "Nilesh Kumar", "Sunnyvale", "San Jose", "Author contributions (CRediT)",
              "10.5281/zenodo.25072089", "github.com/NikhilNitrkl89/humanoid-actuator-cost"):
        assert s in named, s
    assert "Anonymised manuscript" not in named


@pytest.mark.skipif(not NAMED.exists(), reason="run src/build_jed_package.py first")
def test_named_and_anonymous_copies_differ_only_in_author_details():
    anon, named = MS.read_text(encoding="utf-8"), NAMED.read_text(encoding="utf-8")

    def cut(s: str, a: str, b: str) -> str:
        return s[s.index(a): s.index(b)]

    assert cut(anon, "\\begin{abstract}", "\\section*{Disclosure statement}") == \
        cut(named, "\\begin{abstract}", "\\section*{Author contributions (CRediT)}")
    assert cut(anon, "\\section*{Disclosure statement}", "\\section*{Data availability statement}") == \
        cut(named, "\\section*{Disclosure statement}", "\\section*{Data availability statement}")
    assert anon[anon.index("{\\singlespacing"):] == named[named.index("{\\singlespacing"):]


def test_portal_fields_fit_the_portal_limits():
    s = jed.portal_fields(macros())  # raises if a limit is exceeded
    blocks = re.findall(r"```text\n(.*?)\n```", s, re.S)
    title, head, abstract = blocks
    assert max(jed.portal_word_counts(title)) <= jed.PORTAL_TITLE_WORDS
    assert len(head) <= jed.PORTAL_RUNNING_HEAD_CHARS
    assert max(jed.portal_word_counts(abstract)) <= jed.ABSTRACT_LIMIT
    assert not re.search(r"[\\{}$]", title + head + abstract)
