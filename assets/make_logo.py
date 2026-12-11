# Multi-Object Extractor 로고 마크 생성 스크립트 (PNG 1024 + multi-size ICO + SVG 원본)
"""
Concept (Option B): 2x2 grid of tiles inside a rounded square frame,
with the top-right tile lifted out and offset to represent extraction.

Palette:
  - Slate  #1F2937  (source frame + remaining tiles, neutral)
  - Indigo #4F46E5  (the extracted/lifted tile, accent)
"""

from pathlib import Path
from PIL import Image, ImageDraw

ASSETS = Path(__file__).parent
SLATE  = (31, 41, 55, 255)    # #1F2937
INDIGO = (79, 70, 229, 255)   # #4F46E5
WHITE  = (255, 255, 255, 0)   # transparent

ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def make_logo(size: int) -> Image.Image:
    """Draw the mark at the given square size. Pure geometric, scales clean."""
    img = Image.new("RGBA", (size, size), WHITE)
    draw = ImageDraw.Draw(img)

    # Layout (proportions tuned at 1024 then scaled)
    s = size
    # Outer source frame: thick-outlined rounded square, occupies ~76% of canvas,
    # offset slightly down-left to leave room for the lifted tile in top-right.
    frame_w = int(s * 0.62)
    frame_x0 = int(s * 0.10)
    frame_y0 = int(s * 0.22)
    frame_x1 = frame_x0 + frame_w
    frame_y1 = frame_y0 + frame_w
    frame_radius = max(2, int(s * 0.085))
    frame_stroke = max(1, int(round(s * 0.035)))  # ~36px @1024, ~1px @24

    # Inner 2x2 grid lives inside frame with padding
    pad = max(1, int(s * 0.055))
    inner_x0 = frame_x0 + pad
    inner_y0 = frame_y0 + pad
    inner_x1 = frame_x1 - pad
    inner_y1 = frame_y1 - pad
    gap = max(1, int(s * 0.025))
    tile_w = (inner_x1 - inner_x0 - gap) // 2
    tile_radius = max(1, int(s * 0.025))

    # Tile positions (TL, TR, BL, BR) -- TR is the one that gets lifted out
    tiles_in_grid = [
        (inner_x0,               inner_y0),                # TL
        (inner_x0 + tile_w + gap, inner_y0),                # TR (will be replaced by empty slot visually)
        (inner_x0,               inner_y0 + tile_w + gap),  # BL
        (inner_x0 + tile_w + gap, inner_y0 + tile_w + gap), # BR
    ]

    # Draw outer source frame (stroke only, slate)
    draw.rounded_rectangle(
        [frame_x0, frame_y0, frame_x1, frame_y1],
        radius=frame_radius,
        outline=SLATE,
        width=frame_stroke,
    )

    # Draw remaining tiles (TL, BL, BR) filled slate
    for idx, (tx, ty) in enumerate(tiles_in_grid):
        if idx == 1:
            # Skip TR -- this slot is "empty" because the tile was extracted
            continue
        draw.rounded_rectangle(
            [tx, ty, tx + tile_w, ty + tile_w],
            radius=tile_radius,
            fill=SLATE,
        )

    # Draw the extracted tile -- offset up and to the right of where it used to be,
    # filled indigo. Slightly larger to feel "elevated" / foreground.
    lift_dx = int(s * 0.16)
    lift_dy = -int(s * 0.16)
    lift_grow = int(s * 0.02)
    src_tx, src_ty = tiles_in_grid[1]
    ex_x0 = src_tx + lift_dx - lift_grow
    ex_y0 = src_ty + lift_dy - lift_grow
    ex_x1 = ex_x0 + tile_w + 2 * lift_grow
    ex_y1 = ex_y0 + tile_w + 2 * lift_grow
    draw.rounded_rectangle(
        [ex_x0, ex_y0, ex_x1, ex_y1],
        radius=tile_radius + max(0, lift_grow // 2),
        fill=INDIGO,
    )

    return img


def make_small_logo(size: int) -> Image.Image:
    """Simplified rendering for very small sizes (16, 24) where the lifted tile
    can't be cleanly differentiated. Keep frame + 4 tiles, color TR indigo,
    drop the lift offset entirely. Still reads as 'one container, one item highlighted'."""
    img = Image.new("RGBA", (size, size), WHITE)
    draw = ImageDraw.Draw(img)
    s = size

    # Bigger frame since we no longer reserve space for the floating tile
    frame_w = int(s * 0.84)
    frame_x0 = (s - frame_w) // 2
    frame_y0 = (s - frame_w) // 2
    frame_x1 = frame_x0 + frame_w
    frame_y1 = frame_y0 + frame_w
    frame_radius = max(1, int(s * 0.14))
    frame_stroke = max(1, int(round(s * 0.07)))  # ~1px @16, ~2px @24

    pad = max(1, int(s * 0.10))
    inner_x0 = frame_x0 + pad
    inner_y0 = frame_y0 + pad
    inner_x1 = frame_x1 - pad
    inner_y1 = frame_y1 - pad
    gap = max(1, int(s * 0.05))
    tile_w = (inner_x1 - inner_x0 - gap) // 2
    tile_radius = max(1, int(s * 0.05))

    tiles = [
        (inner_x0,               inner_y0),
        (inner_x0 + tile_w + gap, inner_y0),
        (inner_x0,               inner_y0 + tile_w + gap),
        (inner_x0 + tile_w + gap, inner_y0 + tile_w + gap),
    ]

    draw.rounded_rectangle(
        [frame_x0, frame_y0, frame_x1, frame_y1],
        radius=frame_radius,
        outline=SLATE,
        width=frame_stroke,
    )
    for idx, (tx, ty) in enumerate(tiles):
        color = INDIGO if idx == 1 else SLATE
        draw.rounded_rectangle(
            [tx, ty, tx + tile_w, ty + tile_w],
            radius=tile_radius,
            fill=color,
        )
    return img


def build_all():
    ASSETS.mkdir(parents=True, exist_ok=True)

    # 1) Master 1024 PNG
    master = make_logo(1024)
    png_path = ASSETS / "logo_mark_1024.png"
    master.save(png_path, format="PNG")

    # 2) Multi-size ICO -- manually downscale each size from the most appropriate source
    ico_images = []
    for (w, h) in ICO_SIZES:
        if w <= 32:
            # Small sizes use the simplified geometry (lifted tile would be muddy)
            im = make_small_logo(w)
        else:
            # Larger sizes use the full design, downscaled with LANCZOS
            im = make_logo(w * 4 if w < 256 else w).resize((w, h), Image.LANCZOS)
        ico_images.append(im)
        preview = ASSETS / f"_preview_{w}.png"
        im.save(preview, format="PNG")

    # Build ICO by saving the largest pre-rendered image and letting PIL write all
    # requested sizes -- but `append_images` is unreliable for ICO. Instead, hand
    # PIL the 256x256 master and pass `sizes=` so it downsamples to each size
    # internally with LANCZOS. We override the small sizes' bitmaps afterwards
    # by writing the ICO manually via PIL's BmpImagePlugin path.
    ico_path = ASSETS / "logo_mark.ico"
    # Map size -> our hand-tuned image
    size_to_img = {(w, h): img for (w, h), img in zip(ICO_SIZES, ico_images)}
    # Use the 256 master as base, then write the file containing every entry.
    # Trick: save each PIL Image individually as PNG-encoded ICO entries using
    # the lower-level approach: pass the largest as base, append the rest.
    base = size_to_img[(256, 256)]
    rest = [size_to_img[sz] for sz in ICO_SIZES if sz != (256, 256)]
    base.save(
        ico_path,
        format="ICO",
        sizes=ICO_SIZES,
        append_images=rest,
    )

    # 3) Source-of-truth SVG (mirrors the large-size design)
    svg = build_svg()
    (ASSETS / "logo_mark.svg").write_text(svg, encoding="utf-8")

    return png_path, ico_path


def build_svg() -> str:
    """SVG mirror of the full (large) design at a 1024 viewBox."""
    s = 1024
    frame_w = int(s * 0.62)
    fx0 = int(s * 0.10)
    fy0 = int(s * 0.22)
    fx1 = fx0 + frame_w
    fy1 = fy0 + frame_w
    fr  = int(s * 0.085)
    fsw = int(round(s * 0.035))

    pad = int(s * 0.055)
    ix0 = fx0 + pad
    iy0 = fy0 + pad
    ix1 = fx1 - pad
    iy1 = fy1 - pad
    gap = int(s * 0.025)
    tw  = (ix1 - ix0 - gap) // 2
    tr  = int(s * 0.025)

    tiles = [
        (ix0,           iy0),
        (ix0 + tw + gap, iy0),
        (ix0,           iy0 + tw + gap),
        (ix0 + tw + gap, iy0 + tw + gap),
    ]

    lift_dx = int(s * 0.16)
    lift_dy = -int(s * 0.16)
    lift_grow = int(s * 0.02)
    src_tx, src_ty = tiles[1]
    ex0 = src_tx + lift_dx - lift_grow
    ey0 = src_ty + lift_dy - lift_grow
    etw = tw + 2 * lift_grow
    etr = tr + max(0, lift_grow // 2)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {s} {s}" width="{s}" height="{s}">',
        f'  <title>Multi-Object Extractor</title>',
        f'  <rect x="{fx0}" y="{fy0}" width="{frame_w}" height="{frame_w}" rx="{fr}" ry="{fr}" fill="none" stroke="#1F2937" stroke-width="{fsw}"/>',
    ]
    for idx, (tx, ty) in enumerate(tiles):
        if idx == 1:
            continue
        parts.append(
            f'  <rect x="{tx}" y="{ty}" width="{tw}" height="{tw}" rx="{tr}" ry="{tr}" fill="#1F2937"/>'
        )
    parts.append(
        f'  <rect x="{ex0}" y="{ey0}" width="{etw}" height="{etw}" rx="{etr}" ry="{etr}" fill="#4F46E5"/>'
    )
    parts.append('</svg>')
    return "\n".join(parts) + "\n"


if __name__ == "__main__":
    png_path, ico_path = build_all()
    print(f"PNG: {png_path} ({png_path.stat().st_size} bytes)")
    print(f"ICO: {ico_path} ({ico_path.stat().st_size} bytes)")
