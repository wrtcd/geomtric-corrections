#!/usr/bin/env python3
"""
Final slide-style figure + Umbra Jan10–Jan9 change map (CSI Lee products).

Requires QGIS Python (GDAL, numpy, matplotlib).

Outputs (under --out):
  csi/change_detection/jan10_minus_jan9_abs_byte.tif
  csi/change_detection/jan10_minus_jan9_abs_preview.png
  Umbra_deliverable_summary_slide.png
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--out",
        type=Path,
        default=Path(
            r"G:\My Drive\csda-fire\data\palisades\umbra\change detection\slide_outputs"
        ),
    )
    ap.add_argument(
        "--umbra-root",
        type=Path,
        default=Path(r"G:\My Drive\csda-fire\data\palisades\umbra\change detection"),
    )
    ap.add_argument(
        "--qgis-bin",
        type=Path,
        default=Path(r"C:\Program Files\QGIS 3.44.7\bin"),
    )
    args = ap.parse_args()

    gdal_translate = args.qgis_bin / "gdal_translate.exe"
    if not gdal_translate.is_file():
        print("Missing gdal_translate", file=sys.stderr)
        return 2

    from osgeo import gdal
    import numpy as np

    gdal.DontUseExceptions()

    out = args.out
    csi_lee_a = out / "csi" / "03_lee_filter" / "20250109_umbra05_csi_lee.tif"
    csi_lee_b = out / "csi" / "03_lee_filter" / "20250110_umbra05_csi_lee.tif"
    ch_dir = out / "csi" / "change_detection"
    ch_dir.mkdir(parents=True, exist_ok=True)
    ch_tif = ch_dir / "jan10_minus_jan9_abs_byte.tif"
    ch_png = ch_dir / "jan10_minus_jan9_abs_preview.png"

    if csi_lee_a.is_file() and csi_lee_b.is_file():
        ds1 = gdal.Open(str(csi_lee_a))
        ds2 = gdal.Open(str(csi_lee_b))
        if ds1 and ds2 and ds1.RasterXSize == ds2.RasterXSize and ds1.RasterYSize == ds2.RasterYSize:
            a = ds1.GetRasterBand(1).ReadAsArray().astype(np.float64)
            b = ds2.GetRasterBand(1).ReadAsArray().astype(np.float64)
            d = np.abs(b - a)
            m = (a > 0) | (b > 0)
            d = np.where(m, d, 0.0)
            dmax = max(float(np.max(d)), 1.0)
            outb = (d / dmax * 255.0).clip(0, 255).astype(np.uint8)
            drv = gdal.GetDriverByName("GTiff")
            w, h = outb.shape[1], outb.shape[0]
            ods = drv.Create(
                str(ch_tif),
                w,
                h,
                1,
                gdal.GDT_Byte,
                options=["COMPRESS=LZW", "TILED=YES"],
            )
            ods.SetGeoTransform(ds1.GetGeoTransform())
            ods.SetProjection(ds1.GetProjection())
            ods.GetRasterBand(1).WriteArray(outb)
            ods.GetRasterBand(1).SetNoDataValue(0)
            ods.FlushCache()
            ods = None
            print("Wrote", ch_tif)
        else:
            print(
                "Lee rasters missing or different dimensions; skip change map.",
                file=sys.stderr,
            )
        ds1 = None
        ds2 = None
    else:
        print("CSI Lee files not found; run slide pipeline first.", file=sys.stderr)

    if ch_tif.is_file():
        subprocess.run(
            [
                str(gdal_translate),
                "-of",
                "PNG",
                "-outsize",
                "800",
                "800",
                str(ch_tif),
                str(ch_png),
            ],
            check=False,
        )
        print("Wrote", ch_png)

    palisades = args.umbra_root.parent.parent
    planet = palisades / "planet" / "10" / "20250110_185256_28_24e1_3B_Visual.tif"
    pl_png = out / "misalignment" / "work" / "planet_preview_800.png"
    pl_png.parent.mkdir(parents=True, exist_ok=True)
    if planet.is_file():
        subprocess.run(
            [
                str(gdal_translate),
                "-of",
                "PNG",
                "-b",
                "1",
                "-outsize",
                "800",
                "800",
                str(planet),
                str(pl_png),
            ],
            check=False,
        )

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.image as mpimg
    import matplotlib.pyplot as plt

    p1 = out / "csi" / "04_exports_for_slide" / "20250109_umbra05_csi_lee_preview.png"
    p2 = out / "csi" / "04_exports_for_slide" / "20250110_umbra05_csi_lee_preview.png"

    fig, axes = plt.subplots(2, 2, figsize=(14, 14))
    panels = [
        (axes[0, 0], pl_png, "Planet Jan 10 (band 1, 800 px)"),
        (axes[0, 1], p1, "Umbra CSI Jan 9 — Lee (preview)"),
        (axes[1, 0], p2, "Umbra CSI Jan 10 — Lee (preview)"),
        (axes[1, 1], ch_png, "|Jan 10 − Jan 9| Lee (preview)"),
    ]
    for ax, path, title in panels:
        if path.is_file():
            try:
                ax.imshow(mpimg.imread(str(path)))
            except Exception as exc:
                ax.text(0.5, 0.5, f"Read error\n{path}\n{exc}", ha="center", fontsize=8)
        else:
            ax.text(0.5, 0.5, f"Missing\n{path.name}", ha="center", fontsize=9)
        ax.set_title(title, fontsize=11)
        ax.axis("off")

    fig.suptitle(
        "Palisades — Umbra deliverable summary\n"
        "(Run: pipeline → misalignment → this script; CRS in GeoTIFFs as authored)",
        fontsize=12,
    )
    plt.tight_layout()
    slide_png = out / "Umbra_deliverable_summary_slide.png"
    plt.savefig(slide_png, dpi=150, bbox_inches="tight")
    plt.close()
    print("Wrote", slide_png)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

