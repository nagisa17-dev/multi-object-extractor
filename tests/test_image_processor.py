# image_processor 의 fit_to_canvas + save/load 동작을 검증하는 테스트.
import numpy as np
from PIL import Image

from src.core.image_processor import fit_to_canvas, load_image, save_image


def test_canvas_size_is_exactly_1000():
    img = Image.new("RGBA", (400, 600), (200, 50, 50, 255))
    result = fit_to_canvas(img)
    assert result.size == (1000, 1000)
    assert result.mode == "RGB"


def test_object_max_side_is_800_pixels():
    img = Image.new("RGBA", (400, 600), (200, 50, 50, 255))
    result = fit_to_canvas(img)
    # 흰색이 아닌 픽셀의 bounding box 를 찾는다.
    bg_mask = (np.array(result) != 255).any(axis=2)
    ys, xs = bg_mask.nonzero()
    h = ys.max() - ys.min() + 1
    w = xs.max() - xs.min() + 1
    assert abs(max(w, h) - 800) <= 2   # ±2px 반올림 오차 허용.


def test_object_is_centered():
    img = Image.new("RGBA", (400, 400), (200, 50, 50, 255))
    result = fit_to_canvas(img)
    bg_mask = (np.array(result) != 255).any(axis=2)
    ys, xs = bg_mask.nonzero()
    cx = (xs.min() + xs.max()) / 2
    cy = (ys.min() + ys.max()) / 2
    assert abs(cx - 500) <= 2 and abs(cy - 500) <= 2


def test_small_object_is_upscaled():
    img = Image.new("RGBA", (100, 100), (200, 50, 50, 255))
    result = fit_to_canvas(img)
    bg_mask = (np.array(result) != 255).any(axis=2)
    ys, xs = bg_mask.nonzero()
    assert (xs.max() - xs.min() + 1) >= 700   # ~800px 로 확대됨.


def test_save_load_roundtrip(tmp_path):
    img = Image.new("RGB", (1000, 1000), (123, 45, 67))
    p = tmp_path / "out.png"
    save_image(img, str(p))
    loaded = load_image(str(p))
    assert loaded.size == (1000, 1000)


def test_save_jpg_converts_rgba(tmp_path):
    img = Image.new("RGBA", (100, 100), (255, 0, 0, 128))
    p = tmp_path / "out.jpg"
    save_image(img, str(p), format="JPG")
    assert p.exists()
    loaded = Image.open(p)
    assert loaded.mode == "RGB"   # 알파 제거됨.


# v3 추가

def test_custom_canvas_size_500():
    """v3. canvas_size 인자가 결과 크기를 결정한다."""
    img = Image.new("RGBA", (200, 200), (200, 50, 50, 255))
    result = fit_to_canvas(img, canvas_size=500)
    assert result.size == (500, 500)


def test_custom_fill_ratio_50_percent():
    """v3. fill_ratio 0.5 → max 변 = canvas_size * 0.5."""
    img = Image.new("RGBA", (400, 400), (200, 50, 50, 255))
    result = fit_to_canvas(img, canvas_size=1000, fill_ratio=0.5)
    bg_mask = (np.array(result) != 255).any(axis=2)
    ys, xs = bg_mask.nonzero()
    side = max(xs.max() - xs.min() + 1, ys.max() - ys.min() + 1)
    assert abs(side - 500) <= 2


# v3.2 추가 (W/H 분리)

def test_rectangular_canvas_w1200_h400():
    """v3.2. canvas_w 와 canvas_h 다른 값을 받아 직사각형 결과 생성."""
    img = Image.new("RGBA", (300, 300), (50, 100, 200, 255))
    result = fit_to_canvas(img, canvas_w=1200, canvas_h=400, fill_ratio=0.8)
    assert result.size == (1200, 400)


def test_rectangular_fit_uses_smaller_dim():
    """v3.2. 가로/세로 fit 박스 중 작은 쪽에 객체 max 변 맞춤 (양쪽 모두 박스 안)."""
    # 정사각 객체. canvas 가로 길고 세로 짧음.
    img = Image.new("RGBA", (400, 400), (200, 50, 50, 255))
    result = fit_to_canvas(img, canvas_w=2000, canvas_h=400, fill_ratio=0.8)
    bg_mask = (np.array(result) != 255).any(axis=2)
    ys, xs = bg_mask.nonzero()
    h = ys.max() - ys.min() + 1
    w = xs.max() - xs.min() + 1
    # 세로 박스 320 (= 400 * 0.8) 안에 맞추기 위해 정사각 객체는 320x320.
    assert abs(max(w, h) - 320) <= 2


def test_canvas_size_legacy_kwarg_still_works():
    """v3.2. canvas_size 인자도 호환 (v3.0/v3.1 호출자 대응)."""
    img = Image.new("RGBA", (400, 400), (200, 50, 50, 255))
    result = fit_to_canvas(img, canvas_size=600)
    assert result.size == (600, 600)
