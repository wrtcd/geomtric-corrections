#!/usr/bin/env python3
"""
Summarize manual QGIS tie points from tie_points_template.csv → tie_points_summary.md

CSV columns (EPSG:32611 easting/northing from Identify tool):
  point_id, feature_description, easting_umbra_map_click, northing_umbra_map_click,
  easting_ref_map_click, northing_ref_map_click, ref_layer_note

Empty numeric cells → row skipped. Mean offset in meters and approximate Planet pixels (3 m default).

Run with QGIS Python or any Python 3 with stdlib only.
"""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--csv",
        type=Path,
        default=Path(
            r"G:\My Drive\csda-fire\data\palisades\umbra\change detection\slide_outputs\misalignment\tie_points_template.csv"
        ),
    )
    ap.add_argument(
        "--out-md",
        type=Path,
        default=None,
        help="Default: same folder as CSV, tie_points_summary.md",
    )
    ap.add_argument(
        "--planet-gsd-m",
        type=float,
        default=3.0,
        help="PlanetScope GSD for ≈pixel column (adjust if needed)",
    )
    args = ap.parse_args()
    out_md = args.out_md or (args.csv.parent / "tie_points_summary.md")

    if not args.csv.is_file():
        out_md.write_text(
            "# Tie points summary\n\n**CSV not found:** `{p}`\n\n"
            "Create the template (e.g. by running the misalignment report), "
            "then fill coordinates in QGIS.\n".format(p=args.csv),
            encoding="utf-8",
        )
        print("Wrote placeholder", out_md)
        return 0

    rows = []
    with open(args.csv, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row.get("point_id", "").startswith("#"):
                continue
            try:
                eu = float(row["easting_umbra_map_click"])
                nu = float(row["northing_umbra_map_click"])
                er = float(row["easting_ref_map_click"])
                nr = float(row["northing_ref_map_click"])
            except (KeyError, ValueError):
                continue
            de = eu - er
            dn = nu - nr
            dist = math.hypot(de, dn)
            rows.append(
                {
                    "id": row.get("point_id", ""),
                    "feature": row.get("feature_description", ""),
                    "de": de,
                    "dn": dn,
                    "dist_m": dist,
                    "ref_note": row.get("ref_layer_note", ""),
                }
            )

    lines = [
        "# Manual tie points — Umbra vs reference",
        "",
        f"Source: `{args.csv}`",
        "",
    ]
    if not rows:
        lines.extend(
            [
                "**No filled rows yet.** In QGIS (EPSG:32611):",
                "",
                "1. Load Umbra + Planet (or Landsat) with the **same project CRS**.",
                "2. **Identify** the **same ground feature** on both layers; copy Easting/Northing.",
                "3. Paste into the CSV and re-run: `python scripts/umbra/apply_umbra_tie_points.py`",
                "",
            ]
        )
    else:
        mean_de = sum(r["de"] for r in rows) / len(rows)
        mean_dn = sum(r["dn"] for r in rows) / len(rows)
        mean_dist = sum(r["dist_m"] for r in rows) / len(rows)
        lines.extend(
            [
                "| Pt | Feature | ΔE (m) | ΔN (m) | |Δ| (m) | Ref |",
                "|----|---------|--------|--------|--------|-----|",
            ]
        )
        for r in rows:
            lines.append(
                "| {id} | {f} | {de:.2f} | {dn:.2f} | {d:.2f} | {ref} |".format(
                    id=r["id"],
                    f=r["feature"][:40],
                    de=r["de"],
                    dn=r["dn"],
                    d=r["dist_m"],
                    ref=r["ref_note"][:30],
                )
            )
        lines.extend(
            [
                "",
                "## Means (manual QA — **gold standard** for “pixels apart”)",
                "",
                f"- Mean ΔE: **{mean_de:.2f} m**",
                f"- Mean ΔN: **{mean_dn:.2f} m**",
                f"- Mean |Δ|: **{mean_dist:.2f} m**",
                f"- Approx **Planet pixels** (÷ {args.planet_gsd_m} m): **{mean_dist / args.planet_gsd_m:.2f}**",
                "",
            ]
        )

    out_md.write_text("\n".join(lines), encoding="utf-8")
    print("Wrote", out_md, f"({len(rows)} points)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

