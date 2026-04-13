# Umbra vs Landsat — summary (UTM 11N)

| Metric | Value |
| :--- | :--- |
| **CRS (computed coordinates)** | EPSG:32611 — WGS 84 / UTM zone 11N |
| **Input shapefiles** | Geographic lon/lat (from `.prj` / vertices) |
| **Number of tie points** | 7 |
| **Average offset** | 157 m (~5 px Landsat, ~249 px Umbra) |
| **Typical offset (median)** | 74 m (~2 px Landsat, ~117 px Umbra) |
| **RMSE** | 224 m (~7 px Landsat, ~356 px Umbra) |
| **Mean shift (Umbra − Landsat)** | +125 m east, +33 m north |

---

# Umbra vs Landsat — by tie point

| Point | Landsat E (m) | Landsat N (m) | Umbra E (m) | Umbra N (m) | East shift (m) | North shift (m) | Distance (m) | ~Landsat (px) | ~Umbra (px) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 342290.2 | 3772503.4 | 342245.9 | 3772469.2 | -44.3 | -34.2 | 56 | 2 | 89 |
| 2 | 342935.8 | 3772085.6 | 342895.1 | 3772081.6 | -40.7 | -4.1 | 41 | 1 | 65 |
| 3 | 341654.4 | 3768636.1 | 341722.0 | 3768665.4 | +67.5 | +29.3 | 74 | 2 | 117 |
| 4 | 341571.5 | 3768755.7 | 341660.5 | 3768795.6 | +89.1 | +39.9 | 98 | 3 | 155 |
| 5 | 342560.3 | 3769769.0 | 342825.6 | 3769821.1 | +265.2 | +52.1 | 270 | 9 | 429 |
| 6 | 342501.4 | 3768455.1 | 342551.0 | 3768467.3 | +49.6 | +12.2 | 51 | 2 | 81 |
| 7 | 345093.4 | 3770574.5 | 345582.3 | 3770707.9 | +488.9 | +133.4 | 507 | 17 | 804 |

**Shift:** Umbra − Landsat (east/north, meters). **~px:** distance ÷ GSD (ref 30.0 m, Umbra 0.63 m — adjust if your products differ).**
