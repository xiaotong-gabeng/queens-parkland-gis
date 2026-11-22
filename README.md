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
