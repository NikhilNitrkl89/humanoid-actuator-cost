# Should-cost of humanoid knee actuators across production volume

Reproducible design-to-cost study of adult humanoid knee actuators, with the code, data and manuscript sources of the accompanying journal article. It compares a frameless motor with strain-wave reducer (RH), a ball screw with slider-crank linkage (BS), a planetary roller screw variant (PRS) and a quasi-direct drive (QDD) from 100 to 1,000,000 actuators/yr.

- **Authors:** Nikhil Kumar (Sunnyvale, CA, USA) and Nilesh Kumar (San Jose, CA, USA)
- **Requirement imposed on every design:** 250 N·m repeated peak, 350 N·m impact, 90 N·m continuous at a 100 °C winding rise, 12 rad/s, 130° range of motion, 48 V bus, 10,000 h L10 at a common duty, holding brake.
- **Designs are not fixed by hand.** `src/design_optimizer.py` enumerates the discrete design variables of each topology (strain-wave ratio and lubrication, screw lead, crank radius and diameter, QDD ratio), sizes the continuous variables from the binding constraint, and selects the cheapest feasible design at 10,000/yr.

## Repository layout

```text
humanoid-actuator-cost/
  specs/            Baseline component BOMs (every value tagged SOURCED / DERIVED / ASSUMED) and sources.csv
  config/           Requirement, design space, rates (US, China), volumes, materials, processes, purchased-part
                    pricing, BOM-to-process map, markups and validation benchmarks, cost levers
  src/              Design models and optimizer, process-based cost model, validation, uncertainty (Monte Carlo,
                    Sobol, tornado), structural scenarios and break-evens, cost levers, figures, tables, audit,
                    submission package
  tests/            Schema, physics, cost-model, validation, uncertainty and manuscript tests
  results/          Generated CSV/JSON outputs (never edited by hand)
  figures/          Generated colour-blind-safe figures (PDF, SVG, 300-dpi PNG)
  docs/             Literature matrix, assumptions log (generated), decisions log, pre-submission audit (generated)
  datasheets/       Archived manufacturer catalogues and product pages
  literature_pdfs/  Archived open-access papers read in full
  cad_benchmarks/   Mass-matched STEP models used for the third-party shop quotes
  paper/            Manuscript, references, generated macros and tables, supplement, PDFs, latexdiff against v1
  submission_mechatronics/  Generated upload package (highlights, cover letter, PDFs, figures, LaTeX bundle)
  submission_jed/   Generated Journal of Engineering Design package (anonymised manuscript, title page, supplement,
                    LaTeX source, code archive for reviewers, TIFF figures, image descriptions, cover letter, checklist)
  review/           Independent review, v1 baseline copies and superseded v1 figures/scripts
  run_all.sh        One-command reproduction
```

## Reproduction

Requires Python 3.12+, `uv` (or `pyyaml`, `pytest`, `matplotlib`, `numpy`) and, for the PDFs, a TeX distribution with `pdflatex` and `bibtex`:

```bash
bash run_all.sh
```

The script runs the scaling validation, the design optimization and requirement maps, the cost model, validation, durability check, Monte Carlo (2,000 draws), grouped Sobol indices, scenarios, the structural scenario tree, cost levers, the assumptions log, all figures, all macros and tables, compiles the manuscript and supplement, runs the pre-submission audit, rebuilds the submission packages and runs the test suite. The *Journal of Engineering Design* version (`src/build_jed_package.py`) takes Methods, Results and the Appendix unchanged from `paper/manuscript.tex` and adds the journal-specific front matter, introduction, discussion and statements from `paper/jed/`; it is anonymised for double-anonymous review and checked against the journal's word, abstract and keyword limits. Every number in the manuscript is a macro in `paper/generated_macros.tex` written by `src/build_paper_tables.py`; `src/audit_presubmission.py` recomputes key values independently and flags any number typed into the prose.

## Data and code availability

Code and data: https://github.com/NikhilNitrkl89/humanoid-actuator-cost, archived on Zenodo with each GitHub release under the DOI https://doi.org/10.5281/zenodo.25072089, which covers all versions and resolves to the latest (version-specific DOIs are listed on the Zenodo record). To cite it, use `CITATION.cff` or the Zenodo record.

Archived third-party datasheets (`datasheets/`) and literature (`literature_pdfs/`) are not redistributed in the repository (copyright). `specs/sources.csv` lists every source with its URL; the tests and the audit skip the local-archive check when these folders are absent.

## Licence

Code and tests are under the MIT licence (`LICENSE`). Configuration, specifications, results, figures and CAD benchmarks are under CC BY 4.0. Manuscript sources, PDFs and review notes (`paper/`, `review/`) are shared for transparency and are not licensed for redistribution while the article is under review. Details: `LICENSE-DATA.md`.
