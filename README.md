# Geometric corrections (Umbra / tie points / misalignment)

This repo contains only the materials needed for **geometric correction QA** focused on:

- Umbra vs Planet (and optional Landsat/Sentinel) **misalignment**
- Manual **tie point** collection in QGIS and summary reporting
- Umbra preprocessing outputs used for review slides

## What's in here

- `scripts/umbra/umbra_misalignment_report.py`: numeric misalignment report (phase correlation + edge NCC)
- `scripts/umbra/apply_umbra_tie_points.py`: summarize manual QGIS tie points from CSV → Markdown
- `scripts/umbra/umbra_slide_pipeline.py`: preprocessing pipeline (byte scale → hist eq → Lee filter → previews)
- `scripts/umbra/umbra_slide_finalize.py`: final slide figure + simple change map from Lee-filtered CSI products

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

