import unittest

import geopandas as gpd
from shapely.geometry import LineString, Point, box

from analyze_walkability import distances_from_entrances, modeled_entrances, route_origins, weighted_median


class WalkabilityTests(unittest.TestCase):
    def test_origin_and_entrance_along_same_edge(self):
        roads = gpd.GeoDataFrame(
            {"u": [0], "v": [1], "length_m": [100.0], "TrafDir": ["P"], "FeatureTyp": ["W"]},
            geometry=[LineString([(0, 0), (100, 0)])], crs="EPSG:32618"
        )
        entrances = modeled_entrances(roads, box(40, -5, 120, 5))
        self.assertEqual(list(entrances.position_m), [40.0])
        distances = distances_from_entrances(roads, 2, entrances)
        self.assertEqual(list(distances[:2]), [40.0, 60.0])
        origins = gpd.GeoDataFrame(geometry=[Point(45, 3)], crs=roads.crs)
        self.assertAlmostEqual(route_origins(roads, origins, entrances, distances).walk_m.iloc[0], 8)

    def test_frontage_connector_cost_applies_to_shortcut_and_node_routes(self):
        roads = gpd.GeoDataFrame(
            {"u": [0], "v": [1], "length_m": [100.0]},
            geometry=[LineString([(0, 0), (100, 0)])], crs="EPSG:32618"
        )
        access = gpd.GeoDataFrame(
            {"edge": [0], "position_m": [40.0], "connector_m": [12.0]},
            geometry=[Point(40, 12)], crs=roads.crs
        )
        distances = distances_from_entrances(roads, 2, access)
        self.assertEqual(list(distances[:2]), [52.0, 72.0])
        origins = gpd.GeoDataFrame(geometry=[Point(45, 3)], crs=roads.crs)
        self.assertAlmostEqual(route_origins(roads, origins, access, distances).walk_m.iloc[0], 20)

    def test_grade_separated_crossing_stays_disconnected(self):
        roads = gpd.GeoDataFrame(
            {"u": [0, 2], "v": [1, 3], "length_m": [100.0, 100.0],
             "TrafDir": ["P", "T"], "FeatureTyp": ["W", "0"]},
            geometry=[LineString([(0, 0), (100, 0)]), LineString([(40, -50), (40, 50)])],
            crs="EPSG:32618"
        )
        entrances = modeled_entrances(roads, box(40, -5, 120, 5))
        distances = distances_from_entrances(roads, 4, entrances)
        unrouted = gpd.GeoDataFrame(geometry=[Point(40, 20)], crs=roads.crs)
        self.assertTrue(route_origins(roads, unrouted, entrances, distances).walk_m.isna().all())

    def test_population_weights_change_the_median(self):
        self.assertEqual(weighted_median([100, 900, 300], [1, 20, 1]), 900)


if __name__ == "__main__":
    unittest.main()
