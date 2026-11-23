"""Audit walking distances near three guide-documented park approaches."""
import geopandas as gpd
import numpy as np
import pandas as pd

from analyze_walkability import (
    CRS, DATA, RESULTS, distances_from_entrances, frontage_access, load_network,
    modeled_entrances, route_origins, weighted_median,
)

ORIGIN_RADIUS_M = 800
CANDIDATE_RADIUS_M = 150


def main():
    catalog = pd.read_csv(DATA / "documented_park_approaches.csv")
    sites = gpd.GeoDataFrame(
        catalog, geometry=gpd.points_from_xy(catalog.longitude, catalog.latitude), crs="EPSG:4326"
    ).to_crs(CRS)
    blocks = pd.read_csv(DATA / "queens_census_block_points.csv.gz", dtype={"geoid": str})
    blocks = gpd.GeoDataFrame(
        blocks, geometry=gpd.points_from_xy(blocks.lon, blocks.lat), crs="EPSG:4326"
    ).to_crs(CRS)
    parks = gpd.read_file(DATA / "parks.geojson", bbox=(-73.993, 40.52, -73.685, 40.825)).to_crs(CRS)
    footprint = parks.geometry.make_valid().union_all()
    roads, count = load_network()
    paths = modeled_entrances(roads, footprint)
    frontage = frontage_access(roads, footprint)
    expanded = pd.concat([paths, frontage], ignore_index=True)
    summaries = []

    for site in sites.itertuples():
        origin = blocks.loc[blocks.distance(site.geometry).le(ORIGIN_RADIUS_M)]
        if origin.empty:
            raise ValueError(f"No origins near {site.park}")
        edge = int(roads.sindex.nearest(site.geometry, return_all=False)[1, 0])
        segment = roads.geometry.iloc[edge]
        connector = segment.distance(site.geometry)
        if connector > 100:
            raise ValueError(f"Documented approach too far from routing network: {site.park}")
        documented = gpd.GeoDataFrame({
            "edge": [edge], "position_m": [segment.project(site.geometry)],
            "connector_m": [connector],
        }, geometry=[site.geometry], crs=CRS)
        documented_distances = route_origins(
            roads, origin, documented, distances_from_entrances(roads, count, documented)
        ).walk_m
        for label, pool in (("path", paths), ("path_plus_frontage", expanded)):
            candidates = pool.loc[pool.distance(site.geometry).le(CANDIDATE_RADIUS_M)]
            modeled = pd.Series(np.nan, index=origin.index)
            if not candidates.empty:
                modeled = route_origins(
                    roads, origin, candidates, distances_from_entrances(roads, count, candidates)
                ).walk_m
            paired = modeled.notna() & documented_distances.notna()
            weights = origin.loc[paired, "population"]
            if not weights.empty:
                d, m = documented_distances[paired], modeled[paired]
                doc_median = weighted_median(d, weights)
                model_median = weighted_median(m, weights)
                gap = weighted_median(m - d, weights)
            else:
                doc_median = model_median = gap = None
            summaries.append({
                "park": site.park, "scenario": label, "origin_blocks": len(origin),
                "paired_blocks": int(paired.sum()), "paired_population": int(weights.sum()),
                "nearby_candidates": len(candidates), "documented_connector_m": connector,
                "documented_median_m": doc_median, "modeled_median_m": model_median,
                "median_paired_model_minus_documented_m": gap,
            })
    report = pd.DataFrame(summaries)
    report.to_csv(RESULTS / "park_approach_audit.csv", index=False, float_format="%.1f", lineterminator="\n")
    print(report.to_string(index=False))


if __name__ == "__main__":
    main()
