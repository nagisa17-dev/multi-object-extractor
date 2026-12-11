# PIL 기반 캔버스 합성 및 이미지 입출력 모듈.
from pathlib import Path

from PIL import Image

from src.utils.logger import get_logger

logger = get_logger(__name__)


def fit_to_canvas(
    image,
    canvas_w: int = 1000,
    canvas_h: int = 1000,
    fill_ratio: float = 0.8,
    bg_color: tuple[int, int, int] = (255, 255, 255),
    canvas_size: int | None = None,  # 하위 호환. canvas_w / canvas_h 미지정 시 양쪽에 사용.
):
    """Place image on a canvas_w x canvas_h canvas.

    Aspect-preserving fit. 객체는 (canvas_w * fill_ratio, canvas_h * fill_ratio) 박스
    안에 들어가도록 스케일. min 으로 잡으면 어느 쪽도 box 를 넘지 않는다.

    Returns RGB PIL.Image. Honors alpha if input is RGBA (composited over bg_color).

    v3.2 에서 canvas_size 단일값 → canvas_w / canvas_h 분리. 이전 호출은 canvas_size 인자로
    호환. 두 값을 따로 주면 직사각형 출력 가능.
    """
    if canvas_size is not None:
        canvas_w = canvas_size
        canvas_h = canvas_size

    if image.width <= 0 or image.height <= 0:
        raise ValueError(f"invalid image dimensions {image.size}")

    target_w = canvas_w * fill_ratio
    target_h = canvas_h * fill_ratio
    scale = min(target_w / image.width, target_h / image.height)
    new_w = max(1, round(image.width * scale))
    new_h = max(1, round(image.height * scale))

    # L9: warn on upscale of small originals (likely blurry result)
    if scale > 1.0 and max(image.width, image.height) < 200:
        logger.warning(
            f"upscaling small object {image.size} by {scale:.2f}x -- result may be blurry"
        )

    # L2: resize() not thumbnail() because we also upscale
    resized = image.resize((new_w, new_h), Image.LANCZOS)

    canvas = Image.new("RGB", (canvas_w, canvas_h), bg_color)
    x = (canvas_w - new_w) // 2
    y = (canvas_h - new_h) // 2

    if resized.mode == "RGBA":
        canvas.paste(resized, (x, y), mask=resized.split()[3])
    else:
        canvas.paste(resized, (x, y))

    return canvas


def save_image(image, path, format: str = "PNG") -> None:
    """Save PIL.Image to path. Converts RGBA -> RGB when saving as JPG."""
    fmt = format.upper()
    if fmt == "JPG":
        fmt = "JPEG"

    out = image
    if fmt == "JPEG" and image.mode in ("RGBA", "LA"):
        bg = Image.new("RGB", image.size, (255, 255, 255))
        if image.mode == "RGBA":
            bg.paste(image, mask=image.split()[3])
        else:
            bg.paste(image.convert("RGBA"), mask=image.split()[1])
        out = bg

    out.save(str(path), format=fmt)


def load_image(path):
    """Load PIL.Image from disk preserving alpha channel if present."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"image not found: {p}")
    img = Image.open(p)
    img.load()
    # convert to canonical mode but keep alpha
    if img.mode == "RGBA":
        return img
    if img.mode == "LA":
        return img.convert("RGBA")
    if img.mode == "P" and "transparency" in img.info:
        return img.convert("RGBA")
    return img.convert("RGB")
