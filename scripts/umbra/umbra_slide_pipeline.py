#!/usr/bin/env python3
"""
Umbra slide pipeline: 0–255 check/copy → histogram equalization (gdalenhance) → Lee filter → PNG preview.

Designed to run with QGIS's Python (has numpy, scipy, osgeo.gdal):
  cmd /c "cd /d C:\\Program Files\\QGIS 3.44.7\\bin && python-qgis.bat C:\\path\\to\\umbra_slide_pipeline.py"

Or pass --qgis-bin to override QGIS installation folder (parent of bin/).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def run_cmd(args: list[str], env: dict | None = None) -> None:
    print("+", " ".join(args))
    r = subprocess.run(args, env=env, capture_output=True, text=True)
    if r.stdout:
        print(r.stdout)
    if r.stderr:
        print(r.stderr, file=sys.stderr)
    if r.returncode != 0:
        raise RuntimeError(f"Command failed ({r.returncode}): {' '.join(args)}")


def gdal_info_stats(gdalinfo: Path, tif: Path) -> dict:
    r = subprocess.run(
        [str(gdalinfo), "-stats", "-json", str(tif)],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    return json.loads(r.stdout)


def parse_band_minmax(info: dict) -> list[tuple[float, float]]:
    out = []
    for b in info.get("bands", []):
        mn = float(b.get("minimum", float("nan")))
        mx = float(b.get("maximum", float("nan")))
        out.append((mn, mx))
    return out


def lee_filter_band(
    arr,
    win: int = 7,
    noise_variance: float = 400.0,
):
    """Simple Lee-style speckle reduction (additive noise model on float work array)."""
    import numpy as np
    from scipy.ndimage import uniform_filter

    x = arr.astype(np.float64)
    mean = uniform_filter(x, size=win, mode="nearest")
    mean2 = uniform_filter(x**2, size=win, mode="nearest")
    var = np.clip(mean2 - mean**2, 1e-6, None)
    k = np.clip((var - noise_variance) / var, 0.0, 1.0)
    out = mean + k * (x - mean)
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def apply_lee_gdal(
    inp: Path,
    outp: Path,
    win: int,
    noise_variance: float,
) -> None:
    from osgeo import gdal

    gdal.DontUseExceptions()
    ds = gdal.Open(str(inp), gdal.GA_ReadOnly)
    if ds is None:
        raise RuntimeError(f"Could not open {inp}")
    drv = gdal.GetDriverByName("GTiff")
    bands = ds.RasterCount
    xsize, ysize = ds.RasterXSize, ds.RasterYSize
    gt = ds.GetGeoTransform()
    proj = ds.GetProjection()
    out_ds = drv.Create(
        str(outp),
        xsize,
        ysize,
        bands,
        gdal.GDT_Byte,
        options=["COMPRESS=LZW", "TILED=YES", "BIGTIFF=IF_SAFER"],
    )
    if out_ds is None:
        raise RuntimeError(f"Could not create {outp}")
    out_ds.SetGeoTransform(gt)
    out_ds.SetProjection(proj)
    for i in range(1, bands + 1):
        band = ds.GetRasterBand(i)
        arr = band.ReadAsArray()
        nodata = band.GetNoDataValue()
        filtered = lee_filter_band(arr, win=win, noise_variance=noise_variance)
        if nodata is not None and int(nodata) == 0:
            filtered = filtered.copy()
            filtered[arr == 0] = 0
        ob = out_ds.GetRasterBand(i)
        ob.WriteArray(filtered)
        if nodata is not None:
            ob.SetNoDataValue(nodata)
        ob.FlushCache()
    out_ds.FlushCache()
    out_ds = None
    ds = None


def process_one(
    *,
    gdal_translate: Path,
    gdalenhance: Path,
    gdalinfo: Path,
    src: Path,
    out_root: Path,
    stem: str,
    lee_win: int,
    lee_noise: float,
    png_max_dim: int,
) -> None:
    d01 = out_root / "01_check_0_255"
    d02 = out_root / "02_hist_eq"
    d03 = out_root / "03_lee_filter"
    d04 = out_root / "04_exports_for_slide"
    for d in (d01, d02, d03, d04):
        d.mkdir(parents=True, exist_ok=True)

    info = gdal_info_stats(gdalinfo, src)
    mm = parse_band_minmax(info)
    meta_path = d01 / f"{stem}_stats.json"
    meta_path.write_text(
        json.dumps({"source": str(src), "bands_minmax": mm}, indent=2),
        encoding="utf-8",
    )

    p01 = d01 / f"{stem}_byte.tif"
    gmin = min(m[0] for m in mm if m[0] == m[0])
    gmax = max(m[1] for m in mm if m[1] == m[1])
    if int(gmax) <= int(gmin):
        gmax = gmin + 1
    args_simple = [
        str(gdal_translate),
        "-ot",
        "Byte",
        "-scale",
        str(int(gmin)),
        str(int(gmax)),
        "0",
        "255",
        str(src),
        str(p01),
        "-co",
        "COMPRESS=LZW",
        "-co",
        "TILED=YES",
        "-co",
        "BIGTIFF=IF_SAFER",
    ]
    run_cmd(args_simple)

    p02 = d02 / f"{stem}_histeq.tif"
    run_cmd(
        [
            str(gdalenhance),
            "-equalize",
            "-ot",
            "Byte",
            "-of",
            "GTiff",
            "-co",
            "COMPRESS=LZW",
            "-co",
            "TILED=YES",
            str(p01),
            str(p02),
        ]
    )

    p03 = d03 / f"{stem}_lee.tif"
    p03_tmp = d03 / f"{stem}_lee.tif.new"
    if p03_tmp.exists():
        try:
            p03_tmp.unlink()
        except OSError:
            pass
    apply_lee_gdal(p02, p03_tmp, win=lee_win, noise_variance=lee_noise)
    try:
        os.replace(p03_tmp, p03)
    except OSError:
        raise RuntimeError(
            f"Could not replace {p03} with new Lee output ({p03_tmp}). "
            "Close any app using the TIF (Explorer preview, QGIS, Drive sync) and retry."
        ) from None

    p04 = d04 / f"{stem}_lee_preview.png"
    w = info["size"][0]
    h = info["size"][1]
    scale = min(1.0, png_max_dim / max(w, h))
    pct = int(round(100 * scale))
    pct = max(1, min(100, pct))
    run_cmd(
        [
            str(gdal_translate),
            "-of",
            "PNG",
            "-outsize",
            f"{pct}%",
            f"{pct}%",
            str(p03),
            str(p04),
        ]
    )
    p04b = d04 / f"{stem}_histeq_preview.png"
    run_cmd(
        [
            str(gdal_translate),
            "-of",
            "PNG",
            "-outsize",
            f"{pct}%",
            f"{pct}%",
            str(p02),
            str(p04b),
        ]
    )


def write_georef_summary(gdalinfo: Path, paths: list[Path], out_txt: Path) -> None:
    lines = []
    for p in paths:
        if not p.exists():
            lines.append(f"MISSING: {p}\n")
            continue
        r = subprocess.run(
            [str(gdalinfo), "-nomd", str(p)],
            capture_output=True,
            text=True,
        )
        lines.append(f"=== {p} ===\n")
        lines.append(r.stdout if r.stdout else r.stderr)
        lines.append("\n")
    out_txt.write_text("".join(lines), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="Umbra CSI/GEC slide preprocessing pipeline")
    ap.add_argument(
        "--qgis-bin",
        type=Path,
        default=Path(r"C:\Program Files\QGIS 3.44.7\bin"),
        help="Path to QGIS .../bin (contains gdal_translate, gdalenhance, python-qgis.bat)",
    )
    ap.add_argument(
        "--umbra-root",
        type=Path,
        default=Path(r"G:\My Drive\csda-fire\data\palisades\umbra\change detection"),
    )
    ap.add_argument(
        "--out",
        type=Path,
        dest="output_root",
        default=Path(
            r"G:\My Drive\csda-fire\data\palisades\umbra\change detection\slide_outputs"
        ),
        help="Root folder for csi/, gec/, misalignment/ (default: Google Drive slide_outputs)",
    )
    ap.add_argument("--lee-win", type=int, default=7)
    ap.add_argument("--lee-noise", type=float, default=400.0)
    ap.add_argument("--png-max-dim", type=int, default=2500)
    args = ap.parse_args()

    bin_dir = args.qgis_bin
    gdal_translate = bin_dir / "gdal_translate.exe"
    gdalenhance = bin_dir / "gdalenhance.exe"
    gdalinfo = bin_dir / "gdalinfo.exe"
    for exe in (gdal_translate, gdalenhance, gdalinfo):
        if not exe.is_file():
            print(f"Missing {exe}. Install QGIS or pass --qgis-bin.", file=sys.stderr)
            return 2

    out_repo = args.output_root
    out_repo.mkdir(parents=True, exist_ok=True)

    csi_dir = args.umbra_root / "csi"
    gec_dir = args.umbra_root / "gec"

    jobs = [
        (csi_dir / "2025-01-09-17-58-25_UMBRA-05_CSI.tif", out_repo / "csi", "20250109_umbra05_csi"),
        (csi_dir / "2025-01-10-04-31-57_UMBRA-05_CSI.tif", out_repo / "csi", "20250110_umbra05_csi"),
        (gec_dir / "2025-01-09-17-58-25_UMBRA-05_GEC.tif", out_repo / "gec", "20250109_umbra05_gec"),
        (gec_dir / "2025-01-10-04-31-57_UMBRA-05_GEC.tif", out_repo / "gec", "20250110_umbra05_gec"),
    ]

    for src, oroot, stem in jobs:
        if not src.is_file():
            print(f"SKIP (not found): {src}", file=sys.stderr)
            continue
        print(f"\n>>> Processing {src.name} -> {oroot / stem}\n")
        process_one(
            gdal_translate=gdal_translate,
            gdalenhance=gdalenhance,
            gdalinfo=gdalinfo,
            src=src,
            out_root=oroot,
            stem=stem,
            lee_win=args.lee_win,
            lee_noise=args.lee_noise,
            png_max_dim=args.png_max_dim,
        )

    mis = out_repo / "misalignment"
    mis.mkdir(parents=True, exist_ok=True)
    palisades = args.umbra_root.parent.parent
    ref_list = [
        csi_dir / "2025-01-10-04-31-57_UMBRA-05_CSI.tif",
        palisades / "planet" / "10" / "20250110_185256_28_24e1_3B_Visual.tif",
        palisades
        / "landsat"
        / "landsat_visual_2025-01-14_LC09_L2SP_041036_20250114_clip_5km_utm11n_colorcorrection.tif",
        palisades
        / "sentinel"
        / "s2_visual_2025-01-12_T11SLT_20250112_clip_5km_utm11n_colorcorrection.tif",
    ]
    write_georef_summary(
        gdalinfo,
        ref_list,
        mis / "georef_gdalinfo_summary.txt",
    )
    print(f"\nDone. Outputs under: {out_repo}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

