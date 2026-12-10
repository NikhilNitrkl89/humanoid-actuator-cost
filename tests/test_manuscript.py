"""Static integrity & traceability tests for Phase 8 Manuscript (LaTeX, BibTeX, Macros, Figures)."""
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PAPER_DIR = REPO_ROOT / "paper"


def test_all_manuscript_citations_exist_in_bib():
    tex = (PAPER_DIR / "manuscript.tex").read_text(encoding="utf-8")
    bib = (PAPER_DIR / "references.bib").read_text(encoding="utf-8")
    bib_keys = set(re.findall(r"@\w+\{([^,\s]+),", bib))
    cited_groups = re.findall(r"\\cite\{([^}]+)\}", tex)
    cited_keys = {k.strip() for grp in cited_groups for k in grp.split(",")}
    assert len(cited_keys) >= 15, f"Too few citations: {len(cited_keys)}"
    missing = cited_keys - bib_keys
    assert not missing, f"Undefined citations in manuscript.tex: {missing}"


def test_all_includes_and_figures_exist():
    for fname in ("manuscript.tex", "supplementary_material.tex"):
        tex = (PAPER_DIR / fname).read_text(encoding="utf-8")
        for inc in re.findall(r"\\input\{([^}]+)\}", tex):
            assert (PAPER_DIR / inc).exists(), f"Missing \\input file in {fname}: {inc}"
        for img in re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", tex):
            assert (PAPER_DIR / img).resolve().exists(), f"Missing image in {fname}: {img}"


def test_all_macros_and_labels_resolved():
    tex = (PAPER_DIR / "manuscript.tex").read_text(encoding="utf-8")
    macros_txt = (PAPER_DIR / "generated_macros.tex").read_text(encoding="utf-8")
    defined_macros = set(re.findall(r"\\newcommand\{\\([A-Za-z]+)\}", macros_txt))
    # Verify every custom camel-case macro used in manuscript.tex is defined
    used_camel = set(re.findall(r"\\([A-Z][A-Za-z]+)(?![A-Za-z])", tex))
    # Ignore standard LaTeX commands starting with uppercase (e.g. \Delta, \LaTeX)
    builtin_upper = {"Delta", "LaTeX", "TeX", "Omega", "Sigma", "Theta", "Phi"}
    missing_macros = used_camel - defined_macros - builtin_upper
    assert not missing_macros, f"Undefined custom macros in manuscript.tex: {missing_macros}"

    # Verify all \ref{...} targets exist as \label{...} in manuscript.tex or paper/tables/*.tex
    all_tex = tex + "\n" + "\n".join(p.read_text(encoding="utf-8") for p in (PAPER_DIR / "tables").glob("*.tex"))
    labels = set(re.findall(r"\\label\{([^}]+)\}", all_tex))
    refs = set(re.findall(r"\\ref\{([^}]+)\}", tex))
    missing_refs = refs - labels
    assert not missing_refs, f"Undefined \\ref labels in manuscript.tex: {missing_refs}"


def expand_highlights() -> list[str]:
    """Highlights from manuscript.tex as plain text, with generated macros expanded."""
    tex = (PAPER_DIR / "manuscript.tex").read_text(encoding="utf-8")
    macros = dict(re.findall(r"\\newcommand\{\\(\w+)\}\{([^}]*)\}", (PAPER_DIR / "generated_macros.tex").read_text(encoding="utf-8")))
    hl_m = re.search(r"\\begin\{highlights\}(.*?)\\end\{highlights\}", tex, re.S)
    assert hl_m, "Missing Elsevier highlights environment"
    out = []
    for line in hl_m.group(1).splitlines():
        if r"\item" not in line:
            continue
        t = line.replace(r"\item", "").strip()
        t = t.replace(r"\textsuperscript{6}", "^6").replace("$\\sim$", "~").replace("\\ ", " ").replace("--", "-")
        t = re.sub(r"\\(\w+)", lambda m: macros.get(m.group(1), m.group(0)), t)
        assert "\\" not in t, f"Unexpanded LaTeX in highlight: {t}"
        out.append(t)
    return out


def test_elsevier_highlights_length_and_ai_disclosure():
    items = expand_highlights()
    assert 3 <= len(items) <= 5, f"Elsevier requires 3-5 highlights, found {len(items)}"
    for it in items:
        assert len(it) <= 85, f"Highlight too long ({len(it)} chars): {it}"
    tex = (PAPER_DIR / "manuscript.tex").read_text(encoding="utf-8")
    assert "Declaration of generative AI" in tex, "Missing Elsevier AI disclosure section"
    assert "Claude Code" in tex and "Google Antigravity" in tex, "AI disclosure must name every tool used"
    assert re.search(r"Data and code availability", tex, re.I), "Missing Data and Code Availability section"


def test_abstract_within_elsevier_word_limit():
    tex = (PAPER_DIR / "manuscript.tex").read_text(encoding="utf-8")
    macros = dict(re.findall(r"\\newcommand\{\\(\w+)\}\{([^}]*)\}", (PAPER_DIR / "generated_macros.tex").read_text(encoding="utf-8")))
    a = tex[tex.index(r"\begin{abstract}") + 16 : tex.index(r"\end{abstract}")]
    a = re.sub(r"\\(\w+)(\{\})?", lambda m: macros.get(m.group(1), m.group(0)), a)
    words = a.replace("---", " ").replace("\\,", " ").split()
    assert len(words) <= 250, f"Abstract has {len(words)} words (> 250)"


def test_no_internal_jargon_in_manuscript():
    tex = (PAPER_DIR / "manuscript.tex").read_text(encoding="utf-8")
    for bad in ("Phase 3", "Phase 4", "Phase 5", "Phase 6", "frozen", "Ground Rule", "statistically tied", "Cal."):
        assert bad not in tex, f"Internal jargon in manuscript.tex: {bad!r}"
