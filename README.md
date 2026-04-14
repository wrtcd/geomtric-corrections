# Geometric corrections (Umbra / tie points / misalignment)

This repo contains only the materials needed for **geometric correction QA** focused on:

- Umbra vs Planet (and optional Landsat/Sentinel) **misalignment**
- Manual **tie point** collection in QGIS and summary reporting
- Umbra preprocessing outputs used for review slides

## Progress — tie-point summaries (manual QA, EPSG:32611)

| Pair | Tie points | Files |
|------|------------|--------|
| Umbra vs **Sentinel-2** | 10 | `umbra_sentinel2_tiepoints_table.md`, `.csv`, `_summary.csv` |
| Umbra vs **Landsat** | 7 | `umbra_landsat_tiepoints_table.md`, `.csv`, `_summary.csv` |
| Umbra vs **Sentinel-1 (SAR)** | 5 | `umbra_sentinel1_tiepoints_table.md`, `.csv`, `_summary.csv` |

Shapefile pairs used for the tables (WGS84 lon/lat vertices → UTM 11N in the script):

- Sentinel-2: `sentinel-2-points.shp` + `umbra-sentinel-2-tiepoints.shp`
- Landsat: `landsat_points.shp` + `umbra-landsat-tiepoints.shp`
- Sentinel-1: `sentinel-1-points.shp` + `umbra-sentinel-1-tiepoints.shp`

Planet reference points (legacy / slides): `planetpoints_10restored.shp`, `umbrapoints_10restored.shp`.

**GSD assumptions in the tables:** Sentinel-2 ≈ **10 m**, Landsat ≈ **30 m**, Sentinel-1 (terrain-corrected IW GRD) ≈ **10 m**, Umbra ≈ **0.63 m** (adjust flags below if your products differ).

## What's in here

- `scripts/umbra/umbra_misalignment_report.py`: numeric misalignment report (phase correlation + edge NCC)
- `scripts/umbra/apply_umbra_tie_points.py`: summarize manual QGIS tie points from CSV → Markdown
- `scripts/umbra/umbra_slide_pipeline.py`: preprocessing pipeline (byte scale → hist eq → Lee filter → previews)
- `scripts/umbra/umbra_slide_finalize.py`: final slide figure + simple change map from Lee-filtered CSI products
- `scripts/read_shapefile_points.py`: dump point vertices from a `.shp` (stdlib)
- `scripts/tiepoints_shapefile_to_table.py`: build Markdown + CSV tables from two Point shapefiles (lon/lat → UTM 11N)

QGIS projects: `geometriccorrections.qgz`, `landsatcorrection.qgz`.

## How to run (QGIS Python)

These scripts are designed to run under **QGIS Python** (ships with GDAL + numpy, often scipy/matplotlib).

Example (Windows):

```bat
cd /d "C:\Program Files\QGIS 3.44.7\bin"
python-qgis.bat "C:\path\to\repo\scripts\umbra\umbra_misalignment_report.py"
```

## Manual tie points workflow (recommended “gold standard”)

1. Run `scripts/umbra/umbra_misalignment_report.py` once to generate:
   - `pixel_offsets.md` / `pixel_offsets.json`
   - `tie_points_template.csv`
2. In QGIS (project CRS **EPSG:32611**), use **Identify** on the same ground feature (road corners, etc.) on:
   - Umbra layer
   - Reference layer (Planet/Landsat/Sentinel)
3. Paste coordinates into `tie_points_template.csv`
4. Run:

```bat
python "scripts\umbra\apply_umbra_tie_points.py" --csv "path\to\tie_points_template.csv"
```

## Shapefile pairs → Markdown + CSV (Sentinel-2 / Landsat example)

```bat
python scripts\tiepoints_shapefile_to_table.py ^
  --ref-shp sentinel-2-points.shp ^
  --umbra-shp umbra-sentinel-2-tiepoints.shp ^
  --ref-name "Sentinel-2" --ref-gsd-m 10 --umbra-gsd-m 0.63 ^
  --out-md umbra_sentinel2_tiepoints_table.md ^
  --out-csv umbra_sentinel2_tiepoints_table.csv
```

Landsat (7 points, 30 m reference GSD):

```bat
python scripts\tiepoints_shapefile_to_table.py ^
  --ref-shp landsat_points.shp ^
  --umbra-shp umbra-landsat-tiepoints.shp ^
  --ref-name "Landsat" --ref-gsd-m 30 --umbra-gsd-m 0.63 ^
  --out-md umbra_landsat_tiepoints_table.md ^
  --out-csv umbra_landsat_tiepoints_table.csv
```

Sentinel-1 (5 points, 10 m reference GSD — match your SNAP terrain-corrected pixel spacing):

```bat
python scripts\tiepoints_shapefile_to_table.py ^
  --ref-shp sentinel-1-points.shp ^
  --umbra-shp umbra-sentinel-1-tiepoints.shp ^
  --ref-name "Sentinel-1" --ref-gsd-m 10 --umbra-gsd-m 0.63 ^
  --out-md umbra_sentinel1_tiepoints_table.md ^
  --out-csv umbra_sentinel1_tiepoints_table.csv
```

