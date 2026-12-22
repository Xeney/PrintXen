#!/usr/bin/env python3
"""Generate the PrintXen app icon and in-app logo.

Outputs (Flet picks up the project-root ``assets/`` folder automatically):

* ``assets/icon.png`` — 1024×1024, strictly full-bleed (opaque, no margins):
  a dark emerald → black diagonal gradient with a soft emerald glow and a
  minimalist thermal printer symbol (white receipt tape, neon green accent
  ``#10B981`` / ``#00E676``) inside the central safe zone (22% margin).
* ``assets/icon.ico`` — Windows icon with 16…256 px sizes.
* ``assets/icon_rounded.png`` — 256×256 rounded version used inside the UI.

Run:  python tools/generate_icon.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"

SIZE = 1024
SS = 4  # supersampling factor for anti-aliased vector shapes
SAFE_MARGIN = 0.22  # symbol must stay inside the central 56% of the canvas

EMERALD = (16, 185, 129)  # #10B981
NEON = (0, 230, 118)  # #00E676
BG_START = (12, 84, 58)  # dark emerald (top-left)
BG_END = (2, 8, 6)  # near black (bottom-right)

INK = (14, 59, 44)  # dark emerald "text" on the receipt
INK_SOFT = (23, 70, 54)
SLOT = (9, 27, 20)


def _lerp(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))  # type: ignore[return-value]


def _background() -> Image.Image:
    """Full-bleed diagonal gradient with a radial emerald glow."""
    n = 160
    small = Image.new("RGB", (n, n))
    pixels = small.load()
    for y in range(n):
        for x in range(n):
            t = (x + y) / (2 * (n - 1))
            t = t ** 1.15
            pixels[x, y] = _lerp(BG_START, BG_END, t)
    background = small.resize((SIZE, SIZE), Image.Resampling.BICUBIC)

    # Radial glow centred slightly above the middle (behind the printer).
    gradient = Image.radial_gradient("L").resize((SIZE, SIZE), Image.Resampling.BICUBIC)
    glow_mask = gradient.point(lambda v: int(max(0.0, 255.0 - v * 2.1) * 0.55))
    glow = Image.new("RGB", (SIZE, SIZE), EMERALD)
    return Image.composite(glow, background, glow_mask)


def _vertical_gradient(size: int, top: tuple[int, int, int], bottom: tuple[int, int, int],
                       y0: int, y1: int) -> Image.Image:
    column = Image.new("RGB", (1, max(1, y1 - y0)))
    column_px = column.load()
    for y in range(y1 - y0):
        column_px[0, y] = _lerp(top, bottom, y / max(1, y1 - y0 - 1))
    full = Image.new("RGB", (size, size), top)
    full.paste(column.resize((size, y1 - y0), Image.Resampling.NEAREST), (0, y0))
    return full


def _render_symbol() -> Image.Image:
    """Draw the printer symbol on a transparent supersampled canvas."""
    w = SIZE * SS
    canvas = Image.new("RGBA", (w, w), (0, 0, 0, 0))

    def s(value: float) -> int:
        return round(value * SS)

    def box(x0: float, y0: float, x1: float, y1: float) -> list[int]:
        return [s(x0), s(y0), s(x1), s(y1)]

    def rrect(draw: ImageDraw.ImageDraw, x0, y0, x1, y1, radius, fill) -> None:
        draw.rounded_rectangle(box(x0, y0, x1, y1), radius=s(radius), fill=fill)

    # ---- soft ground shadow under the printer -----------------------------
    shadow = Image.new("RGBA", (w, w), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(box(286, 452, 738, 742), radius=s(78), fill=(0, 0, 0, 170))
    shadow = shadow.filter(ImageFilter.GaussianBlur(s(26)))
    canvas.alpha_composite(shadow)

    draw = ImageDraw.Draw(canvas)

    # ---- paper roll rising out of the back of the printer ------------------
    rrect(draw, 388, 236, 636, 474, 24, (255, 255, 255, 255))
    rrect(draw, 424, 286, 594, 302, 8, INK + (255,))
    rrect(draw, 424, 322, 560, 338, 8, INK + (255,))
    rrect(draw, 424, 358, 520, 374, 8, NEON + (255,))

    # ---- printer body: rounded white slab with a soft vertical gradient ----
    body_mask = Image.new("L", (w, w), 0)
    ImageDraw.Draw(body_mask).rounded_rectangle(box(260, 418, 764, 706), radius=s(64), fill=255)
    body_grad = _vertical_gradient(w, (250, 253, 251), (203, 226, 215), s(418), s(706)).convert("RGBA")
    body_grad.putalpha(body_mask)
    canvas.alpha_composite(body_grad)
    draw = ImageDraw.Draw(canvas)

    # Front paper slot.
    rrect(draw, 350, 462, 674, 488, 13, SLOT + (255,))

    # Neon status light with a soft glow.
    glow = Image.new("RGBA", (w, w), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse(box(668, 524, 720, 576), fill=NEON + (150,))
    glow = glow.filter(ImageFilter.GaussianBlur(s(12)))
    canvas.alpha_composite(glow)
    draw = ImageDraw.Draw(canvas)
    draw.ellipse(box(678, 534, 710, 566), fill=NEON + (255,))
    draw.ellipse(box(685, 541, 697, 553), fill=(255, 255, 255, 235))

    # ---- receipt tape coming out of the front slot -------------------------
    receipt_shadow = Image.new("RGBA", (w, w), (0, 0, 0, 0))
    ImageDraw.Draw(receipt_shadow).rounded_rectangle(
        box(400, 496, 640, 792), radius=s(14), fill=(0, 0, 0, 110)
    )
    receipt_shadow = receipt_shadow.filter(ImageFilter.GaussianBlur(s(12)))
    canvas.alpha_composite(receipt_shadow)

    # Receipt polygon with a torn zigzag bottom edge.
    left, right = 392, 632
    top, base, depth = 484, 768, 18
    teeth = 8
    step = (right - left) / teeth
    points: list[tuple[float, float]] = [(left, top), (right, top), (right, base)]
    for index in range(teeth):
        x_tip = right - step * (index + 0.5)
        x_valley = right - step * (index + 1)
        points.append((x_tip, base + depth))
        if index < teeth - 1:
            points.append((x_valley, base))
    points.append((left, base))
    draw = ImageDraw.Draw(canvas)
    draw.polygon([(s(x), s(y)) for x, y in points], fill=(255, 255, 255, 255))

    # Print lines on the receipt.
    rrect(draw, 428, 526, 596, 544, 9, EMERALD + (255,))
    rrect(draw, 428, 568, 560, 586, 9, INK + (255,))
    rrect(draw, 428, 604, 520, 622, 9, INK + (255,))
    rrect(draw, 572, 604, 596, 628, 12, NEON + (255,))
    rrect(draw, 428, 652, 468, 664, 6, INK_SOFT + (255,))
    rrect(draw, 480, 652, 520, 664, 6, INK_SOFT + (255,))
    rrect(draw, 532, 652, 572, 664, 6, INK_SOFT + (255,))

    return canvas.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


def build_icon() -> Image.Image:
    background = _background().convert("RGBA")
    background.alpha_composite(_render_symbol())
    return background.convert("RGB")


def build_rounded(icon: Image.Image, size: int = 256, radius_ratio: float = 0.24) -> Image.Image:
    rounded = icon.resize((size, size), Image.Resampling.LANCZOS).convert("RGBA")
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=round(size * radius_ratio), fill=255)
    rounded.putalpha(mask)
    return rounded


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    icon = build_icon()

    # Full-bleed sanity check: opaque corners, no light frame at the edges.
    rgb = icon.convert("RGB")
    corners = [(0, 0), (SIZE - 1, 0), (0, SIZE - 1), (SIZE - 1, SIZE - 1)]
    for corner in corners:
        r, g, b = rgb.getpixel(corner)
        luminance = 0.299 * r + 0.587 * g + 0.114 * b
        if luminance > 110 or (r > 150 and g > 150 and b > 150):
            raise SystemExit(f"Icon is not full-bleed: corner {corner} looks like a frame ({r},{g},{b})")

    # Safe-zone check: bright symbol pixels must stay inside the central 56%.
    margin = round(SIZE * SAFE_MARGIN)
    mask = rgb.convert("L").point(lambda v: 255 if v > 170 else 0)
    bbox = mask.getbbox()
    if bbox is None or bbox[0] < margin or bbox[1] < margin or bbox[2] > SIZE - margin or bbox[3] > SIZE - margin:
        raise SystemExit(f"Icon symbol leaves the safe zone: bbox={bbox}, margin={margin}")

    png_path = ASSETS_DIR / "icon.png"
    ico_path = ASSETS_DIR / "icon.ico"
    rounded_path = ASSETS_DIR / "icon_rounded.png"
    icon.save(png_path, format="PNG", optimize=True)
    icon.save(ico_path, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    build_rounded(icon).save(rounded_path, format="PNG", optimize=True)
    print(f"Wrote {png_path} ({png_path.stat().st_size} bytes)")
    print(f"Wrote {ico_path} ({ico_path.stat().st_size} bytes)")
    print(f"Wrote {rounded_path} ({rounded_path.stat().st_size} bytes)")
    print(f"Symbol bbox: {bbox} (safe margin {margin}px)")


if __name__ == "__main__":
    main()
