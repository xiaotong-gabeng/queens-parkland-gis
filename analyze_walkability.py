"""Estimate network distance to modeled NYC Parks access points in Queens."""

import gzip
import json
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shapely
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Patch
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
RESULTS = ROOT / "results"
CRS = "EPSG:32618"
SNAP_LIMIT_M = 100
FRONTAGE_STEP_M = 25
FRONTAGE_SNAP_M = 30
MIN_PARK_COMPONENT_M2 = 810


def load_network():
    with gzip.open(DATA / "lion_walk_network.geojson.gz", "rt", encoding="utf-8") as source:
        roads = gpd.GeoDataFrame.from_features(json.load(source), crs="EPSG:4326").to_crs(CRS)
    roads.geometry = roads.geometry.map(shapely.line_merge)
    roads = roads.loc[roads.geom_type.eq("LineString") & roads.FeatureTyp.ne("6")].copy()
    roads = roads.dropna(subset=["NodeIDFrom", "NodeIDTo", "NodeLevelF", "NodeLevelT"])
    roads["length_m"] = roads.length
    roads = roads.loc[
        roads["length_m"].gt(0)
        & roads["NodeIDFrom"].ne("0000000")
        & roads["NodeIDTo"].ne("0000000")
    ].reset_index(drop=True)

    # Distinct elevations at the same junction must stay separate.
    ends = [
        *zip(roads.NodeIDFrom, roads.NodeLevelF),
        *zip(roads.NodeIDTo, roads.NodeLevelT),
    ]
    node_ids = {key: index for index, key in enumerate(dict.fromkeys(ends))}
    roads["u"] = [node_ids[key] for key in ends[:len(roads)]]
    roads["v"] = [node_ids[key] for key in ends[len(roads):]]
    return roads, len(node_ids)


def modeled_entrances(roads, parks):
    boundary = parks.boundary
    pedestrian = roads.loc[roads.TrafDir.eq("P") | roads.FeatureTyp.eq("W")]
    candidates = pedestrian.loc[pedestrian.intersects(boundary)]
    entrances = []
    for edge, line in zip(candidates.index, candidates.geometry):
        intersection = line.intersection(boundary)
        for part in shapely.get_parts(intersection):
            if part.geom_type != "Point" or part.is_empty:
                continue
            position = line.project(part)
            before = position > 0.01 and parks.contains(line.interpolate(max(0, position - 1)))
            after = position < line.length - 0.01 and parks.contains(line.interpolate(min(line.length, position + 1)))
            # Isolated tangencies and lines that only follow the boundary do not enter a park.
            if before == after:
                continue
            entrances.append({"edge": edge, "position_m": position, "connector_m": 0.0, "geometry": part})
    if not entrances:
        raise ValueError("No pedestrian-path crossings at park boundaries were found.")
    return gpd.GeoDataFrame(entrances, crs=roads.crs).drop_duplicates(["edge", "position_m"])


def frontage_access(roads, parks):
    # These candidates model a short crossing from a street centerline to the park
    # perimeter. A gate, curb cut, or legal crossing is not verified here.
    points = []
    for polygon in shapely.get_parts(parks):
        if polygon.geom_type != "Polygon" or polygon.area < MIN_PARK_COMPONENT_M2:
            continue
        perimeter = polygon.exterior
        offsets = np.arange(0, perimeter.length, FRONTAGE_STEP_M)
        points.extend(shapely.line_interpolate_point(perimeter, offsets))
    tree = shapely.STRtree(roads.geometry.to_numpy())
    indices, distance = tree.query_nearest(points, max_distance=FRONTAGE_SNAP_M,
                                           all_matches=False, return_distance=True)
    edge = indices[1]
    boundary_points = np.asarray(points)[indices[0]]
    positions = shapely.line_locate_point(roads.geometry.to_numpy()[edge], boundary_points)
    return gpd.GeoDataFrame(
        {"edge": edge, "position_m": positions, "connector_m": distance},
        geometry=boundary_points, crs=roads.crs,
    )


def distances_from_entrances(roads, node_count, entrances):
    joined = entrances.join(roads[["u", "v", "length_m"]], on="edge")
    entries = pd.concat([
        pd.DataFrame({"u": node_count, "v": joined.u, "meters": joined.position_m + joined.connector_m}),
        pd.DataFrame({"u": node_count, "v": joined.v, "meters": joined.length_m - joined.position_m + joined.connector_m}),
    ])
    edges = roads[["u", "v", "length_m"]].rename(columns={"length_m": "meters"})
    reverse = edges.rename(columns={"u": "v", "v": "u"})
    links = pd.concat([edges, reverse, entries]).groupby(["u", "v"], as_index=False).meters.min()
    graph = csr_matrix((links.meters, (links.u, links.v)), shape=(node_count + 1, node_count + 1))
    return dijkstra(graph, directed=True, indices=node_count)


def route_origins(roads, origins, entrances, node_distance):
    tree = shapely.STRtree(roads.geometry.to_numpy())
    indices, snap = tree.query_nearest(origins.geometry.to_numpy(), all_matches=False, return_distance=True)
    road_indices = indices[1]
    edges = roads.iloc[road_indices]
    offset = shapely.line_locate_point(edges.geometry.to_numpy(), origins.geometry.to_numpy()[indices[0]])
    via_u = offset + node_distance[edges.u.to_numpy()]
    via_v = edges.length_m.to_numpy() - offset + node_distance[edges.v.to_numpy()]
    walk = np.minimum(via_u, via_v)

    # An origin and an entrance on the same edge can meet without reaching a junction.
    access_by_edge = {edge: group[["position_m", "connector_m"]].to_numpy()
                      for edge, group in entrances.groupby("edge")}
    for index, edge in enumerate(road_indices):
        if edge in access_by_edge:
            positions, connectors = access_by_edge[edge].T
            direct = np.min(np.abs(positions - offset[index]) + connectors)
            walk[index] = min(walk[index], direct)

    origins = origins.copy()
    origins["snap_m"] = np.nan
    origins["walk_m"] = np.nan
    if len(np.unique(indices[0])) != len(origins) or len(indices[0]) != len(origins):
        raise ValueError("The network did not return exactly one nearest edge for each block.")
    origins.iloc[indices[0], origins.columns.get_loc("snap_m")] = snap
    routed_distance = np.where((snap <= SNAP_LIMIT_M) & np.isfinite(walk), snap + walk, np.nan)
    origins.iloc[indices[0], origins.columns.get_loc("walk_m")] = routed_distance
    return origins


def weighted_median(values, weights):
    order = np.argsort(values)
    sorted_values = np.asarray(values)[order]
    cumulative = np.cumsum(np.asarray(weights)[order])
    return sorted_values[np.searchsorted(cumulative, cumulative[-1] / 2)]


def summarize(nta, origins):
    records = []
    for area, group in origins.groupby("nta2020"):
        routed = group.dropna(subset=["walk_m"])
        total_pop = int(group.population.sum())
        routed_pop = int(routed.population.sum())
        records.append({
            "nta2020": area,
            "blocks": len(group),
            "routed_blocks": len(routed),
            "population_2020": total_pop,
            "routed_population_2020": routed_pop,
            "routed_share_pct": 100 * routed_pop / total_pop,
            "median_walk_m": weighted_median(routed.walk_m, routed.population) if routed_pop else np.nan,
            "within_400m_pct_of_routed": 100 * routed.loc[routed.walk_m.le(400), "population"].sum() / routed_pop if routed_pop else np.nan,
            "within_800m_pct_of_routed": 100 * routed.loc[routed.walk_m.le(800), "population"].sum() / routed_pop if routed_pop else np.nan,
        })
    return nta.merge(pd.DataFrame(records), on="nta2020", how="left", validate="one_to_one")


def draw_map(areas, maps, path_points):
    cmap = ListedColormap(["#e3f2f0", "#9dcfc7", "#518c99", "#335880", "#293454"])
    bounds = [0, 400, 800, 1200, 1600, np.inf]
    labels = ["<400 m", "400–<800 m", "800–<1,200 m", "1,200–<1,600 m", "≥1,600 m"]
    norm = BoundaryNorm(bounds, cmap.N)
    fig, axes = plt.subplots(1, 2, figsize=(14, 8), layout="constrained")
    local_points = path_points.clip(areas.geometry.union_all())
    for ax, (title, summary) in zip(axes, maps):
        areas.plot(ax=ax, color="#e2e5e9", edgecolor="white", linewidth=0.5)
        mapped = summary.loc[summary.routed_share_pct.ge(90) & summary.median_walk_m.notna()]
        mapped.plot(ax=ax, column="median_walk_m", cmap=cmap, norm=norm, edgecolor="white", linewidth=0.55)
        low = summary.loc[~summary.index.isin(mapped.index)]
        if not low.empty:
            low.plot(ax=ax, color="#fff0ce", edgecolor="#a17836", linewidth=0.45, hatch="///")
        ax.set_title(title, fontsize=13, fontweight="bold")
        ax.set_axis_off()
    local_points.plot(ax=axes[0], color="#131b2c", markersize=4, alpha=0.75)
    handles = [Patch(facecolor=color, edgecolor="#63707a", label=label) for color, label in zip(cmap.colors, labels)]
    handles.extend([
        Patch(facecolor="#e2e5e9", label="Non-residential NTA"),
        Patch(facecolor="#fff0ce", edgecolor="#a17836", hatch="///", label="<90% of population routed"),
        axes[0].scatter([], [], color="#131b2c", s=13, label="Modeled path crossing"),
    ])
    fig.legend(handles=handles, loc="outside lower center", ncols=4, frameon=False, fontsize=9)
    fig.suptitle("Walking distance to modeled park access in Queens", fontsize=18, fontweight="bold")
    fig.savefig(RESULTS / "queens_park_walkability.png", dpi=170)
    plt.close(fig)


def main():
    areas = gpd.read_file(DATA / "neighborhoods.geojson").to_crs(CRS)
    areas = areas.rename(columns={"NTA2020": "nta2020", "NTAName": "ntaname"})
    residential = areas.loc[areas.NTAType.astype(str).eq("0"), ["nta2020", "ntaname", "geometry"]]
    parks = gpd.read_file(DATA / "parks.geojson", bbox=(-73.993, 40.52, -73.685, 40.825)).to_crs(CRS)
    park_footprint = parks.geometry.make_valid().union_all()
    roads, node_count = load_network()
    path_points = modeled_entrances(roads, park_footprint)
    frontage = frontage_access(roads, park_footprint)
    expanded_points = pd.concat([path_points, frontage], ignore_index=True)

    blocks = pd.read_csv(DATA / "queens_census_block_points.csv.gz", dtype={"geoid": str})
    points = gpd.GeoDataFrame(blocks, geometry=gpd.points_from_xy(blocks.lon, blocks.lat), crs="EPSG:4326").to_crs(CRS)
    origins = gpd.sjoin(points, residential, predicate="within").drop(columns="index_right")
    if origins.geoid.duplicated().any():
        raise ValueError("A Census block point matched multiple residential NTAs.")

    path_routes = route_origins(roads, origins, path_points, distances_from_entrances(roads, node_count, path_points))
    expanded_routes = route_origins(roads, origins, expanded_points, distances_from_entrances(roads, node_count, expanded_points))
    path_summary = summarize(residential, path_routes)
    expanded_summary = summarize(residential, expanded_routes)

    reachable = path_routes.walk_m.notna()
    if not (expanded_routes.loc[reachable, "walk_m"] <= path_routes.loc[reachable, "walk_m"] + 1e-6).all():
        raise ValueError("Adding access points increased a shortest route.")
    if not expanded_routes.walk_m.dropna().ge(expanded_routes.loc[expanded_routes.walk_m.notna(), "snap_m"]).all():
        raise ValueError("Invalid walking distance below the origin attachment distance.")

    coverage = pd.read_csv(RESULTS / "queens_park_share.csv", usecols=["nta2020", "park_pct"])
    ids = ["nta2020", "ntaname", "blocks", "population_2020"]
    metrics = [column for column in path_summary.columns if column not in [*ids, "geometry"]]
    table = path_summary[ids + metrics].rename(columns={metric: "path_" + metric for metric in metrics})
    table = table.merge(
        expanded_summary[["nta2020"] + metrics].rename(columns={metric: "frontage_" + metric for metric in metrics}),
        on="nta2020", validate="one_to_one",
    ).merge(coverage, on="nta2020", how="left", validate="one_to_one")
    if table.park_pct.isna().any() or table.population_2020.isna().any():
        raise ValueError("Missing data for a residential NTA.")
    table.sort_values("nta2020").to_csv(
        RESULTS / "queens_park_walkability.csv", index=False, float_format="%.3f", lineterminator="\n"
    )
    block_table = path_routes[["geoid", "nta2020", "population", "snap_m", "walk_m"]].rename(
        columns={"walk_m": "path_walk_m"}
    )
    block_table["frontage_walk_m"] = expanded_routes.walk_m
    block_table.sort_values("geoid").to_csv(
        RESULTS / "queens_block_walk_distances.csv", index=False, float_format="%.3f", lineterminator="\n"
    )
    for kind, candidates in [("path_crossing", path_points), ("frontage_proxy", frontage)]:
        candidates["kind"] = kind
    mapped_points = pd.concat([path_points, frontage], ignore_index=True).to_crs("EPSG:4326")
    pd.DataFrame({
        "kind": mapped_points.kind,
        "longitude": mapped_points.geometry.x,
        "latitude": mapped_points.geometry.y,
        "connector_m": mapped_points.connector_m,
    }).to_csv(RESULTS / "queens_area_modeled_access_points.csv", index=False,
              float_format="%.7f", lineterminator="\n")

    draw_map(areas, [("Mapped path crossings", path_summary), ("Path crossings + candidate frontage", expanded_summary)], path_points)
    print(f"{len(roads):,} edges, {node_count:,} grade-aware nodes.")
    print(f"{len(path_points):,} modeled path crossings and {len(frontage):,} additional frontage candidates.")
    print(f"{len(origins):,} populated block points in {len(residential)} residential NTAs.")
    for label, route in [("Path", path_routes), ("Expanded", expanded_routes)]:
        routed = route.dropna(subset=["walk_m"])
        population = int(routed.population.sum())
        within = routed.loc[routed.walk_m.le(800), "population"].sum()
        print(f"{label}: {population:,} of {route.population.sum():,} people routed, "
              f"median {weighted_median(routed.walk_m, routed.population):.1f} m, "
              f"{100 * within / population:.1f}% within 800 m among routed.")


if __name__ == "__main__":
    main()
