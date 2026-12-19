"""Small verification crops as SVG (no plotting dependency): label cells, feature outlines, a scale bar.
Hatching/symbols plus colour so the meaning survives greyscale printing."""
from __future__ import annotations

from html import escape

import numpy as np
from rasterio.transform import Affine

from twin.ingest import CANT_TELL, LAND_LOUDER, NEW_DARK_WATER, NOT_OBSERVED, PERSISTENT_WATER

FILL = {LAND_LOUDER: "url(#amber)", PERSISTENT_WATER: "#3b6fd1", NEW_DARK_WATER: "#19b5c9",
        CANT_TELL: "#c9c9c9", NOT_OBSERVED: "url(#grey)"}
LEGEND = [(LAND_LOUDER, "radar brightening (amber hatch)"), (PERSISTENT_WATER, "persistent water (JRC)"),
          (CANT_TELL, "ambiguous change"), (NOT_OBSERVED, "unobserved (grey stipple)")]
DEFS = ('<defs><pattern id="amber" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        '<rect width="6" height="6" fill="#f2b233"/><line x1="0" y1="0" x2="0" y2="6" stroke="#8a5a00" stroke-width="2"/>'
        '</pattern><pattern id="grey" width="5" height="5" patternUnits="userSpaceOnUse"><rect width="5" height="5" '
        'fill="#ddd"/><circle cx="2.5" cy="2.5" r="1" fill="#777"/></pattern></defs>')


def crop_svg(labels: np.ndarray, transform, centre_xy, half_m: float, outlines: list, title: str,
             px_per_m: float = 4.0, highlight_id: str | None = None) -> str:
    """labels on the given grid; outlines = [(feature_id, shapely geom in same CRS)]."""
    t = transform if isinstance(transform, Affine) else Affine(*transform)
    cx, cy = centre_xy
    x0, x1, y0, y1 = cx - half_m, cx + half_m, cy - half_m, cy + half_m
    size = 2 * half_m * px_per_m

    def sx(x):
        return (x - x0) * px_per_m

    def sy(y):
        return (y1 - y) * px_per_m

    inv = ~t
    c0, r0 = inv * (x0, y1)
    c1, r1 = inv * (x1, y0)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size:.0f} {size + 150:.0f}" '
             f'width="{size:.0f}" height="{size + 150:.0f}" font-family="sans-serif" font-size="11">',
             f'<title>{escape(title)}</title>', DEFS, f'<rect width="{size}" height="{size}" fill="#f4f4f4"/>']
    for r in range(max(0, int(np.floor(r0))), min(labels.shape[0], int(np.ceil(r1)))):
        for c in range(max(0, int(np.floor(c0))), min(labels.shape[1], int(np.ceil(c1)))):
            v = int(labels[r, c])
            if v in FILL:
                xa, ya = t * (c, r)
                xb, yb = t * (c + 1, r + 1)
                parts.append(f'<rect x="{sx(xa):.1f}" y="{sy(ya):.1f}" width="{(xb - xa) * px_per_m:.1f}" '
                             f'height="{(ya - yb) * px_per_m:.1f}" fill="{FILL[v]}"/>')
    for fid, g in outlines:
        for poly in getattr(g, "geoms", [g]):
            if poly.geom_type != "Polygon":
                continue
            d = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in poly.exterior.coords)
            hi = fid == highlight_id
            parts.append(f'<polygon points="{d}" fill="none" stroke="{"#c00" if hi else "#222"}" '
                         f'stroke-width="{2.5 if hi else 1}"><title>{escape(fid)}</title></polygon>')
    bar = 50 * px_per_m
    parts += [f'<rect x="0" y="{size}" width="{size}" height="150" fill="#fff"/>',
              f'<line x1="8" y1="{size + 14}" x2="{8 + bar}" y2="{size + 14}" stroke="#000" stroke-width="3"/>',
              f'<text x="{12 + bar}" y="{size + 18}">50 m</text>',
              f'<text x="8" y="{size + 34}" font-size="10">{escape(title)}</text>']
    for i, (code, label) in enumerate(LEGEND):
        x, y = 8, size + 44 + i * 18
        parts.append(f'<rect x="{x}" y="{y}" width="12" height="12" fill="{FILL[code]}" stroke="#555"/>'
                     f'<text x="{x + 16}" y="{y + 10}" font-size="10">{escape(label)}</text>')
    parts.append(f'<text x="8" y="{size + 130}" font-size="11">Red outline = selected building. Overlap with a radar '
                 f'signal does not show the building flooded.</text>')
    parts.append("</svg>")
    return "\n".join(parts)
