"""Generate an original multi-resolution STELA icon (assets/stela.ico)."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT_ICO = ROOT / "assets" / "stela.ico"


def render_icon(size: int = 256) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx = cy = size / 2.0

    # Deep dark glass disc with crisp cyan rim
    r_outer = size * 0.46
    draw.ellipse(
        (cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer),
        fill=(8, 16, 30, 255),
        outline=(90, 190, 255, 255),
        width=max(2, int(size * 0.035)),
    )

    # Segmented telemetry arc ticks
    r_mid = size * 0.34
    for i in range(8):
        ang = i * (math.pi / 4.0)
        r1 = r_mid - size * 0.05
        r2 = r_mid + size * 0.04
        x1, y1 = cx + math.cos(ang) * r1, cy + math.sin(ang) * r1
        x2, y2 = cx + math.cos(ang) * r2, cy + math.sin(ang) * r2
        color = (241, 246, 249, 240) if i % 2 == 0 else (90, 190, 255, 200)
        draw.line((x1, y1, x2, y2), fill=color, width=max(1, int(size * 0.025)))

    # Inner glowing optical ring & core
    r_ring = size * 0.22
    draw.ellipse(
        (cx - r_ring, cy - r_ring, cx + r_ring, cy + r_ring),
        outline=(125, 211, 252, 235),
        width=max(1, int(size * 0.022)),
    )
    r_core = size * 0.095
    draw.ellipse(
        (cx - r_core, cy - r_core, cx + r_core, cy + r_core),
        fill=(90, 190, 255, 255),
    )
    r_dot = size * 0.04
    draw.ellipse(
        (cx - r_dot, cy - r_dot, cx + r_dot, cy + r_dot),
        fill=(248, 250, 252, 255),
    )
    return img


def main() -> None:
    OUT_ICO.parent.mkdir(parents=True, exist_ok=True)
    base = render_icon(256)
    base.save(OUT_ICO, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(f"Generated {OUT_ICO} ({OUT_ICO.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
