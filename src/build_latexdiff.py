"""Build paper/manuscript_diff.pdf: changes of paper/manuscript.tex against the first version.

The first version is review/baseline_v1/manuscript_v1.tex. Its number macros (v1 values) are kept in
paper/diff_macros_v1.tex as \\providecommand, so deleted v1 text typesets with v1 values while current
macros take precedence. Two latexdiff quirks are handled:
  * all number macros are declared safe commands, otherwise latexdiff comments them out and splits braces;
  * a deleted item that starts with \\textbf{...} gets its closing \\DIFdel brace emitted as a comment
    (%DIFDELCMD < \\MBLOCKRIGHTBRACE); the brace is restored.
References to v1 labels inside deleted text show as "??" (expected).
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PAPER = REPO / "paper"
OLD = REPO / "review" / "baseline_v1" / "manuscript_v1.tex"


def macro_names(*files: Path) -> list[str]:
    names: set[str] = set()
    for f in files:
        names |= set(re.findall(r"\\(?:newcommand|providecommand)\{\\([A-Za-z]+)\}", f.read_text(encoding="utf-8")))
    return sorted(names)


def main() -> None:
    if shutil.which("latexdiff") is None:
        print("latexdiff not found: skipping manuscript_diff")
        return
    safe = ",".join(macro_names(PAPER / "generated_macros.tex", PAPER / "diff_macros_v1.tex"))
    res = subprocess.run(
        ["latexdiff", "--type=CFONT", "--math-markup=whole", f"--append-safecmd={safe}", str(OLD), "manuscript.tex"],
        cwd=PAPER, capture_output=True, text=True, check=True,
    )
    s = res.stdout
    s = s.replace(r"\input{generated_macros.tex}",
                  r"\input{generated_macros.tex}" + "\n" + r"\input{diff_macros_v1.tex} % v1 values for deleted text", 1)
    s = re.sub(r"\\DIFdel\{\\textbf\{([^{}]*)\}%DIFDELCMD < \\MBLOCKRIGHTBRACE",
               lambda m: r"\DIFdel{\textbf{" + m.group(1) + r"}}%DIFDELCMD < \MBLOCKRIGHTBRACE", s)
    (PAPER / "manuscript_diff.tex").write_text(s, encoding="utf-8")
    (PAPER / "manuscript_diff.aux").unlink(missing_ok=True)
    for cmd in (["pdflatex", "-interaction=nonstopmode", "manuscript_diff.tex"], ["bibtex", "manuscript_diff"],
                ["pdflatex", "-interaction=nonstopmode", "manuscript_diff.tex"], ["pdflatex", "-interaction=nonstopmode", "manuscript_diff.tex"]):
        subprocess.run(cmd, cwd=PAPER, capture_output=True, check=False)
    log = (PAPER / "manuscript_diff.log").read_text(encoding="latin-1")
    n_err = len(re.findall(r"(?m)^! ", log))
    m = re.search(r"Output written on manuscript_diff.pdf \((\d+) pages", log)
    if n_err or not m:
        raise RuntimeError(f"manuscript_diff.tex: {n_err} LaTeX errors")
    print(f"wrote paper/manuscript_diff.pdf ({m.group(1)} pages, 0 LaTeX errors)")


if __name__ == "__main__":
    main()
