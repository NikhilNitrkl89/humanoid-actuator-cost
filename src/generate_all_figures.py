"""Generate every manuscript and supplementary figure (PDF, SVG and 300-DPI PNG)."""
from __future__ import annotations

from src import plot_fig2_cost_breakdown, plot_fig5_tornado, plot_fig6_scenarios, plot_revision_figures


def main() -> None:
    plot_revision_figures.main()          # Figures 1, 3-8
    plot_fig2_cost_breakdown.main()       # Figure 2
    plot_fig5_tornado.main()              # Supplementary Figure S1
    plot_fig6_scenarios.main()            # Supplementary Figure S2


if __name__ == "__main__":
    main()
