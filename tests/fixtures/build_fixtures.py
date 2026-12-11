# conftest 와 동일한 합성 이미지를 디스크에 저장한다. 시각 검증용 도구.
from pathlib import Path

from PIL import Image, ImageDraw

OUT_DIR = Path(__file__).resolve().parent


def _three_shapes() -> Image.Image:
    img = Image.new("RGB", (1500, 1000), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.ellipse([100, 200, 400, 700], fill=(220, 50, 60))
    d.rectangle([600, 200, 900, 800], fill=(40, 80, 200))
    d.polygon([(1100, 200), (1400, 200), (1250, 700)], fill=(40, 160, 80))
    return img


def _four_shapes() -> Image.Image:
    img = Image.new("RGB", (2000, 1200), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.rectangle([80, 80, 380, 220], fill=(30, 30, 30))
    d.ellipse([200, 400, 600, 1100], fill=(255, 120, 50))
    d.ellipse([800, 400, 1200, 1100], fill=(120, 200, 100))
    d.ellipse([1400, 400, 1800, 1100], fill=(200, 100, 200))
    return img


def _single_centered() -> Image.Image:
    img = Image.new("RGB", (1000, 1000), (255, 255, 255))
    ImageDraw.Draw(img).ellipse([300, 300, 700, 700], fill=(50, 100, 200))
    return img


def _rgba_already_cropped() -> Image.Image:
    img = Image.new("RGBA", (500, 500), (0, 0, 0, 0))
    ImageDraw.Draw(img).ellipse([100, 100, 400, 400], fill=(200, 50, 80, 255))
    return img


def _noisy_speck() -> Image.Image:
    img = Image.new("RGB", (1000, 1000), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.ellipse([300, 300, 700, 700], fill=(0, 0, 0))
    for x, y in [(50, 50), (950, 50), (50, 950), (200, 200), (800, 800)]:
        d.rectangle([x, y, x + 3, y + 3], fill=(0, 0, 0))
    return img


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    _three_shapes().save(OUT_DIR / "three_shapes.png")
    _four_shapes().save(OUT_DIR / "four_shapes.png")
    _single_centered().save(OUT_DIR / "single_centered.png")
    _rgba_already_cropped().save(OUT_DIR / "rgba_already_cropped.png")
    _noisy_speck().save(OUT_DIR / "noisy_speck.png")
    print(f"fixtures written to {OUT_DIR}")


if __name__ == "__main__":
    main()
