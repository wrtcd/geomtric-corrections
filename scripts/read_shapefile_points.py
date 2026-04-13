# -*- coding: utf-8 -*-
"""Read point coordinates from ESRI shapefiles (stdlib only, Py3.5+)."""
from __future__ import print_function

import math
import struct
import sys


def read_points(shp_path):
    """Return list of (x, y) for Point shapefiles, in file order."""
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


def main():
    if len(sys.argv) < 2:
        print("usage: read_shapefile_points.py <file.shp>")
        return 2
    pts = read_points(sys.argv[1])
    for i, (x, y) in enumerate(pts, 1):
        print("%d\t%.6f\t%.6f" % (i, x, y))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
