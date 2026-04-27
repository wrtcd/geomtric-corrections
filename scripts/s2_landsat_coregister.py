#!/usr/bin/env python3
"""
Geometrically align Sentinel-2 and Landsat by warping the **source** raster to the
**reference** grid (same CRS, transform, width, height). Use a visual COG/GeoTIFF
(L2 surface reflectance or a derived RGB) for each.

Typical (compare at Landsat 30 m):
  py -3 scripts/s2_landsat_coregister.py -r landsat_30m.tif -s sentinel2_10m.tif -o s2_on_landsat_grid.tif

Typical (compare at Sentinel-2 10 m — upsamples Landsat):
  py -3 scripts/s2_landsat_coregister.py -r sentinel2_10m.tif -s landsat_30m.tif -o landsat_on_s2_grid.tif

Requires: rasterio (and GDAL JP2 if reading Sentinel-2 L2A JP2 directly).

Optional --report-shift: phase correlation on one band to estimate residual sub-pixel offset after warp.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np


def _resampling(name: str):
    from rasterio.warp import Resampling

    return {
        "nearest": Resampling.nearest,
        "bilinear": Resampling.bilinear,
        "cubic": Resampling.cubic,
        "cubic_spline": Resampling.cubic_spline,
        "lanczos": Resampling.lanczos,
    }[name]


def warp_to_reference(
    source: Path,
    reference: Path,
    out: Path,
    resampling,
    use_source_nodata: bool,
) -> None:
    import rasterio
    from rasterio.warp import reproject

    with rasterio.open(reference) as ref:
        h, w = ref.height, ref.width
        dst_t = ref.transform
        dst_crs = ref.crs
        nod = ref.nodata

    with rasterio.open(source) as src:
        n = src.count
        dst = np.empty((n, h, w), dtype=np.float32)
        for i in range(1, n + 1):
            sn = src.nodata if use_source_nodata else None
            reproject(
                source=rasterio.band(src, i),
                destination=dst[i - 1],
                src_transform=src.transform,
                src_crs=src.crs,
                src_nodata=sn,
                dst_transform=dst_t,
                dst_crs=dst_crs,
                resampling=resampling,
            )
        if nod is not None:
            for i in range(n):
                b = dst[i]
                b[~np.isfinite(b)] = nod
                if sn is not None and np.isfinite(sn):
                    b[b == float(sn)] = nod
                dst[i] = b

    out_profile = {
        "driver": "GTiff",
        "width": w,
        "height": h,
        "count": n,
        "crs": dst_crs,
        "transform": dst_t,
        "dtype": np.float32,
        "compress": "lzw",
        "tiled": True,
        "blockxsize": 256,
        "blockysize": 256,
    }
    if nod is not None:
        out_profile["nodata"] = float(nod)

    with rasterio.open(out, "w", **out_profile) as o:
        o.write(dst)
        o.update_tags(
            warped_from=str(source.resolve()),
            reference_grid=str(reference.resolve()),
        )


def phase_correlation_shift(a: np.ndarray, b: np.ndarray) -> tuple[float, float, float]:
    a = (a - np.mean(a)) / (np.std(a) + 1e-9)
    b = (b - np.mean(b)) / (np.std(b) + 1e-9)
    fa = np.fft.fft2(a)
    fb = np.fft.fft2(b)
    cross = fa * np.conj(fb)
    cross /= np.maximum(np.abs(cross), 1e-12)
    corr = np.real(np.fft.ifft2(cross))
    corr = np.fft.fftshift(corr)
    peak_idx = np.unravel_index(int(np.argmax(corr)), corr.shape)
    hh, ww = a.shape
    dy = float(peak_idx[0] - hh // 2)
    dx = float(peak_idx[1] - ww // 2)
    peak = float(corr[peak_idx])
    return dx, dy, peak


def report_shift_after_warp(
    ref_path: Path, warped_path: Path, band: int, max_side: int = 1200
) -> None:
    import rasterio

    try:
        from scipy.ndimage import zoom
    except ImportError as e:
        print("scipy required for --report-shift downsampling; pip install scipy", file=sys.stderr)
        raise e

    with rasterio.open(ref_path) as r0:
        a0 = r0.read(band).astype("float64")
        gsd = float(r0.res[0])
    with rasterio.open(warped_path) as r1:
        a1 = r1.read(band).astype("float64")
    h, w = a0.shape
    if max(h, w) > max_side:
        s = max_side / max(h, w)
        nh, nw = max(4, int(h * s)), max(4, int(w * s))
        a0 = zoom(a0, (nh / h, nw / w), order=1)
        a1 = zoom(a1, (nh / h, nw / w), order=1)
    m = a0 * a1
    a0 = np.where(m > 0, a0, 0.0)
    a1 = np.where(m > 0, a1, 0.0)
    dx, dy, peak = phase_correlation_shift(a0, a1)
    print(
        f"Phase correlation (band {band}): warped vs reference  "
        f"dx={dx:+.2f} px, dy={dy:+.2f} px, peak={peak:.4f}  "
        f"(~{abs(dx) * gsd:.1f} m E, {abs(dy) * gsd:.1f} m N at ref {gsd} m/px)"
    )


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Warp Sentinel-2 or Landsat to match the other raster's grid (geometric co-registration)."
    )
    ap.add_argument(
        "-r",
        "--reference",
        type=Path,
        required=True,
        help="Reference GeoTIFF: output uses this CRS, extent, resolution, and dimensions.",
    )
    ap.add_argument(
        "-s",
        "--source",
        type=Path,
        required=True,
        help="Image to reproject to the reference grid (Sentinel-2 or Landsat COG/GeoTIFF/JP2).",
    )
    ap.add_argument("-o", "--output", type=Path, required=True, help="Output GeoTIFF path.")
    ap.add_argument(
        "--resampling",
        default="bilinear",
        choices=["nearest", "bilinear", "cubic", "cubic_spline", "lanczos"],
    )
    ap.add_argument(
        "--use-source-nodata",
        action="store_true",
        help="Pass source NoData into reproject (helps masked L2).",
    )
    ap.add_argument(
        "--report-shift",
        action="store_true",
        help="Run phase correlation on one band: residual shift of warped layer vs reference.",
    )
    ap.add_argument("--report-band", type=int, default=1, help="Band index for --report-shift (1-based).")
    args = ap.parse_args()

    if not args.reference.is_file():
        print(f"Missing reference: {args.reference}", file=sys.stderr)
        return 1
    if not args.source.is_file():
        print(f"Missing source: {args.source}", file=sys.stderr)
        return 1

    try:
        warp_to_reference(
            args.source,
            args.reference,
            args.output,
            _resampling(args.resampling),
            args.use_source_nodata,
        )
    except Exception as e:
        print(f"Warp failed: {e}", file=sys.stderr)
        return 1

    print("Wrote:", args.output.resolve())
    if args.report_shift:
        report_shift_after_warp(args.reference, args.output, args.report_band)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
