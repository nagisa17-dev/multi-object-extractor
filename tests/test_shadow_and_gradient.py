# 유채색 배경의 그림자 제거, 그라데이션 배경 추정, 불투명 알파 PNG 처리 테스트 (합성 이미지).
import numpy as np
import pytest
from PIL import Image, ImageDraw

from src.core.background import estimate_gradient
from src.core.image_processor import load_image
from src.core.object_extractor import flatten_shadow
from src.core.pipeline import compose_box, extract_and_compose

SKY = (170, 221, 245)
SHADE = (150, 195, 216)      # SKY 가 어두워진 그림자
ORNAMENT = (120, 200, 250)   # 배경과 비슷하지만 색조가 다른 장식


def _sky_scene():
    """하늘색 배경. 두 사각형이 바닥 그림자로 이어져 있고, 첫 사각형 옆에 하늘색 장식이 있다."""
    img = Image.new("RGB", (1000, 600), SKY)
    d = ImageDraw.Draw(img)
    d.rectangle([100, 380, 800, 430], fill=SHADE)
    d.rectangle([100, 100, 350, 400], fill=(200, 30, 30))
    d.rectangle([550, 100, 800, 400], fill=(20, 120, 40))
    d.rectangle([350, 200, 400, 250], fill=ORNAMENT)
    return img


def _gradient(c1, c2, size=(900, 700), diagonal=False):
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w]
    k = (xx / w + yy / h) / 2 if diagonal else yy / h
    arr = np.array(c1) + k[..., None] * (np.array(c2) - np.array(c1))
    return Image.fromarray(arr.round().astype(np.uint8))


def test_shadow_does_not_join_objects(saved_to_disk):
    res = extract_and_compose(saved_to_disk(_sky_scene()), source_bg=SKY)
    assert len(res.objects) == 2
    for o in res.objects:
        assert SHADE not in {c for _, c in o.preview.getcolors(maxcolors=10**6)}


def test_similar_colored_ornament_is_kept():
    flat = flatten_shadow(_sky_scene(), SKY)
    assert flat.getpixel((375, 225)) == ORNAMENT
    assert flat.getpixel((450, 415)) == SKY


def test_neutral_background_is_untouched():
    img = Image.new("RGB", (50, 50), (200, 200, 200))
    assert flatten_shadow(img, (255, 255, 255)) is img
    assert flatten_shadow(img, (210, 210, 210)) is img


@pytest.mark.parametrize("diagonal", [False, True])
def test_estimate_matches_gradient(diagonal):
    img = _gradient((250, 252, 255), (190, 225, 245), diagonal=diagonal)
    truth = np.asarray(img).astype(int)
    ImageDraw.Draw(img).rectangle([200, 0, 500, 400], fill=(40, 30, 30))   # 테두리에 걸친 객체
    model = estimate_gradient(img)
    assert np.abs(model.astype(int) - truth).max() <= 2


def test_solid_background_is_not_gradient():
    assert estimate_gradient(_sky_scene()) is None
    assert estimate_gradient(Image.new("RGB", (400, 300), (255, 255, 255))) is None


def test_detects_on_gradient_without_settings(saved_to_disk):
    img = _gradient((250, 252, 255), (170, 210, 240))
    d = ImageDraw.Draw(img)
    d.rectangle([100, 200, 350, 500], fill=(200, 30, 30))
    d.ellipse([550, 200, 800, 500], fill=(20, 120, 40))
    res = extract_and_compose(saved_to_disk(img))
    assert len(res.objects) == 2
    for o in res.objects:
        assert o.preview.getpixel((2, 2)) == (255, 255, 255)


def test_keep_background_and_manual_box_on_gradient(saved_to_disk):
    img = _gradient((250, 252, 255), (190, 225, 245))
    ImageDraw.Draw(img).rectangle([300, 250, 500, 450], fill=(200, 30, 30))
    res = extract_and_compose(saved_to_disk(img), keep_background=True, fill_ratio=0.2)
    preview = res.objects[0].preview
    assert preview.getpixel((500, 5))[0] > 240 and preview.getpixel((500, 995))[0] < 200
    obj = compose_box(res, (250, 200, 300, 300), fill_ratio=1.0)
    assert obj.preview.getpixel((20, 20)) == (255, 255, 255)


def test_nearly_opaque_alpha_is_dropped(tmp_path):
    """알파 254 가 섞인 PNG 를 투명 이미지로 착각하지 않는다."""
    img = Image.new("RGBA", (50, 50), (10, 20, 30, 255))
    img.putpixel((3, 3), (10, 20, 30, 254))
    img.save(tmp_path / "a.png")
    assert load_image(tmp_path / "a.png").mode == "RGB"
    img.putpixel((3, 3), (10, 20, 30, 0))
    img.save(tmp_path / "b.png")
    assert load_image(tmp_path / "b.png").mode == "RGBA"
