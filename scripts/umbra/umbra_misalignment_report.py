#!/usr/bin/env python3
"""
Numerical misalignment (Umbra vs Planet / Landsat / Sentinel).

1. Reprojects all inputs to EPSG:32611 (WGS 84 / UTM 11N) via gdalwarp.
2. Uses intersection of axis-aligned bounds in UTM.
3. Warps Umbra and each reference to the SAME -te and -ts (default 2048 px) for fair comparison.
4. Estimates sub-pixel shift with phase correlation on normalized single-band patches.
5. Writes slide_outputs/misalignment/pixel_offsets.md (+ JSON).

Run with QGIS Python (numpy + GDAL):
  cd /d "C:\\Program Files\\QGIS 3.44.7\\bin"
  call python-qgis.bat "path\\to\\umbra_misalignment_report.py"
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np


def run_cmd(args: list[str]) -> None:
    print("+", " ".join(str(a) for a in args))
    r = subprocess.run(args, capture_output=True, text=True)
    if r.stdout:
        print(r.stdout)
    if r.stderr:
        print(r.stderr, file=sys.stderr)
    if r.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(str(a) for a in args)}")


def gdal_info_json(gdalinfo: Path, tif: Path) -> dict:
    r = subprocess.run(
        [str(gdalinfo), "-json", str(tif)],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    return json.loads(r.stdout)


def extent_utm_from_info(j: dict) -> tuple[float, float, float, float] | None:
    """Return xmin, ymin, xmax, ymax in projected CRS (north-up GeoTIFF)."""
    gt = j.get("geoTransform")
    size = j.get("size")
    if not gt or not size or len(gt) < 6:
        return None
    w, h = int(size[0]), int(size[1])
    x0, px, rx, y0, ry, py = gt[0], gt[1], gt[2], gt[3], gt[4], gt[5]
    # corners: (0,0), (w,0), (w,h), (0,h)
    xs = [x0, x0 + w * px + 0 * rx, x0 + w * px + h * rx, x0 + 0 * px + h * rx]
    ys = [y0, y0 + w * ry + 0 * py, y0 + w * ry + h * py, y0 + 0 * ry + h * py]
    return min(xs), min(ys), max(xs), max(ys)


def bbox_center(box: tuple[float, float, float, float]) -> tuple[float, float]:
    xmin, ymin, xmax, ymax = box
    return (xmin + xmax) / 2.0, (ymin + ymax) / 2.0


def intersect_extents(*boxes: tuple[float, float, float, float]) -> tuple[float, float, float, float] | None:
    xmin = max(b[0] for b in boxes)
    ymin = max(b[1] for b in boxes)
    xmax = min(b[2] for b in boxes)
    ymax = min(b[3] for b in boxes)
    if xmax <= xmin or ymax <= ymin:
        return None
    return xmin, ymin, xmax, ymax


def gdalwarp_te_ts(
    gdalwarp: Path,
    src: Path,
    dst: Path,
    te: tuple[float, float, float, float],
    ts_w: int,
    ts_h: int,
    band: int | None = None,
) -> None:
    args = [
        str(gdalwarp),
        "-overwrite",
        "-t_srs",
        "EPSG:32611",
        "-r",
        "bilinear",
        "-te",
        str(te[0]),
        str(te[1]),
        str(te[2]),
        str(te[3]),
        "-ts",
        str(ts_w),
        str(ts_h),
        "-of",
        "GTiff",
        "-co",
        "COMPRESS=LZW",
    ]
    if band is not None:
        args.extend(["-b", str(band)])
    args.extend([str(src), str(dst)])
    run_cmd(args)


def gdalwarp_to_utm(gdalwarp: Path, src: Path, dst: Path, band: int | None = None) -> None:
    args = [
        str(gdalwarp),
        "-overwrite",
        "-t_srs",
        "EPSG:32611",
        "-r",
        "bilinear",
        "-of",
        "GTiff",
        "-co",
        "COMPRESS=LZW",
    ]
    if band is not None:
        args.extend(["-b", str(band)])
    args.extend([str(src), str(dst)])
    run_cmd(args)


def read_band_gdal(path: Path, band: int = 1):
    from osgeo import gdal

    gdal.DontUseExceptions()
    ds = gdal.Open(str(path), gdal.GA_ReadOnly)
    if ds is None:
        raise RuntimeError(f"Cannot open {path}")
    arr = ds.GetRasterBand(band).ReadAsArray().astype("float64")
    ds = None
    return arr


def phase_correlation_shift(a, b):
    """Return (dx, dy, peak) where b is shifted by (dx,dy) to align with a (same shape)."""
    a = (a - np.mean(a)) / (np.std(a) + 1e-9)
    b = (b - np.mean(b)) / (np.std(b) + 1e-9)
    fa = np.fft.fft2(a)
    fb = np.fft.fft2(b)
    cross = fa * np.conj(fb)
    cross /= np.maximum(np.abs(cross), 1e-12)
    corr = np.real(np.fft.ifft2(cross))
    corr = np.fft.fftshift(corr)
    peak_idx = np.unravel_index(int(np.argmax(corr)), corr.shape)
    h, w = a.shape
    dy = peak_idx[0] - h // 2
    dx = peak_idx[1] - w // 2
    peak = float(corr[peak_idx])
    return dx, dy, peak


def sobel_mag(a):
    from scipy import ndimage

    gx = ndimage.sobel(a, axis=1, mode="nearest")
    gy = ndimage.sobel(a, axis=0, mode="nearest")
    return np.hypot(gx, gy)


def roll2d(a, dx, dy):
    return np.roll(np.roll(a, dy, axis=0), dx, axis=1)


def ncc_at_shift(ref, mov, dx, dy):
    """Normalized cross-correlation after shifting mov by (dx,dy) vs ref."""
    m = roll2d(mov, dx, dy)
    v = (ref > 1e-8) & (m > 1e-8) & np.isfinite(ref) & np.isfinite(m)
    if int(np.sum(v)) < 2000:
        return -1.0
    x = ref[v] - float(np.mean(ref[v]))
    y = m[v] - float(np.mean(m[v]))
    denom = float(np.linalg.norm(x) * np.linalg.norm(y) + 1e-12)
    return float(np.dot(x, y) / denom)


def search_ncc_best(ref, mov, r: int) -> tuple[int, int, float]:
    """Brute-force integer shifts in [-r,r] for max NCC."""
    best_s = -2.0
    best = (0, 0)
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            s = ncc_at_shift(ref, mov, dx, dy)
            if s > best_s:
                best_s = s
                best = (dx, dy)
    return best[0], best[1], float(best_s)


def downsample_mean(a, out_w: int, out_h: int):
    """Fast downsample (bilinear)."""
    from scipy.ndimage import zoom

    h, w = a.shape
    zx = out_w / w
    zy = out_h / h
    return zoom(a, (zy, zx), order=1)


def ncc_search_downscaled(
    ref_full, mov_full, r_full: int, max_side: int = 384
) -> tuple[int, int, float]:
    """
    Search NCC on downscaled arrays, return (dx, dy, score) in **full** pixel units.
    """
    h, w = ref_full.shape
    side = min(max_side, h, w)
    if side < 32:
        return 0, 0, -1.0
    ref_s = downsample_mean(ref_full, side, side)
    mov_s = downsample_mean(mov_full, side, side)
    scale = float(w) / float(side)
    r_s = max(2, int(round(r_full / scale)))
    r_s = min(r_s, side // 4)
    dxs, dys, sc = search_ncc_best(ref_s, mov_s, r_s)
    return int(round(dxs * scale)), int(round(dys * scale)), sc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--qgis-bin",
        type=Path,
        default=Path(r"C:\Program Files\QGIS 3.44.7\bin"),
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
    )
    ap.add_argument("--grid", type=int, default=2048, help="Common grid width/height in pixels")
    ap.add_argument(
        "--ncc-range",
        type=int,
        default=80,
        help="Search ±pixels for edge NCC (full common grid; search uses downscaled copy)",
    )
    ap.add_argument("--umbra-band", type=int, default=1)
    ap.add_argument("--ref-band", type=int, default=1, help="Band for Planet/Landsat/Sentinel")
    args = ap.parse_args()

    bin_dir = args.qgis_bin
    gdalwarp = bin_dir / "gdalwarp.exe"
    gdalinfo = bin_dir / "gdalinfo.exe"
    if not gdalwarp.is_file() or not gdalinfo.is_file():
        print("Missing gdalwarp/gdalinfo in --qgis-bin", file=sys.stderr)
        return 2

    palisades = args.umbra_root.parent.parent
    umbra_csi = args.umbra_root / "csi" / "2025-01-10-04-31-57_UMBRA-05_CSI.tif"
    planet = palisades / "planet" / "10" / "20250110_185256_28_24e1_3B_Visual.tif"
    landsat = (
        palisades
        / "landsat"
        / "landsat_visual_2025-01-14_LC09_L2SP_041036_20250114_clip_5km_utm11n_colorcorrection.tif"
    )
    sentinel = (
        palisades
        / "sentinel"
        / "s2_visual_2025-01-12_T11SLT_20250112_clip_5km_utm11n_colorcorrection.tif"
    )

    work = args.output_root / "misalignment" / "work"
    work.mkdir(parents=True, exist_ok=True)

    for p in (umbra_csi, planet, landsat, sentinel):
        if not p.is_file():
            print(f"WARNING missing file: {p}", file=sys.stderr)

    u_warp = work / "umbra_32611.tif"
    p_warp = work / "planet_32611.tif"
    l_warp = work / "landsat_32611.tif"
    s_warp = work / "sentinel_32611.tif"

    if umbra_csi.is_file():
        gdalwarp_to_utm(gdalwarp, umbra_csi, u_warp, band=args.umbra_band)
    if planet.is_file():
        gdalwarp_to_utm(gdalwarp, planet, p_warp, band=args.ref_band)
    if landsat.is_file():
        gdalwarp_to_utm(gdalwarp, landsat, l_warp, band=args.ref_band)
    if sentinel.is_file():
        gdalwarp_to_utm(gdalwarp, sentinel, s_warp, band=args.ref_band)

    refs: list[tuple[str, str, Path]] = []
    if planet.is_file():
        refs.append(("planet", "Planet (Jan 10 visual)", p_warp))
    if landsat.is_file():
        refs.append(("landsat", "Landsat-9 visual (Jan 14 clip)", l_warp))
    if sentinel.is_file():
        refs.append(("sentinel", "Sentinel-2 visual (Jan 12 clip)", s_warp))

    if not u_warp.is_file() or not refs:
        print("Need Umbra + at least one reference after warp.", file=sys.stderr)
        return 3

    ju = gdal_info_json(gdalinfo, u_warp)
    eu = extent_utm_from_info(ju)
    gtu = ju.get("geoTransform")
    if not eu or not gtu:
        print("Could not read Umbra UTM extent", file=sys.stderr)
        return 4

    rows = []
    g = args.grid
    for rid, label, ref_path in refs:
        if not ref_path.is_file():
            continue
        jr = gdal_info_json(gdalinfo, ref_path)
        er = extent_utm_from_info(jr)
        gtr = jr.get("geoTransform")
        if not er or not gtr:
            rows.append({"reference_id": rid, "reference": label, "status": "no_extent"})
            continue
        inter = intersect_extents(eu, er)
        if inter is None:
            rows.append(
                {
                    "reference_id": rid,
                    "reference": label,
                    "status": "no_overlap",
                    "umbra_extent_utm": list(eu),
                    "ref_extent_utm": list(er),
                }
            )
            continue

        xmin, ymin, xmax, ymax = inter
        te = (xmin, ymin, xmax, ymax)
        u_sub = work / f"grid_umbra_{rid}.tif"
        r_sub = work / f"grid_ref_{rid}.tif"
        gdalwarp_te_ts(gdalwarp, u_warp, u_sub, te, g, g, band=1)
        gdalwarp_te_ts(gdalwarp, ref_path, r_sub, te, g, g, band=1)

        au = read_band_gdal(u_sub, 1)
        ar = read_band_gdal(r_sub, 1)
        dx, dy, peak = phase_correlation_shift(ar, au)
        dx, dy = int(dx), int(dy)
        peak = float(peak)

        px_m = (xmax - xmin) / g
        py_m = (ymax - ymin) / g
        meters_e = dx * px_m
        meters_n = -dy * py_m

        ref_px_m_x = abs(float(gtr[1]))
        ref_px_m_y = abs(float(gtr[5]))
        ref_px_m = (ref_px_m_x + ref_px_m_y) / 2.0

        umbra_px_m_x = abs(float(gtu[1]))
        umbra_px_m_y = abs(float(gtu[5]))
        umbra_px_m = (umbra_px_m_x + umbra_px_m_y) / 2.0

        dist_m = (meters_e**2 + meters_n**2) ** 0.5
        dist_ref_px = dist_m / ref_px_m if ref_px_m > 0 else None
        dist_umbra_px = dist_m / umbra_px_m if umbra_px_m > 0 else None

        overlap_w_m = float(xmax - xmin)
        overlap_h_m = float(ymax - ymin)
        overlap_center = bbox_center(te)

        phase_reliable = peak >= 0.05

        au_f = np.where(np.isfinite(au), au, 0.0).astype(np.float64)
        ar_f = np.where(np.isfinite(ar), ar, 0.0).astype(np.float64)
        e_u = sobel_mag(au_f)
        e_r = sobel_mag(ar_f)
        eu_n = (e_u - float(np.mean(e_u))) / (float(np.std(e_u)) + 1e-9)
        er_n = (e_r - float(np.mean(e_r))) / (float(np.std(e_r)) + 1e-9)
        edx, edy, epeak = phase_correlation_shift(er_n, eu_n)
        edx, edy = int(edx), int(edy)
        epeak = float(epeak)
        edge_reliable = epeak >= 0.05
        meters_e_edge = float(edx * px_m)
        meters_n_edge = float(-edy * py_m)
        dist_m_edge = float((meters_e_edge**2 + meters_n_edge**2) ** 0.5)

        ndx, ndy, ncc_best = ncc_search_downscaled(er_n, eu_n, args.ncc_range, max_side=384)
        ncc_tier = "high" if ncc_best >= 0.12 else "marginal" if ncc_best >= 0.05 else "weak"
        ncc_reliable = ncc_best >= 0.12
        meters_e_ncc = float(ndx * px_m)
        meters_n_ncc = float(-ndy * py_m)
        dist_m_ncc = float((meters_e_ncc**2 + meters_n_ncc**2) ** 0.5)
        dist_ref_px_ncc = dist_m_ncc / ref_px_m if ref_px_m > 0 else None
        dist_umbra_px_ncc = dist_m_ncc / umbra_px_m if umbra_px_m > 0 else None

        rows.append(
            {
                "reference_id": rid,
                "reference": label,
                "status": "ok",
                "crs": "EPSG:32611",
                "overlap_utm_te": list(te),
                "overlap_width_m": overlap_w_m,
                "overlap_height_m": overlap_h_m,
                "overlap_center_utm_easting": float(overlap_center[0]),
                "overlap_center_utm_northing": float(overlap_center[1]),
                "common_grid_pixels": int(g),
                "ncc_search_half_width_pixels": int(args.ncc_range),
                "phase_correlation_peak": peak,
                "phase_correlation_reliable": phase_reliable,
                "shift_common_grid_pixels_dx_east": dx,
                "shift_common_grid_pixels_dy_south_positive": dy,
                "shift_meters_easting": float(meters_e),
                "shift_meters_northing": float(meters_n),
                "shift_magnitude_meters": float(dist_m),
                "shift_magnitude_ref_native_pixels_approx": float(dist_ref_px) if dist_ref_px is not None else None,
                "shift_magnitude_umbra_native_pixels_approx": float(dist_umbra_px) if dist_umbra_px is not None else None,
                "edge_phase_peak": epeak,
                "edge_phase_reliable": edge_reliable,
                "edge_shift_dx_east": edx,
                "edge_shift_dy_south_positive": edy,
                "edge_shift_magnitude_m": dist_m_edge,
                "ncc_best_dx_east": int(ndx),
                "ncc_best_dy_south_positive": int(ndy),
                "ncc_best_score": ncc_best,
                "ncc_quality_tier": ncc_tier,
                "ncc_reliable": ncc_reliable,
                "ncc_shift_meters_easting": meters_e_ncc,
                "ncc_shift_meters_northing": meters_n_ncc,
                "ncc_shift_magnitude_meters": dist_m_ncc,
                "ncc_shift_ref_native_pixels_approx": float(dist_ref_px_ncc) if dist_ref_px_ncc is not None else None,
                "ncc_shift_umbra_native_pixels_approx": float(dist_umbra_px_ncc) if dist_umbra_px_ncc is not None else None,
                "ref_mean_pixel_size_m": float(ref_px_m),
                "umbra_mean_pixel_size_m": float(umbra_px_m),
            }
        )

    out_md = args.output_root / "misalignment" / "pixel_offsets.md"
    out_json = args.output_root / "misalignment" / "pixel_offsets.json"

    lines = [
        "# Umbra vs reference — misalignment (numeric)",
        "",
        "**CRS for all warps:** EPSG:32611 (WGS 84 / UTM zone 11N).",
        "",
        "## Manual tie points (100% geolocation QA)",
        "",
        "1. Edit `tie_points_template.csv` (same folder): for each row, paste **Easting/Northing** from QGIS **Identify** on the **same feature** on Umbra and on the reference (CRS **EPSG:32611**).",
        "2. Run: `python scripts/umbra/apply_umbra_tie_points.py`.",
        "3. Read `tie_points_summary.md` for **mean offset in meters and ≈Planet pixels**.",
        "",
    ]

    out_md.write_text("\n".join(lines), encoding="utf-8")
    out_json.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"\nWrote {out_md}\nWrote {out_json}")

    tpl = args.output_root / "misalignment" / "tie_points_template.csv"
    tpl.write_text(
        "\ufeff"
        "point_id,feature_description,easting_umbra_map_click,northing_umbra_map_click,easting_ref_map_click,northing_ref_map_click,ref_layer_note\n"
        "1,Road intersection or sharp corner (EPSG:32611),,,,,Planet Jan10 visual\n"
        "2,Second point,,,,,Planet Jan10 visual\n"
        "3,Third point,,,,,Planet Jan10 visual\n",
        encoding="utf-8",
    )
    print(f"Wrote {tpl}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

