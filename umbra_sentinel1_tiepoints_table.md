# Umbra vs Sentinel-1 — summary (UTM 11N)

| Metric | Value |
| :--- | :--- |
| **CRS (computed coordinates)** | EPSG:32611 — WGS 84 / UTM zone 11N |
| **Input shapefiles** | Geographic lon/lat (from `.prj` / vertices) |
| **Number of tie points** | 5 |
| **Average offset** | 84 m (~8 px Sentinel-1, ~134 px Umbra) |
| **Typical offset (median)** | 40 m (~4 px Sentinel-1, ~63 px Umbra) |
| **RMSE** | 118 m (~12 px Sentinel-1, ~188 px Umbra) |
| **Mean shift (Umbra − Sentinel-1)** | +52 m east, +17 m north |

---

# Umbra vs Sentinel-1 — by tie point

| Point | Sentinel-1 E (m) | Sentinel-1 N (m) | Umbra E (m) | Umbra N (m) | East shift (m) | North shift (m) | Distance (m) | ~Sentinel-1 (px) | ~Umbra (px) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 342264.7 | 3772490.0 | 342243.6 | 3772464.9 | -21.1 | -25.1 | 33 | 3 | 52 |
| 2 | 342349.1 | 3772561.3 | 342311.9 | 3772547.8 | -37.2 | -13.6 | 40 | 4 | 63 |
| 3 | 341600.9 | 3768776.8 | 341659.7 | 3768795.9 | +58.7 | +19.1 | 62 | 6 | 98 |
| 4 | 341828.4 | 3768609.6 | 341852.5 | 3768637.7 | +24.1 | +28.1 | 37 | 4 | 59 |
| 5 | 342586.7 | 3769749.9 | 342824.2 | 3769826.2 | +237.5 | +76.3 | 249 | 25 | 396 |

**Shift:** Umbra − Sentinel-1 (east/north, meters). **~px:** distance ÷ GSD (ref 10.0 m, Umbra 0.63 m — adjust if your products differ).**
