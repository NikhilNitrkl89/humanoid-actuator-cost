"""Build the Journal of Engineering Design (JED, Taylor & Francis) submission in submission_jed/.

JED rules applied (Instructions for authors, updated 7 Dec 2026; Research Letter):
  * at most 10,000 words including tables, references and captions; unstructured abstract of at most
    200 words; 2-5 keywords;
  * double-anonymous review: an anonymous manuscript plus a copy with author details (and a title page);
  * format-free submission (PDF or LaTeX with a .bib file); author-date citations (the journal applies
    its Chicago author-date style after acceptance);
  * funding, disclosure, generative-AI and data availability statements;
  * figures at 300 dpi or more for colour, as TIFF, JPEG or PS.

Single source: Methods, Results and the Appendix are taken unchanged from paper/manuscript.tex; the
JED-specific parts (front matter, Introduction, Related work, Discussion, Limitations, Conclusion,
declarations, title page, image descriptions) live in paper/jed/. Numbers come from
paper/generated_macros.tex. Run after paper/manuscript.tex and the supplement have been compiled.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from src.build_submission_package import MAIN_FIGS, SUPP_FIGS, macros

REPO = Path(__file__).resolve().parent.parent
PAPER = REPO / "paper"
JED = PAPER / "jed"
FIG = REPO / "figures"
OUT = REPO / "submission_jed"

WORD_LIMIT, ABSTRACT_LIMIT, KEYWORDS_RANGE = 10_000, 200, (2, 5)
PORTAL_TITLE_WORDS, PORTAL_RUNNING_HEAD_CHARS = 20, 50  # limits of the submission portal's text fields
BIBSTYLE = "chicago"  # author-date, close to the Taylor & Francis Chicago author-date style
# Strings that must not appear in anything a reviewer receives (checked case-insensitively).
IDENTIFYING = ["nikhil", "nilesh", "kumar", "shahi58", "gmail", "sunnyvale", "san jose", "independent researcher"]
# Replacements applied to the anonymised code archive before the identity check.
SCRUB = [
    ("nikhil.shahi58@gmail.com", "[email withheld]"),
    ("Nikhil Kumar", "Author 1"), ("Nilesh Kumar", "Author 2"),
    ("Independent Researcher, Sunnyvale, CA, USA", "[affiliation withheld]"),
    ("Independent Researcher, San Jose, CA, USA", "[affiliation withheld]"),
    ("Sunnyvale, CA, USA", "[location withheld]"), ("San Jose, CA, USA", "[location withheld]"),
]
ARCHIVE_DIRS = ["src", "config", "specs", "tests", "results", "cad_benchmarks", "figures"]
ARCHIVE_EXCLUDE = {
    # manuscript, audit and submission builders: not needed to reproduce the results
    "src/build_paper_tables.py", "src/build_submission_package.py", "src/build_latexdiff.py",
    "src/build_jed_package.py", "src/audit_presubmission.py",
    "tests/test_manuscript.py", "tests/test_jed_package.py",
}


# ------------------------------------------------------------------------------------------ helpers
def tex_defs(path: Path) -> dict[str, str]:
    """Bodies of \\newcommand{\\Name}{...} definitions (brace-matched)."""
    s = path.read_text(encoding="utf-8")
    out: dict[str, str] = {}
    for mm in re.finditer(r"\\newcommand\{\\([A-Za-z]+)\}\{", s):
        i = j = mm.end()
        depth = 1
        while depth:
            c = s[j]
            if c == "\\":
                j += 2
                continue
            depth += {"{": 1, "}": -1}.get(c, 0)
            j += 1
        out[mm.group(1)] = s[i:j - 1]
    return out


def jed_text() -> dict[str, str]:
    """Front matter and declarations with the JED-internal macros expanded."""
    d = tex_defs(JED / "front.tex") | tex_defs(JED / "declarations.tex")
    for k in ("AIVersionAntigravity", "AIVersionClaudeCode"):
        for name in d:
            d[name] = re.sub(rf"\\{k}(?![A-Za-z])", lambda _m, v=d[k]: v, d[name])
    return d


def author_text() -> dict[str, str]:
    """Author names, affiliations and CRediT roles (paper/jed/authors.tex): title page and named manuscript only."""
    return tex_defs(JED / "authors.tex")


def plain_words(tex: str, m: dict[str, str]) -> int:
    """Approximate word count of a LaTeX fragment after expanding the number macros."""
    t = re.sub(r"\\([A-Za-z]+)(?:\{\})?", lambda mm: m.get(mm.group(1), " "), tex)
    t = t.replace("\\,", " ").replace("$", " ").replace("{", "").replace("}", "").replace("~", " ")
    return sum(1 for w in t.split() if re.search(r"[A-Za-z0-9]", w))


def to_natbib(s: str) -> str:
    """Numeric \\cite of the shared sections -> author-date natbib commands.

    "Hemsen et al.~\\cite{hemsen2023pmsm}" and "Wolf and Iskandar~\\cite{wolf2018harmonic}" become \\citet, but only
    when the cite key starts with the named first author, so that "HIWIN and Leaderdrive~\\cite{filings_2025}"
    keeps its words and gets a parenthetical citation."""
    def textual(mm: re.Match) -> str:
        words, key = mm.group("first").split(), mm.group("key").lower()
        if key.startswith(words[0].lower()):  # "Muttathil Gopanunni et al." or "Hemsen et al."
            return rf"\citet{{{mm.group('key')}}}"
        if len(words) == 2 and key.startswith(words[1].lower()):  # "Following Hemsen et al."
            return rf"{words[0]} \citet{{{mm.group('key')}}}"
        return mm.group(0)

    s = re.sub(r"(?P<first>(?:[A-Z][\w\-]+ )?[A-Z][\w\-]+)(?: et al\.| and [A-Z][\w\-]+)~\\cite\{(?P<key>[^},]+)\}",
               textual, s)
    s = re.sub(r"~\\cite\{([^}]+)\}\)", r"; \\citealp{\1})", s)  # citation already inside parentheses
    s = s.replace("~\\cite{", "~\\citep{").replace("\\cite{", "\\citep{")
    return s


def shared_sections() -> tuple[str, str]:
    """Methods-to-Results block and the Appendix of paper/manuscript.tex, citations converted."""
    tex = (PAPER / "manuscript.tex").read_text(encoding="utf-8")
    body = tex[tex.index("\\section{Methods}"): tex.index("\\section{Discussion}")]
    appx = tex[tex.index("\\appendix"): tex.index("\\section*{CRediT")]
    strip = lambda s: re.sub(r"(\n%[^\n]*)+\s*$", "", s.rstrip()).rstrip() + "\n"  # noqa: E731
    return to_natbib(strip(body)), to_natbib(strip(appx))


def build_manuscript_tex(named: bool = False) -> str:
    """The JED manuscript. named=False: anonymised copy for the reviewers. named=True: the same text with the
    author block, CRediT roles and the full data availability statement (the portal's "with author details")."""
    t = jed_text()
    body, appx = shared_sections()
    intro = (JED / "introduction.tex").read_text(encoding="utf-8")
    disc = (JED / "discussion.tex").read_text(encoding="utf-8")
    if named:
        a = author_text()
        kind = "% Copy WITH AUTHOR DETAILS (not sent to reviewers); the anonymised copy is manuscript_jed.tex."
        pdfauthor = a["JEDAuthorsPlain"]
        byline = (f"{a['JEDAuthors']}\\par\n\\vspace{{0.4em}}\n{{\\small {a['JEDAffiliations']}\\par}}\n"
                  f"\\vspace{{0.3em}}\n{{\\small {a['JEDCorresponding']}\\par}}")
        credit = f"\\section*{{Author contributions (CRediT)}}\n{a['JEDCRediT']}\n\n"
        data = t["JEDDataFull"]
    else:
        kind = "% Anonymised for double-anonymous review: no author details (see manuscript_jed_named.tex for those)."
        pdfauthor = ""
        byline = "{\\small Anonymised manuscript for double-anonymous review.\\par}"
        credit = ""
        data = t["JEDDataAnon"]
    return rf"""% GENERATED by src/build_jed_package.py: do not edit. Edit paper/jed/*.tex (parts specific to the
% Journal of Engineering Design) or paper/manuscript.tex (Methods, Results, Appendix), then rebuild.
{kind}
\documentclass[11pt]{{article}}
\usepackage[utf8]{{inputenc}}
\usepackage[T1]{{fontenc}}
\usepackage{{lmodern}}
\usepackage[margin=1in]{{geometry}}
\usepackage{{amsmath,amssymb}}
\usepackage{{booktabs}}
\usepackage{{graphicx}}
\usepackage{{xcolor}}
\usepackage{{xurl}}
\usepackage{{microtype}}
\usepackage{{siunitx}}
\usepackage{{caption}}
\usepackage{{setspace}}
\usepackage[authoryear,round]{{natbib}}
\setcitestyle{{aysep={{}}}}
\usepackage[colorlinks=true,linkcolor=blue!60!black,citecolor=blue!60!black,urlcolor=blue!60!black]{{hyperref}}
\hypersetup{{pdftitle={{{t['JEDShortTitle']}}},pdfauthor={{{pdfauthor}}},pdfsubject={{}},pdfkeywords={{}},pdfcreator={{}}}}
\usepackage{{lineno}}

% Every number that comes from the analysis is a macro generated by src/build_paper_tables.py.
\input{{generated_macros.tex}}

\begin{{document}}
\linenumbers
\onehalfspacing

\begin{{center}}
{{\Large\bfseries {t['JEDTitle']}\par}}
\vspace{{0.6em}}
{byline}
\end{{center}}

\begin{{abstract}}
\noindent {t['JEDAbstract']}
\end{{abstract}}

\noindent\textbf{{Keywords:}} {t['JEDKeywords']}

{intro}
% ==========================================================================
{body}
% ==========================================================================
{disc}
% ==========================================================================
{credit}\section*{{Disclosure statement}}
{t['JEDDisclosure']}

\section*{{Funding}}
{t['JEDFunding']}

\section*{{Declaration of generative AI use}}
{t['JEDAIStatement']}

\section*{{Data availability statement}}
{data}

{{\singlespacing
\bibliographystyle{{{BIBSTYLE}}}
\bibliography{{references}}
}}

% ==========================================================================
{appx}
\end{{document}}
"""


def latex(name: str, cwd: Path, bib: bool = False, jobname: str | None = None) -> str:
    cmd = ["pdflatex", "-interaction=nonstopmode"] + ([f"-jobname={jobname}"] if jobname else []) + [name]
    job = jobname or Path(name).stem
    subprocess.run(cmd, cwd=cwd, capture_output=True, check=False)
    if bib:
        subprocess.run(["bibtex", job], cwd=cwd, capture_output=True, check=False)
        subprocess.run(cmd, cwd=cwd, capture_output=True, check=False)
    subprocess.run(cmd, cwd=cwd, capture_output=True, check=False)
    log = (cwd / f"{job}.log").read_text(encoding="latin-1")
    bad = re.findall(r"(?m)^! .*|Undefined control sequence|Citation `[^']+' .*undefined|Reference `[^']+' .*undefined", log)
    if bad or not (cwd / f"{job}.pdf").exists():
        raise RuntimeError(f"{job}: LaTeX problems: {sorted(set(bad))[:6]}")
    return log


def pdf_text(pdf: Path) -> str:
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "t.txt"
        subprocess.run(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-sDEVICE=txtwrite", f"-sOutputFile={out}", str(pdf)],
                       capture_output=True, check=True)
        return out.read_text(encoding="utf-8", errors="ignore")


def assert_anonymous(label: str, text: str) -> None:
    low = text.lower()
    hits = [w for w in IDENTIFYING if w in low]
    if hits:
        raise RuntimeError(f"{label} is not anonymous: contains {hits}")


def pdf_pages(log: Path) -> int:
    """Page count from the LaTeX log (pdfTeX compresses page objects, so the PDF itself is not grepped)."""
    mm = re.search(r"Output written on .*?\((\d+) pages?", log.read_text(encoding="latin-1"), re.S)
    if not mm:
        raise RuntimeError(f"no page count in {log}")
    return int(mm.group(1))


# ------------------------------------------------------------------------------------------ pieces
def texcount_total(name: str) -> int:
    res = subprocess.run(["texcount", "-inc", "-incbib", "-merge", "-sum", "-1", name],
                         cwd=PAPER, capture_output=True, text=True, check=True)
    return int(re.findall(r"\d+", res.stdout)[0])


def word_counts(m: dict[str, str]) -> dict[str, int]:
    t = jed_text()
    total = texcount_total("manuscript_jed.tex")
    tex = (PAPER / "manuscript_jed.tex").read_text(encoding="utf-8")
    counts = {
        "Total": total,
        "Abstract": plain_words(t["JEDAbstract"], m),
        "Keywords": len([k for k in t["JEDKeywords"].split(";") if k.strip()]),
        "Figures": len(re.findall(r"\\includegraphics", tex)),
        "Tables": len(re.findall(r"\\input\{tables/", tex)),
    }
    if counts["Total"] > WORD_LIMIT or counts["Abstract"] > ABSTRACT_LIMIT or not (
            KEYWORDS_RANGE[0] <= counts["Keywords"] <= KEYWORDS_RANGE[1]):
        raise RuntimeError(f"JED limits exceeded: {counts}")
    return counts


def write_counts(c: dict[str, int]) -> None:
    lines = ["% GENERATED by src/build_jed_package.py: word and item counts of the JED manuscript."]
    lines += [rf"\newcommand{{\JEDWords{k}}}{{{v:,}}}" if k in ("Total", "Abstract") else rf"\newcommand{{\JEDNum{k}}}{{{v}}}"
              for k, v in c.items()]
    (PAPER / "jed_counts.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")


def anonymised_supplement() -> Path:
    s = (PAPER / "supplementary_material.tex").read_text(encoding="utf-8")
    s, n = re.subn(r"(?m)^\\author\{.*\}\s*$", r"\\author{Anonymised for double-anonymous review}", s)
    if n != 1:
        raise RuntimeError("could not find the single \\author line of the supplement")
    title = re.sub(r"\s+", " ", jed_text()["JEDTitle"]).strip()
    s, n = re.subn(r"(?m)^\\title\{.*\}\s*$", lambda _m: rf"\title{{\textbf{{Supplementary Material:}} {title}}}", s)
    if n != 1:
        raise RuntimeError("could not find the single \\title line of the supplement")
    s = ("% GENERATED by src/build_jed_package.py from supplementary_material.tex (title of the JED version,\n"
         "% author line anonymised).\n" + s)
    (PAPER / "supplementary_material_anonymised.tex").write_text(s, encoding="utf-8")
    latex("supplementary_material_anonymised.tex", PAPER)
    return PAPER / "supplementary_material_anonymised.pdf"


def tiff_figures(dest: Path) -> int:
    """600-dpi LZW TIFF of each main figure, rasterized from the vector PDF."""
    if shutil.which("gs") is None:
        print("   ghostscript not found: TIFF figures skipped")
        return 0
    from PIL import Image
    with tempfile.TemporaryDirectory() as td:
        for stem in MAIN_FIGS:
            png = Path(td) / f"{stem}.png"
            subprocess.run(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-sDEVICE=png16m", "-r600", "-dTextAlphaBits=4",
                            "-dGraphicsAlphaBits=4", f"-sOutputFile={png}", str(FIG / f"{stem}.pdf")], check=True)
            with Image.open(png) as im:
                im.convert("RGB").save(dest / f"{stem}.tif", compression="tiff_lzw", dpi=(600, 600))
    return len(MAIN_FIGS)


def image_descriptions(m: dict[str, str]) -> str:
    s = (JED / "figure_image_descriptions.md").read_text(encoding="utf-8")
    s = s.replace("{Macros} are filled from `paper/generated_macros.tex` by `src/build_jed_package.py`.",
                  "Generated from `paper/jed/figure_image_descriptions.md`.")
    s = re.sub(r"\{([A-Z][A-Za-z]+)\}", lambda mm: m.get(mm.group(1), mm.group(0)), s)
    if re.search(r"\{[A-Z][A-Za-z]+\}", s):
        raise RuntimeError("unfilled macro in figure_image_descriptions.md")
    return s


def to_plain(tex: str, m: dict[str, str]) -> str:
    """LaTeX fragment -> plain Unicode text for the portal's text fields (macros expanded)."""
    s = re.sub(r"\\([A-Za-z]+)(\{\})?", lambda mm: m.get(mm.group(1), mm.group(0)), tex)
    for a, b in (("{,}", ","), (r"\,", " "), (r"$\cdot$", "\u00b7"), (r"$10^6$", "10\u2076"), ("--", "\u2013"),
                 (r"\%", "%"), ("~", " ")):
        s = s.replace(a, b)
    if re.search(r"[\\{}$]", s):
        raise RuntimeError(f"LaTeX left in portal text: {s[:80]}")
    return re.sub(r"\s+", " ", s).strip()


def portal_word_counts(s: str) -> tuple[int, int]:
    """Words split on spaces, and split on spaces and hyphens (portals differ; both must fit)."""
    return len(s.split()), len([w for w in re.split(r"[\s\-\u2013]+", s) if w])


def portal_fields(m: dict[str, str]) -> str:
    """Plain-text title, running head, abstract and keywords to paste into the submission portal."""
    t = jed_text()
    title, head, abstract = to_plain(t["JEDTitle"], m), to_plain(t["JEDShortTitle"], m), to_plain(t["JEDAbstract"], m)
    keywords = [k.strip() for k in to_plain(t["JEDKeywords"], m).split(";")]
    tw, aw = portal_word_counts(title), portal_word_counts(abstract)
    if max(tw) > PORTAL_TITLE_WORDS or len(head) > PORTAL_RUNNING_HEAD_CHARS or max(aw) > ABSTRACT_LIMIT:
        raise RuntimeError(f"portal limits exceeded: title {tw}, running head {len(head)} chars, abstract {aw}")
    kw = "\n".join(f"- {k}" for k in keywords)
    return f"""# Text for the submission portal (Manuscript Details)

Generated by `src/build_jed_package.py` from `paper/jed/front.tex`, so it matches the manuscript. Copy each block
into the field of the same name. Word counts are given both ways (spaces only / spaces and hyphens), because
portals differ in how they count hyphenated words; both fit the limits.

## Manuscript Title ({tw[0]} / {tw[1]} words; limit {PORTAL_TITLE_WORDS})

```text
{title}
```

## Running Head ({len(head)} characters; limit {PORTAL_RUNNING_HEAD_CHARS})

```text
{head}
```

## Abstract ({aw[0]} / {aw[1]} words; limit {ABSTRACT_LIMIT})

```text
{abstract}
```

## Keywords ({len(keywords)}; limit {KEYWORDS_RANGE[0]}-{KEYWORDS_RANGE[1]}; enter one per box)

{kw}
"""


def cover_letter(m: dict[str, str], c: dict[str, int]) -> tuple[str, str]:
    t = jed_text()
    title = re.sub(r"\s+", " ", t["JEDTitle"])
    v = m.get
    points = [
        ("A design-to-cost method for products with coupled requirements.",
         f"Each concept is sized to one requirement before it is costed: of {v('NumDesignsEval')} enumerated knee-actuator "
         f"designs, the cheapest feasible design of each topology is selected and costed with an open process-based cost "
         f"model from 100 to 10^6 units/yr. Sizing changes the comparison: two designs that catalogue-based comparisons take "
         f"for granted violate the requirement, and the reduction ratio moves cost between brake, drive electronics and "
         f"transmission."),
        ("Conditions instead of a single ranking.",
         f"The ball screw is cheapest below about 2,000 units/yr. Above that, strain-wave and quasi-direct-drive designs "
         f"cannot be separated under the assumed priors, and the holding brake, the output bearing and the speed requirement "
         f"decide between them. We report these conditions as break-even prices (for example, at 10,000/yr the "
         f"quasi-direct drive wins if its output bearing costs less than ${v('BEQDDOutTenK')} instead of the assumed "
         f"${v('BaseQDDOutTenK')}) and as requirement maps, in the spirit of solution spaces."),
        ("Uncertainty attribution that directs data collection.",
         f"Grouped Sobol indices show that the assumed volume-discount exponent of purchased components (total-order index "
         f"{v('STLearnTenKMin')}-{v('STLearnTenKMax')} at 10,000/yr), not process parameters, dominates high-volume "
         f"uncertainty, which tells designers which supplier quotes to obtain first."),
        ("Transparent validation and an open model.",
         f"At their stated volumes the model under-predicts seven independent market prices by {v('ValAPrioriMAPEIndep')}% "
         f"on average; one fitted catalogue volume gives a leave-one-out error of {v('ValLOOMAPEIndep')}%. An order-independent "
         f"(Shapley) attribution assigns {v('RetShapMin')}-{v('RetShapMax')}% of the gap between single-unit prices and "
         f"mass-production cost to volume. Every number, table and figure is regenerated by one script."),
    ]
    scope = ("The manuscript addresses design-stage cost estimation, a core topic of the journal: it couples constraint-based "
             "sizing with process-based cost modelling to compare competing concepts of a multi-domain product across "
             "production volume, and it reports the conditions under which each concept is cheapest. It builds on work "
             "published in the journal on process-based cost models in product development (Johnson and Kirchain 2011), "
             "cost analysis in design environments (van der Laan and van Tooren 2008), process selection by order quantity "
             "(Eddy et al. 2020) and design under uncertainty (Zimmermann et al. 2017). The application, actuators of "
             "humanoid robots, is timely: they dominate the hardware cost of robots now entering production.")
    closing = (f"The manuscript is original, has not been published, and is not under consideration elsewhere. It has been "
               f"prepared for double-anonymous review: the manuscript, the supplementary material and the code archive are "
               f"anonymised, and a second copy of the manuscript carries the author details. It has {c['Total']:,} words including "
               f"tables, references and captions (limit 10,000) and an abstract of {c['Abstract']} words. The authors report "
               f"no competing interests. The use of generative AI is declared in the manuscript in line with Taylor & Francis "
               f"policy. The data and code are archived on Zenodo with a DOI (given in the copy with author details); an anonymised copy is provided for the reviewers.")

    def tex_esc(s: str) -> str:
        return (s.replace("%", r"\%").replace("$", r"\$").replace("10^6", r"$10^6$").replace("&", r"\&")
                .replace("-0.", "--0."))

    items = "\n".join(f"    \\item \\textbf{{{h}}} {tex_esc(b)}" for h, b in points)
    tex = rf"""\documentclass[11pt,letterpaper]{{article}}
\usepackage[margin=1.0in]{{geometry}}
\usepackage{{parskip}}
\usepackage[hidelinks]{{hyperref}}
\pagestyle{{empty}}

\begin{{document}}

\noindent\textbf{{Nikhil Kumar}} (Corresponding Author) \\
Independent Researcher, Sunnyvale, CA, USA \\
Email: \href{{mailto:nikhil.shahi58@gmail.com}}{{nikhil.shahi58@gmail.com}}

\vspace{{0.8em}}
\noindent\today

\vspace{{0.8em}}
\noindent\textbf{{To:}} The Editor-in-Chief, \emph{{Journal of Engineering Design}} (Taylor \& Francis)

\vspace{{0.8em}}
\noindent\textbf{{Subject:}} Submission of a Research Letter, \emph{{``{title}''}}

\vspace{{0.8em}}
Dear Editor,

We submit our original research article \emph{{``{title}''}} by Nikhil Kumar and Nilesh Kumar for consideration as a Research Letter in the \emph{{Journal of Engineering Design}}.

{tex_esc(scope)}

The manuscript makes four contributions:
\begin{{enumerate}}
{items}
\end{{enumerate}}

{tex_esc(closing)}

Thank you for your consideration.

\vspace{{1.0em}}
Sincerely,

\vspace{{0.8em}}
\noindent\textbf{{Nikhil Kumar}} (Corresponding Author), on behalf of both authors

\end{{document}}
"""
    md_items = "\n".join(f"{i}. **{h}** {b}" for i, (h, b) in enumerate(points, 1))
    md = f"""**Nikhil Kumar** (Corresponding Author)
Independent Researcher, Sunnyvale, CA, USA
Email: nikhil.shahi58@gmail.com

**To:** The Editor-in-Chief, *Journal of Engineering Design* (Taylor & Francis)

**Subject:** Submission of a Research Letter, *"{title}"*

Dear Editor,

We submit our original research article *"{title}"* by Nikhil Kumar and Nilesh Kumar for consideration as a Research Letter in the *Journal of Engineering Design*.

{scope}

The manuscript makes four contributions:

{md_items}

{closing}

Thank you for your consideration.

Sincerely,

**Nikhil Kumar** (Corresponding Author), on behalf of both authors
"""
    return tex, md


def source_bundle(named: bool = False) -> Path:
    """LaTeX source (format-free submission requires the .bib), test-compiled in isolation. The anonymised
    bundle is checked for identifying strings; the named one is the copy with author details."""
    stem = "manuscript_jed_named" if named else "manuscript_jed"
    zname = "latex_source_with_author_details.zip" if named else "latex_source_anonymised.zip"
    tex = (PAPER / f"{stem}.tex").read_text(encoding="utf-8").replace("../figures/", "figures/")
    files: dict[str, bytes] = {
        f"{stem}.tex": tex.encode("utf-8"),
        "generated_macros.tex": (PAPER / "generated_macros.tex").read_bytes(),
        "references.bib": (PAPER / "references.bib").read_bytes(),
        f"{stem}.bbl": (PAPER / f"{stem}.bbl").read_bytes(),
    }
    for tpath in sorted((PAPER / "tables").glob("*.tex")):
        files[f"tables/{tpath.name}"] = tpath.read_bytes()
    for fig in MAIN_FIGS:
        files[f"figures/{fig}.pdf"] = (FIG / f"{fig}.pdf").read_bytes()
    for name, data in files.items():
        if not named and not name.endswith(".pdf"):
            assert_anonymous(f"{zname}:{name}", data.decode("utf-8", errors="ignore"))
    zpath = OUT / zname
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    with tempfile.TemporaryDirectory() as td:
        with zipfile.ZipFile(zpath) as z:
            z.extractall(td)
        latex(f"{stem}.tex", Path(td), bib=True)
    return zpath


RUN_REVIEW = """#!/usr/bin/env bash
# Regenerates every result and figure of the study from the configuration and source ledger, then runs
# the tests. Anonymised copy for peer review. Needs Python >= 3.10 and either uv (recommended) or
# pyyaml, numpy, matplotlib and pytest installed for python3.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
if command -v uv >/dev/null 2>&1; then
  PY=(env PYTHONPATH=. uv run --with pyyaml python)
  FIGPY=(env PYTHONPATH=. uv run --isolated --with matplotlib --with numpy python)
  TEST=(env PYTHONPATH=. uv run --with pyyaml --with pytest pytest -q tests/)
else
  PY=(env PYTHONPATH=. python3)
  FIGPY=(env PYTHONPATH=. python3)
  TEST=(env PYTHONPATH=. python3 -m pytest -q tests/)
fi
echo "[1/11] Scaling-law validation and catalogue-anchored reference designs";  "${PY[@]}" src/normalization.py
echo "[2/11] Constraint-based design optimization and requirement maps";        "${PY[@]}" src/design_optimizer.py
echo "[3/11] Process-based cost model of the optimized designs";                "${PY[@]}" src/cost_model.py
echo "[4/11] Validation and price attribution";                                 "${PY[@]}" src/validation.py
echo "[5/11] Durability check at the common duty";                              "${PY[@]}" src/durability_check.py
echo "[6/11] Monte Carlo, grouped Sobol indices, tornado and scenarios";        "${PY[@]}" src/uncertainty.py
echo "[7/11] Structural scenario tree and break-even prices";                   "${PY[@]}" src/structural_scenarios.py
echo "[8/11] Cost levers and make-versus-buy";                                  "${PY[@]}" src/cost_levers.py
echo "[9/11] Assumptions log";                                                  "${PY[@]}" src/build_assumptions_log.py
echo "[10/11] Figures";                                                         "${FIGPY[@]}" src/generate_all_figures.py
echo "[11/11] Tests";                                                           "${TEST[@]}"
"""

README_REVIEW = """# Code and data (anonymised copy for peer review)

This archive accompanies the anonymised manuscript submitted to the *Journal of Engineering Design*. It holds the
model, its inputs and its outputs. Author-identifying details have been removed; the public version will be archived
with a DOI on publication.

## Contents

| Folder | Contents |
|---|---|
| `config/` | Requirement, design space, process, rate and purchased-component inputs (YAML); every value carries a provenance tag and, where assumed, a range |
| `specs/` | Source ledger (`sources.csv`) and catalogue specifications used by the scaling laws |
| `src/` | Design optimizer, process-based cost model, validation, Monte Carlo, Sobol, structural scenarios, levers, figure scripts |
| `results/` | All result files used in the manuscript (CSV and JSON) |
| `figures/` | All figures (PDF, SVG and PNG) |
| `cad_benchmarks/` | Benchmark CAD models used for the shop-quote checks |
| `tests/` | Automated tests of the model and the results |
| `docs/assumptions_log.md` | Every logged assumption with its range and rationale |

## Reproduce

```bash
bash run_review.sh
```

`run_review.sh` regenerates every result file and figure and then runs the tests (about 10-20 minutes, mostly the
Monte Carlo and Sobol analyses). To check the shipped results without recomputing them, run only the tests:

```bash
PYTHONPATH=. python3 -m pytest -q tests/
```

## Not included

* Archived third-party datasheets, catalogues and literature (copyright); `specs/sources.csv` lists each source.
* Scripts that typeset the manuscript, supplement and submission files.
"""


def code_archive() -> Path:
    """Anonymised copy of model, inputs, outputs and tests; its tests are run before zipping."""
    zpath = OUT / "code_and_data_anonymised.zip"
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "code_and_data"
        for d in ARCHIVE_DIRS:
            for f in sorted((REPO / d).rglob("*")):
                rel = f.relative_to(REPO).as_posix()
                if (f.is_dir() or rel in ARCHIVE_EXCLUDE or "__pycache__" in rel or ".pytest_cache" in rel
                        or f.name == ".DS_Store" or f.suffix == ".pyc"):
                    continue
                dst = root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dst)
        (root / "docs").mkdir(exist_ok=True)
        shutil.copy2(REPO / "docs" / "assumptions_log.md", root / "docs" / "assumptions_log.md")
        (root / "run_review.sh").write_text(RUN_REVIEW, encoding="utf-8")
        (root / "run_review.sh").chmod(0o755)
        (root / "README_REVIEW.md").write_text(README_REVIEW, encoding="utf-8")
        for f in root.rglob("*"):
            if not f.is_file():
                continue
            try:
                s = f.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                data = f.read_bytes().lower()
                hits = [w for w in IDENTIFYING if w.encode() in data]
                if hits:
                    raise RuntimeError(f"binary file {f.relative_to(root)} contains {hits}")
                continue
            for a, b in SCRUB:
                s = s.replace(a, b)
            f.write_text(s, encoding="utf-8")
            assert_anonymous(f"code archive:{f.relative_to(root)}", s)
        uv = shutil.which("uv")
        if uv:
            res = subprocess.run([uv, "run", "--with", "pyyaml", "--with", "pytest", "pytest", "-q", "tests/"],
                                 cwd=root, capture_output=True, text=True, env={**os.environ, "PYTHONPATH": "."})
            if res.returncode != 0:
                raise RuntimeError("tests fail inside the anonymised code archive:\n" + res.stdout[-2000:])
            n_passed = re.search(r"(\d+) passed", res.stdout)
            print(f"   code archive: {n_passed.group(1) if n_passed else '?'} tests pass in isolation")
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(root.rglob("*")):
                if f.is_file() and "__pycache__" not in f.as_posix() and ".pytest_cache" not in f.as_posix():
                    z.write(f, f.relative_to(root.parent).as_posix())
    return zpath


def checklist(m: dict[str, str], c: dict[str, int], n_tiff: int, named_words: int) -> str:
    sizes = {p.name: p.stat().st_size / 1e6 for p in OUT.glob("*.zip")}
    return f"""# Journal of Engineering Design: submission checklist

Generated by `src/build_jed_package.py`. Do not edit by hand. Requirements are from the journal's Instructions for
authors (updated 7 December 2026).

**Portal:** Taylor & Francis Submission Portal, https://rp.tandfonline.com/submission/create?journalCode=CJEN
**Article type:** Research Letter (the journal's research-article type).
**Charges:** none (no submission, publication or page charges). Open-access publication is optional and carries an article publishing charge; it is not required.

## Files in `submission_jed/`

| Portal item | File | Notes |
|---|---|---|
| Manuscript - with author details | `manuscript_with_author_details.pdf` | {pdf_pages(PAPER / 'manuscript_jed_named.log')} pages; the same text as the anonymous copy plus names, affiliations, corresponding author, CRediT roles and the data DOI and GitHub link. Not sent to reviewers |
| Manuscript - anonymous | `manuscript_anonymised.pdf` | {pdf_pages(PAPER / 'manuscript_jed.log')} pages, line-numbered, figures and tables embedded (format-free submission) |
| LaTeX source (if asked; optional for format-free submission) | `latex_source_anonymised.zip` and `latex_source_with_author_details.zip` | `.tex`, macros, tables, figures, `references.bib` and `.bbl`; each compiled cleanly in isolation by the build script |
| Title page (only if asked) | `title_page.pdf` | Names, affiliations, word counts, CRediT roles and statements on two pages; its content is already in the copy with author details |
| Supplementary material (anonymised) | `supplementary_material_anonymised.pdf` | {pdf_pages(PAPER / 'supplementary_material_anonymised.log')} pages |
| Supplementary fileset (anonymised) | `code_and_data_anonymised.zip` | Model, inputs, results, figures and tests; tests run inside the archive by the build script ({sizes.get('code_and_data_anonymised.zip', 0):.1f} MB) |
| Figures | `figures/*.tif` ({n_tiff} main figures, 600 dpi, LZW), plus vector PDF and PNG of all figures | JED asks for at least 300 dpi for colour in TIFF, JPEG or PS |
| Manuscript Details: title, running head, abstract, keywords | `portal_fields.md` | Plain text to paste, checked against the portal's limits |
| Image descriptions (optional) | `figure_image_descriptions.md` | Alt text for the eight main figures |
| Cover letter | `cover_letter.pdf` (or paste `cover_letter.md`) | Names the authors; not sent to reviewers |

## Requirements met (checked by the build script and `tests/test_jed_package.py`)

| Requirement | Limit | This submission |
|---|---|---|
| Length, including tables, references, captions | 10,000 words | {c['Total']:,} words anonymised, {named_words:,} with author details (texcount, including appendix and statements) |
| Abstract, unstructured | 200 words | {c['Abstract']} words |
| Keywords | 2-5 | {c['Keywords']} |
| Double-anonymous review | anonymous manuscript plus a copy with author details | names, e-mail and affiliations absent from the anonymous manuscript, its LaTeX source, the supplement and the code archive (automated check) |
| Statements | funding, disclosure, generative AI, data availability | all four in both copies of the manuscript |
| References | consistent style; `.bib` for LaTeX | author-date (natbib, `{BIBSTYLE}`); the journal applies Chicago author-date after acceptance |
| CRediT roles | entered in the portal | listed in the copy with author details and on the title page |

## Before you submit

1. **Funding statement.** Done: "No funding was obtained for this work." (confirmed by the authors, 10 December 2026).
2. **AI tool versions.** Done: Google Antigravity with the Gemini 4 Neon model, and Claude Code (Anthropic) with the Claude Opus 5.5 model (given by the authors, 10 December 2026).
3. **ORCID iDs (optional).** Add them in `paper/jed/authors.tex` (used by the copy with author details and the title page) or in the portal.
4. **Data deposit and anonymity.** Code and data are archived on Zenodo under `10.5281/zenodo.25072089` (covers all releases, resolves to the latest) and public on GitHub under your names; give this DOI in the portal's data-sharing step. The anonymised manuscript, supplement and code archive withhold the link, but a reviewer who searches could find the public repository (your decision of 10 December 2026). If the code changes during review, publish a new GitHub release; the DOI stays the same.
5. **Preprints.** Posting a preprint means the journal cannot guarantee anonymity.
6. **One journal at a time.** Do not also submit the *Mechatronics* version (`submission_mechatronics/`). Submissions are screened with Crossref Similarity Check.
7. **Read the references checked only by metadata.** 21 references were checked against OpenAlex metadata, not read in full: the ten added after the review and the eleven added for this version (Niazi 2006, Layer 2002, Ehrlenspiel 2007, Shehab 2001, Curran 2004, Johnson 2011, van der Laan 2008, Eddy 2020, Bertolini 2024, Zimmermann 2017, Juul-Nyholm 2024). Rico et al. (2026) is cited from its abstract.
8. **Graphical abstract (optional).** Not prepared. If you add one: at most 525 px wide, a separate file named `GraphicalAbstract1` (.jpg, .png or .tiff).
9. **Suggested reviewers (optional).** Candidates from the cited literature: Randolph Kirchain (process-based cost modelling), Michael D. Johnson (cost models in product development), Jonas Hemsen (motor process-based cost model), Markus Zimmermann (solution spaces), Tobias Eifler (design margins), Patrick M. Wensing (proprioceptive actuation). Check current affiliations and conflicts first.
10. **Final read.** Read `manuscript_with_author_details.pdf` and `manuscript_anonymised.pdf` in full before uploading.
"""


# ------------------------------------------------------------------------------------------ main
def main() -> None:
    m = macros()
    (PAPER / "manuscript_jed.tex").write_text(build_manuscript_tex(), encoding="utf-8")
    latex("manuscript_jed.tex", PAPER, bib=True)
    counts = word_counts(m)
    write_counts(counts)
    (PAPER / "manuscript_jed_named.tex").write_text(build_manuscript_tex(named=True), encoding="utf-8")
    latex("manuscript_jed_named.tex", PAPER, bib=True)
    named_words = texcount_total("manuscript_jed_named.tex")
    if named_words > WORD_LIMIT:
        raise RuntimeError(f"manuscript with author details has {named_words} words (> {WORD_LIMIT})")
    latex("jed/title_page.tex", PAPER, jobname="title_page_jed")
    supp = anonymised_supplement()

    OUT.mkdir(exist_ok=True)
    (OUT / "figures").mkdir(exist_ok=True)
    for old in list((OUT / "figures").glob("*")) + list(OUT.glob("*.zip")):
        old.unlink()
    for old in OUT.glob("*.pdf"):
        old.unlink()
    shutil.copy2(PAPER / "manuscript_jed.pdf", OUT / "manuscript_anonymised.pdf")
    shutil.copy2(PAPER / "manuscript_jed_named.pdf", OUT / "manuscript_with_author_details.pdf")
    shutil.copy2(PAPER / "title_page_jed.pdf", OUT / "title_page.pdf")
    shutil.copy2(supp, OUT / "supplementary_material_anonymised.pdf")
    for label in ("manuscript_anonymised.pdf", "supplementary_material_anonymised.pdf"):
        assert_anonymous(label, pdf_text(OUT / label))
        assert_anonymous(f"{label} (raw bytes)", (OUT / label).read_bytes().decode("latin-1"))
    for stem in MAIN_FIGS + SUPP_FIGS:
        for ext in ("pdf", "png"):
            shutil.copy2(FIG / f"{stem}.{ext}", OUT / "figures" / f"{stem}.{ext}")
    n_tiff = tiff_figures(OUT / "figures")
    (OUT / "figure_image_descriptions.md").write_text(image_descriptions(m), encoding="utf-8")
    (OUT / "portal_fields.md").write_text(portal_fields(m), encoding="utf-8")

    tex, md = cover_letter(m, counts)
    (OUT / "cover_letter.tex").write_text(tex, encoding="utf-8")
    (OUT / "cover_letter.md").write_text(md, encoding="utf-8")
    latex("cover_letter.tex", OUT)
    for ext in ("aux", "log", "out"):
        (OUT / f"cover_letter.{ext}").unlink(missing_ok=True)

    source_bundle()
    source_bundle(named=True)
    code_archive()
    (OUT / "SUBMISSION_CHECKLIST_JED.md").write_text(checklist(m, counts, n_tiff, named_words), encoding="utf-8")
    print(f"JED package rebuilt in {OUT.relative_to(REPO)}: {counts['Total']:,} words anonymised and "
          f"{named_words:,} with author details (limit {WORD_LIMIT:,}), "
          f"abstract {counts['Abstract']} words, {counts['Keywords']} keywords, {n_tiff} TIFF figures, anonymity checks passed")


if __name__ == "__main__":
    main()
