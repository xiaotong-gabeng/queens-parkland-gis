"""Compare neighborhood park area with modeled walking distances."""
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter, NullLocator


RESULTS = Path(__file__).resolve().parent / "results"
SCENARIOS = (("path", "Path crossings"), ("frontage", "Path crossings + frontage"))


def rank_correlation(neighborhoods, distance):
    return neighborhoods["park_pct"].corr(neighborhoods[distance], method="spearman")


def main():
    neighborhoods = pd.read_csv(RESULTS / "queens_park_walkability.csv")
    distance_columns = [f"{scenario}_median_walk_m" for scenario, _ in SCENARIOS]
    matched = neighborhoods.dropna(subset=["park_pct", *distance_columns])
    coverage_columns = [f"{scenario}_routed_share_pct" for scenario, _ in SCENARIOS]
    well_routed = matched.loc[matched[coverage_columns].ge(90).all(axis=1)]
    lower_coverage = matched.loc[~matched.index.isin(well_routed.index)]
    fig, axes = plt.subplots(1, 2, figsize=(10, 5), sharex=True, sharey=True, layout="constrained")

    for ax, (_, title), distance in zip(axes, SCENARIOS, distance_columns):
        rho = rank_correlation(matched, distance)
        restricted_rho = rank_correlation(well_routed, distance)
        print(f"{title}: rho = {rho:+.3f} (n={len(matched)}); "
              f"rho = {restricted_rho:+.3f} with at least 90% routing coverage (n={len(well_routed)})")
        ax.scatter(well_routed["park_pct"], well_routed[distance], color="#0c6382", alpha=0.84,
                   s=38, label="≥90% routed in both scenarios")
        ax.scatter(lower_coverage["park_pct"], lower_coverage[distance], facecolors="none",
                   edgecolors="#aa4f0e", s=47, linewidths=1.4, label="<90% routed in either scenario")
        ax.set_title(f"{title}\nSpearman ρ = {rho:+.2f}", loc="left", fontsize=12)
        ax.set_xlabel("NYC Parks property share (%)")
        ax.set_yscale("log")
        ax.set_yticks([200, 400, 800, 1600, 3200, 6400])
        ax.yaxis.set_major_formatter(FuncFormatter(lambda value, position: f"{value:,.0f}"))
        ax.yaxis.set_minor_locator(NullLocator())
        ax.grid(axis="y", color="#dce4e9")
        ax.set_axisbelow(True)
        ax.spines[["right", "top"]].set_visible(False)

    axes[0].set_ylabel("Population-weighted median walking distance (m, log scale)")
    fig.suptitle(f"Park area and modeled walking distance across {len(matched)} Queens neighborhoods",
                 fontsize=14, fontweight="bold")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncols=2, frameon=False)
    fig.savefig(RESULTS / "queens_park_area_vs_access.png", dpi=180, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
