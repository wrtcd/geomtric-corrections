# Umbra vs Sentinel-2 — summary (UTM 11N)

| Metric | Value |
| :--- | :--- |
| **CRS (computed coordinates)** | EPSG:32611 — WGS 84 / UTM zone 11N |
| **Input shapefiles** | Geographic lon/lat (from `.prj` / vertices) |
| **Number of tie points** | 10 |
| **Average offset** | 138 m (~14 px Sentinel-2, ~218 px Umbra) |
| **Typical offset (median)** | 96 m (~10 px Sentinel-2, ~152 px Umbra) |
| **RMSE** | 164 m (~16 px Sentinel-2, ~261 px Umbra) |
| **Mean shift (Umbra − Sentinel-2)** | +63 m east, +18 m north |

---

# Umbra vs Sentinel-2 — by tie point

| Point | Sentinel-2 E (m) | Sentinel-2 N (m) | Umbra E (m) | Umbra N (m) | East shift (m) | North shift (m) | Distance (m) | ~Sentinel-2 (px) | ~Umbra (px) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 342288.8 | 3772480.0 | 342236.5 | 3772514.1 | -52.4 | +34.1 | 62 | 6 | 99 |
| 2 | 342284.5 | 3772525.1 | 342245.6 | 3772469.4 | -38.9 | -55.7 | 68 | 7 | 108 |
| 3 | 342775.9 | 3772433.8 | 342722.1 | 3772418.5 | -53.8 | -15.4 | 56 | 6 | 89 |
| 4 | 341775.8 | 3768664.3 | 341661.0 | 3768796.4 | -114.8 | +132.1 | 175 | 18 | 278 |
| 5 | 341577.4 | 3768771.9 | 341833.4 | 3768697.5 | +256.0 | -74.5 | 267 | 27 | 423 |
| 6 | 343359.3 | 3771645.5 | 343585.4 | 3771700.8 | +226.2 | +55.3 | 233 | 23 | 370 |
| 7 | 343147.7 | 3770447.9 | 343102.2 | 3770431.7 | -45.6 | -16.3 | 48 | 5 | 77 |
| 8 | 344104.5 | 3771801.7 | 344158.2 | 3771821.2 | +53.7 | +19.5 | 57 | 6 | 91 |
| 9 | 344685.4 | 3771544.6 | 344805.8 | 3771570.7 | +120.4 | +26.0 | 123 | 12 | 196 |
| 10 | 342571.7 | 3769815.8 | 342848.3 | 3769886.6 | +276.6 | +70.8 | 286 | 29 | 453 |

**Shift:** Umbra − Sentinel-2 (east/north, meters). **~px:** distance ÷ GSD (ref 10.0 m, Umbra 0.63 m — adjust if your products differ).**
