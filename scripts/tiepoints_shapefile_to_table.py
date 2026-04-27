# -*- coding: utf-8 -*-
"""
Build Umbra vs reference tie-point tables from two Point shapefiles.

Assumes WGS84 geographic coordinates in .shp (lon, lat), converts to UTM zone 11N (EPSG:32611 meters).

Shift convention (match Planet workflow): Umbra - Reference (east/north, meters).
"""
from __future__ import print_function

import argparse
import csv
import math
import os
import struct
import sys


def _dbf_field_layout(dbf_path, field_name="id"):
    """
    Parse dBase III/IV .dbf: return (n_records, record_length, header_len,
    offset_of_field_in_record, field_length) for a numeric/char field, or None.
    """
    with open(dbf_path, "rb") as f:
        d = f.read()
    if len(d) < 32 or d[0] not in (0x03, 0x83):
        return None
    nrec = struct.unpack_from("<I", d, 4)[0]
    hlen = struct.unpack_from("<H", d, 8)[0]
    reclen = struct.unpack_from("<H", d, 10)[0]
    if hlen < 32 or nrec < 0 or reclen < 1:
        return None
    i = 32
    off = 1  # byte 0 = deletion flag
    name_sought = str(field_name).lower()
    while i < hlen - 1 and d[i] != 0x0D:
        raw_name = d[i : i + 11]
        name = raw_name.split(b"\x00")[0].decode("ascii", errors="ignore").strip()
        ftype = chr(d[i + 11]) if i + 11 < len(d) else "?"
        flen = d[i + 16] if i + 16 < len(d) else 0
        if name.lower() == name_sought and ftype in "NF":
            return (nrec, reclen, hlen, off, int(flen))
        off += int(flen)
        i += 32
    return None


def read_dbf_field_values(dbf_path, field_name="id"):
    """Return a list of values in shapefile record order (one .dbf row per .shp point)."""
    lo = _dbf_field_layout(dbf_path, field_name=field_name)
    if not lo:
        return None
    nrec, reclen, hlen, foff, flen = lo
    with open(dbf_path, "rb") as f:
        d = f.read()
    out = []
    p = hlen
    for _ in range(nrec):
        if p + reclen > len(d):
            break
        if d[p] in (0x2A,):  # '*' deleted
            out.append(None)
        else:
            chunk = d[p + foff : p + foff + flen]
            s = chunk.decode("ascii", errors="ignore").strip()
            if not s or s == "-":
                out.append(None)
            else:
                try:
                    v = int(float(s))
                except ValueError:
                    v = s
                out.append(v)
        p += reclen
    if len(out) != nrec:
        return None
    return out


def sort_points_by_field(shp_path, points, field_name="id"):
    """
    Reorder (lon, lat) pairs using the .dbf of the same basename as shp.
    Returns (reordered_points, list_of_ids) if successful, (original_points, None) if
    the field is missing, counts mismatch, or values are not all integer ids.
    """
    if not shp_path.lower().endswith(".shp"):
        return points, None
    dbf_path = shp_path[:-4] + ".dbf"
    if not os.path.isfile(dbf_path):
        return points, None
    vals = read_dbf_field_values(dbf_path, field_name=field_name)
    if not vals or len(vals) != len(points):
        return points, None
    if any(v is None for v in vals) or not all(isinstance(v, int) for v in vals):
        return points, None
    pairs = list(zip(points, vals))
    try:
        pairs.sort(key=lambda t: t[1])
    except TypeError:
        return points, None
    o_pts = [p[0] for p in pairs]
    o_ids = [p[1] for p in pairs]
    return o_pts, o_ids


def read_points(shp_path):
    with open(shp_path, "rb") as f:
        f.seek(32)
        shape_type = struct.unpack("<i", f.read(4))[0]
        if shape_type != 1:
            raise ValueError("Expected Point shapefile (type 1), got %s" % shape_type)
        f.seek(100)
        out = []
        while True:
            hdr = f.read(8)
            if len(hdr) < 8:
                break
            _recno, content_words = struct.unpack(">ii", hdr)
            nbytes = content_words * 2
            blob = f.read(nbytes)
            if len(blob) < nbytes:
                break
            st = struct.unpack("<i", blob[0:4])[0]
            if st != 1:
                continue
            x, y = struct.unpack("<dd", blob[4:20])
            out.append((x, y))
    return out


def wgs84_lonlat_to_utm11n(lon_deg, lat_deg):
    """Return (easting, northing) in WGS84 / UTM zone 11N (meters)."""
    zone = 11
    a = 6378137.0
    f = 1.0 / 298.257223563
    k0 = 0.9996
    e = math.sqrt(f * (2.0 - f))
    e2 = e * e
    e4 = e2 * e2
    e6 = e4 * e2
    lat_rad = math.radians(lat_deg)
    lon_rad = math.radians(lon_deg)
    lon0 = math.radians(-183.0 + zone * 6.0)

    n = a / math.sqrt(1.0 - e2 * math.sin(lat_rad) ** 2)
    t = math.tan(lat_rad) ** 2
    c = (e2 / (1.0 - e2)) * math.cos(lat_rad) ** 2
    aa = math.cos(lat_rad) * (lon_rad - lon0)

    m = a * (
        (1.0 - e2 / 4.0 - 3.0 * e4 / 64.0 - 5.0 * e6 / 256.0) * lat_rad
        - (3.0 * e2 / 8.0 + 3.0 * e4 / 32.0 + 45.0 * e6 / 1024.0) * math.sin(2.0 * lat_rad)
        + (15.0 * e4 / 256.0 + 45.0 * e6 / 1024.0) * math.sin(4.0 * lat_rad)
        - (35.0 * e6 / 3072.0) * math.sin(6.0 * lat_rad)
    )

    ep2 = e2 / (1.0 - e2)
    easting = k0 * n * (
        aa
        + (1.0 - t + c) * aa ** 3 / 6.0
        + (5.0 - 18.0 * t + t * t + 72.0 * c - 58.0 * ep2) * aa ** 5 / 120.0
    )
    easting += 500000.0

    northing = k0 * (
        m
        + n
        * math.tan(lat_rad)
        * (
            aa * aa / 2.0
            + (5.0 - t + 9.0 * c + 4.0 * c * c) * aa ** 4 / 24.0
            + (61.0 - 58.0 * t + t * t + 600.0 * c - 330.0 * ep2) * aa ** 6 / 720.0
        )
    )
    if lat_deg < 0.0:
        northing += 10000000.0
    return easting, northing


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref-shp", required=True, help="Reference sensor points (lon, lat)")
    ap.add_argument("--umbra-shp", required=True, help="Umbra points (lon, lat)")
    ap.add_argument("--ref-name", default="Sentinel-2")
    ap.add_argument("--ref-gsd-m", type=float, default=10.0)
    ap.add_argument("--umbra-gsd-m", type=float, default=0.63)
    ap.add_argument(
        "--sort-by",
        default="id",
        choices=["row", "id"],
        help="Pairing: 'row' = record order in .shp; 'id' = sort by numeric .dbf field "
        "(default: id — same basename as .shp). Use 'row' for shapefiles with no id field.",
    )
    ap.add_argument(
        "--id-field",
        default="id",
        help="dBase field name when --sort-by id (default: id).",
    )
    ap.add_argument("--out-md", default="-")
    ap.add_argument(
        "--out-csv",
        default="",
        help="Write per-tie-point table as UTF-8 CSV (Excel-friendly).",
    )
    ap.add_argument(
        "--summary-csv",
        default="",
        help="Write summary metrics CSV to this path. If set, the default "
        "<out-csv>_summary.csv is not written. If --out-csv is set and this is "
        "omitted, summary still goes to <out-csv>_summary.csv unless --no-summary-csv.",
    )
    ap.add_argument(
        "--no-summary-csv",
        action="store_true",
        help="With --out-csv, skip writing any summary CSV.",
    )
    args = ap.parse_args()

    ref_pts = read_points(args.ref_shp)
    umb_pts = read_points(args.umbra_shp)
    if len(ref_pts) != len(umb_pts):
        print(
            "ERROR: point count mismatch ref=%d umbra=%d"
            % (len(ref_pts), len(umb_pts)),
            file=sys.stderr,
        )
        return 2

    if args.sort_by == "id":
        r_sort, r_ids = sort_points_by_field(
            args.ref_shp, ref_pts, field_name=args.id_field
        )
        u_sort, u_ids = sort_points_by_field(
            args.umbra_shp, umb_pts, field_name=args.id_field
        )
        if r_ids is not None and u_ids is not None:
            if r_ids != u_ids:
                print(
                    "ERROR: %r values differ: ref %r vs other %r"
                    % (args.id_field, r_ids, u_ids),
                    file=sys.stderr,
                )
                return 2
            ref_pts, umb_pts = r_sort, u_sort
        elif r_ids is None and u_ids is None:
            print(
                "NOTE: no integer %r in one or both .dbf; using .shp record order."
                % (args.id_field,),
                file=sys.stderr,
            )
        else:
            print(
                "ERROR: %r only in one .dbf; add field to both or use --sort-by row"
                % (args.id_field,),
                file=sys.stderr,
            )
            return 2

    rows = []
    for i, ((lon_r, lat_r), (lon_u, lat_u)) in enumerate(zip(ref_pts, umb_pts), 1):
        er, nr = wgs84_lonlat_to_utm11n(lon_r, lat_r)
        eu, nu = wgs84_lonlat_to_utm11n(lon_u, lat_u)
        de = eu - er
        dn = nu - nr
        dist = math.hypot(de, dn)
        rows.append(
            {
                "pt": i,
                "re": er,
                "rn": nr,
                "ue": eu,
                "un": nu,
                "de": de,
                "dn": dn,
                "dist": dist,
            }
        )

    dists = [r["dist"] for r in rows]
    mean_dist = sum(dists) / len(dists)
    sorted_d = sorted(dists)
    mid = len(sorted_d) // 2
    if len(sorted_d) % 2:
        med_dist = sorted_d[mid]
    else:
        med_dist = 0.5 * (sorted_d[mid - 1] + sorted_d[mid])
    rmse = math.sqrt(sum(d * d for d in dists) / len(dists))
    mean_de = sum(r["de"] for r in rows) / len(rows)
    mean_dn = sum(r["dn"] for r in rows) / len(rows)

    lines = []
    lines.append("# Umbra vs %s — summary (UTM 11N)" % args.ref_name)
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("| :--- | :--- |")
    lines.append("| **CRS (computed coordinates)** | EPSG:32611 — WGS 84 / UTM zone 11N |")
    lines.append("| **Input shapefiles** | Geographic lon/lat (from `.prj` / vertices) |")
    lines.append("| **Number of tie points** | %d |" % len(rows))
    lines.append(
        "| **Average offset** | %.0f m (~%.0f px %s, ~%.0f px Umbra) |"
        % (
            mean_dist,
            mean_dist / args.ref_gsd_m,
            args.ref_name.split()[0],
            mean_dist / args.umbra_gsd_m,
        )
    )
    lines.append(
        "| **Typical offset (median)** | %.0f m (~%.0f px %s, ~%.0f px Umbra) |"
        % (
            med_dist,
            med_dist / args.ref_gsd_m,
            args.ref_name.split()[0],
            med_dist / args.umbra_gsd_m,
        )
    )
    lines.append(
        "| **RMSE** | %.0f m (~%.0f px %s, ~%.0f px Umbra) |"
        % (
            rmse,
            rmse / args.ref_gsd_m,
            args.ref_name.split()[0],
            rmse / args.umbra_gsd_m,
        )
    )
    lines.append(
        "| **Mean shift (Umbra − %s)** | %+.0f m east, %+.0f m north |"
        % (args.ref_name, mean_de, mean_dn)
    )
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("# Umbra vs %s — by tie point" % args.ref_name)
    lines.append("")
    lines.append(
        "| Point | %s E (m) | %s N (m) | Umbra E (m) | Umbra N (m) | East shift (m) | North shift (m) | Distance (m) | ~%s (px) | ~Umbra (px) |"
        % (args.ref_name, args.ref_name, args.ref_name.split()[0])
    )
    lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for r in rows:
        lines.append(
            "| %d | %.1f | %.1f | %.1f | %.1f | %+.1f | %+.1f | %.0f | %.0f | %.0f |"
            % (
                r["pt"],
                r["re"],
                r["rn"],
                r["ue"],
                r["un"],
                r["de"],
                r["dn"],
                r["dist"],
                r["dist"] / args.ref_gsd_m,
                r["dist"] / args.umbra_gsd_m,
            )
        )
    lines.append("")
    lines.append(
        "**Shift:** Umbra − %s (east/north, meters). **~px:** distance ÷ GSD (ref %.1f m, Umbra %.2f m — adjust if your products differ).**"
        % (args.ref_name, args.ref_gsd_m, args.umbra_gsd_m)
    )
    lines.append("")

    text = "\n".join(lines)
    if args.out_md == "-":
        print(text)
    else:
        with open(args.out_md, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print("Wrote", args.out_md)

    if args.out_csv:
        ref_short = args.ref_name.replace(" ", "_")
        hdr = [
            "point",
            ref_short + "_easting_m",
            ref_short + "_northing_m",
            "umbra_easting_m",
            "umbra_northing_m",
            "east_shift_m_umbra_minus_ref",
            "north_shift_m_umbra_minus_ref",
            "distance_m",
            "approx_ref_pixels",
            "approx_umbra_pixels",
        ]
        with open(args.out_csv, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(hdr)
            for r in rows:
                w.writerow(
                    [
                        r["pt"],
                        round(r["re"], 3),
                        round(r["rn"], 3),
                        round(r["ue"], 3),
                        round(r["un"], 3),
                        round(r["de"], 3),
                        round(r["dn"], 3),
                        round(r["dist"], 3),
                        round(r["dist"] / args.ref_gsd_m, 3),
                        round(r["dist"] / args.umbra_gsd_m, 3),
                    ]
                )
        print("Wrote", args.out_csv)

        if not args.no_summary_csv:
            if args.summary_csv:
                summary_path = args.summary_csv
            else:
                base, ext = os.path.splitext(args.out_csv)
                summary_path = base + "_summary" + (ext or ".csv")
            with open(summary_path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f, lineterminator="\n")
                w.writerow(["metric", "value"])
                w.writerow(["crs_easting_northing", "EPSG:32611"])
                w.writerow(["ref_sensor", args.ref_name])
                w.writerow(["ref_gsd_m", args.ref_gsd_m])
                w.writerow(["umbra_gsd_m", args.umbra_gsd_m])
                w.writerow(["n_tie_points", len(rows)])
                w.writerow(["average_offset_m", round(mean_dist, 3)])
                w.writerow(["median_offset_m", round(med_dist, 3)])
                w.writerow(["rmse_m", round(rmse, 3)])
                w.writerow(["mean_east_shift_m_umbra_minus_ref", round(mean_de, 3)])
                w.writerow(["mean_north_shift_m_umbra_minus_ref", round(mean_dn, 3)])
            print("Wrote", summary_path)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
