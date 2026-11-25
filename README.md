# NYC Parks property coverage in Queens

This project measures the share of each 2020 Neighborhood Tabulation Area (NTA) in Queens that overlaps property managed by NYC Parks. It uses public geographic data and a reproducible GeoPandas notebook.

![Map of NYC Parks property coverage in Queens](results/queens_park_share.png)

## Findings

- The median NYC Parks property share among the **59 residential NTAs** was **2.98%**. Each residential NTA has equal weight in the median.
- **Rockaway Beach-Arverne-Edgemere** had the highest share among the residential NTAs at **24.74%**, followed by **Springfield Gardens (South)-Brookville** at **22.57%**, a difference of **2.17 percentage points**.
- The [results table](results/queens_park_share.csv) includes all **82** Queens NTAs. The map marks the 23 non-residential areas in gray so that major parks, airports, and other special areas are visible without driving the residential color scale.

## Method

The notebook projects both datasets to New York Long Island State Plane (EPSG:2263), intersects park properties with NTA boundaries, and combines overlapping park pieces within each NTA. It divides the resulting park area by the total area of the published NTA polygon. It checks that NTA IDs are unique, areas are positive, and percentages fall between 0 and 100 within numerical tolerance.

This measure describes the footprint of NYC Parks properties in the source layer. It does not measure walking access, park quality, or open space managed by other entities. Residents can use facilities outside their NTA, and an NTA with a high coverage percentage may still have long walking distances to its park entrances. The project uses the source dataset's NTA classification, with type 0 identifying residential areas.

## Reproduce the analysis

Create and activate a Python virtual environment, then run:

```sh
python -m pip install -r requirements.txt
python -m jupyter notebook queens_parkland.ipynb
```

Use **Restart Kernel and Run All Cells** to regenerate the map and CSV in `results/`. The two inputs are included in `data/`. The analysis was executed with Python 3.13, GeoPandas 1.2 and Matplotlib 3.11.

## Data sources

Both layers were retrieved on 2026-11-22. The repository includes geometry and only the attributes needed to identify records and run the analysis.

- `data/parks.geojson` contains all 2,202 features from the [NYC Parks ArcGIS property layer](https://services1.arcgis.com/8cuieNI8NbqQZQVJ/ArcGIS/rest/services/NYC_Parks_Properties_view/FeatureServer/0). The service reports a feature edit date of 2024-08-13. The ArcGIS layer is the snapshot used here. The [NYC Open Data catalog](https://data.cityofnewyork.us/Recreation/Parks-Properties/enfh-gkve) also lists a Parks Properties dataset.
- `data/neighborhoods.geojson` contains all 82 Queens features from the [New York City Department of City Planning 2020 NTA layer](https://services5.arcgis.com/GfwWNkhOj9bNBqoJ/ArcGIS/rest/services/NYC_Neighborhood_Tabulation_Areas_2020/FeatureServer/0). The service reports a feature edit date of 2026-08-21. The [2020 NTA metadata](https://s-media.nyc.gov/agencies/dcp/assets/files/pdf/data-tools/bytes/nynta2020_metadata.pdf) defines residential and special area types.

## Walking access to park boundaries

The extension uses the Department of City Planning's **LION street network** and populated 2020 Census block points to estimate shortest walking distances under two access-point scenarios. The published park polygons identify property boundaries. Exact gate coordinates and opening status were unavailable for this analysis, so both scenarios use modeled access points.

![Comparison of population-weighted walking distances by residential NTA under two park access scenarios](results/queens_park_walkability.png)

| Scenario | Access candidates in the network extract | Population-weighted median | Modeled distance ≤800 m among routed population |
| --- | ---: | ---: | ---: |
| Path crossings | 404 | 1,965 m | 12.4% |
| Path crossings + frontage | 27,813 | 410 m | 92.7% |

The analysis assigned **11,752 populated Census blocks** to **59 residential NTAs**. In both scenarios, a route was available for block points representing **98.4%** of the population assigned to those NTAs. NTA summaries with routing coverage below 90% are hatched in the map. The large difference between scenarios shows how strongly the estimates depend on where people are assumed to enter. Neither percentage is a measurement of actual park access for Queens residents.

### How the model works

1. Build a two-way graph from published street and pedestrian segments. Use LION node IDs and elevation-level codes for connectivity, and measured line length in EPSG:32618 for edge weights. The service query excludes vehicle-only segments. The analysis excludes private-street features and segments without usable endpoint IDs.
2. Use intersections between mapped pedestrian paths and the union of NYC Parks properties. For the expanded scenario, sample the exterior of park components of at least 810 square meters every 25 m. Keep samples within 30 m of a filtered street or path and include the connector length in the route.
3. Assign 2020 Census internal block points to residential NTAs. Attach each point to its nearest network segment within 100 m. Include the length of this attachment. Use multi-source Dijkstra routing from all candidates. If an origin and a candidate lie on the same segment, compare the direct along-segment distance as well.
4. Weight each block point by its published Census population. Report block counts, routing coverage, weighted median distance, and shares within 400 m or 800 m among the routed population. Use the bundled network window, which includes neighboring city territory where available.

Candidate points can be on fenced or restricted boundaries. The frontage assumptions exclude small park components from perimeter sampling and treat the selected connections as usable. LION centerlines approximate pedestrian travel and omit some paths and crossing restrictions. Census internal points approximate block locations. Distances do not measure travel times, individual experiences, entrance availability, or access beyond the network extract. NYC Parks uses its own data and methods for official assessments.

### Reproduce and inspect

Install the existing project dependencies, then run these commands from the repository root. The inputs are bundled.

```sh
python analyze_walkability.py
python -m unittest -v test_walkability
```

- [NTA results](results/queens_park_walkability.csv) include the original park-area share and estimates for both scenarios.
- [Block routing results](results/queens_block_walk_distances.csv) record the origin attachment and walking distances. Blank distances indicate unrouted blocks.
- [Modeled access points](results/queens_area_modeled_access_points.csv) list coordinates and connector lengths, including the edge of the study area.
- [LION source snapshot metadata](data/lion_walk_network_source.json) records the query and source version from the [NYC Department of City Planning LION service](https://services5.arcgis.com/GfwWNkhOj9bNBqoJ/ArcGIS/rest/services/LION/FeatureServer/0).
- [ArcGIS 2020 Census redistricting mirror](https://services.arcgis.com/P3ePLMYs2RVChkJx/arcgis/rest/services/New_York_Census_2020_Redistricting_Blocks/FeatureServer) supplies the Census Bureau block IDs, internal coordinates, and P.L. 94-171 population counts. The 11,789 populated Queens County blocks in the bundled snapshot sum to 2,405,464 people. The residential-NTAs analysis covers a subset.

## Three-site entrance audit

Public visitor directions identify the Main Street entrance at Queens Botanical Garden, the Broadway gate at Socrates Sculpture Park, and the 111th Street and 49th Avenue pedestrian approach at Flushing Meadows Corona Park. The [entrance catalog](data/documented_park_approaches.csv) gives each source URL and coordinate basis. The two street addresses use [NYC Planning GeoSearch](https://geosearch.planninglabs.nyc/). The third uses the eastern LION junction at the documented intersection. These points approximate the approaches. They have not been surveyed at the gates.

Run `python audit_park_approaches.py` to regenerate the [audit table](results/park_approach_audit.csv). For each site it samples Census block points within 800 m in a straight line, and compares network travel to the documented approach with travel to the nearest modeled candidate within 150 m of that approach. Both distances use the same paired blocks and Census weights. Nearby modeled points can serve different properties. A blank means that the scenario did not produce paired routes.

The path-only scenario found a nearby candidate at one of the three sites. The path-plus-frontage scenario found candidates at all three. The median paired difference (modeled minus documented) in that expanded scenario was about -301 m for Queens Botanical Garden, -98 m for Socrates Sculpture Park, and -116 m for Flushing Meadows Corona Park. This is a targeted sensitivity check for three approaches. It provides no estimate of borough-wide model error, gate status, or access to other entrances.

## Park area and modeled walking distance

![Scatterplots relating neighborhood park-property share to median walking distance under the two scenarios](results/queens_park_area_vs_access.png)

Across the 59 residential NTAs, the Spearman rank correlation between park-property share and population-weighted median walking distance was **+0.03** for path crossings and **−0.49** with frontage included. Restricting the calculation to the 55 NTAs with at least 90% of their assigned population routed in both scenarios gives **+0.11** and **−0.44**, respectively. Each NTA has equal weight in these correlations. The two scenarios model access points differently, and the resulting correlations describe those assumptions alongside the geography.

Springfield Gardens (South)-Brookville illustrates the difference. NYC Parks property occupies 22.57% of its NTA, while its modeled median walking distance is 7.14 km using path crossings and 0.34 km after adding frontage candidates. The routing model can reach parks beyond NTA boundaries, and candidate availability can strongly affect the comparison.

Run `python compare_park_area_and_access.py` to regenerate the figure and print both correlations for each scenario from the bundled NTA results table.
