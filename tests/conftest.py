# 테스트 전역 fixture. 실제 샘플 이미지를 합성으로 대체한다.
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

# src 패키지를 import 가능하도록 프로젝트 루트를 sys.path 에 추가한다.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture
def three_shapes_image():
    """1500x1000 흰 배경에 떨어진 3개의 도형."""
    img = Image.new("RGB", (1500, 1000), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.ellipse([100, 200, 400, 700], fill=(220, 50, 60))         # red circle  ~300x500
    d.rectangle([600, 200, 900, 800], fill=(40, 80, 200))       # blue rect    ~300x600
    d.polygon([(1100, 200), (1400, 200), (1250, 700)], fill=(40, 160, 80))  # green tri
    return img


@pytest.fixture
def four_shapes_image():
    """2000x1200 캔버스에 logo 1개 + doll 3개."""
    img = Image.new("RGB", (2000, 1200), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.rectangle([80, 80, 380, 220], fill=(30, 30, 30))          # logo top-left ~300x140
    d.ellipse([200, 400, 600, 1100], fill=(255, 120, 50))       # doll 1
    d.ellipse([800, 400, 1200, 1100], fill=(120, 200, 100))     # doll 2
    d.ellipse([1400, 400, 1800, 1100], fill=(200, 100, 200))    # doll 3
    return img


@pytest.fixture
def single_centered_object_image():
    """1000x1000 캔버스 정중앙에 객체 1개."""
    img = Image.new("RGB", (1000, 1000), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.ellipse([300, 300, 700, 700], fill=(50, 100, 200))
    return img


@pytest.fixture
def rgba_already_cropped_image():
    """500x500 RGBA. 이미 알파 채널이 객체를 정의하므로 흰 배경 검출 단계는 우회되어야 한다."""
    img = Image.new("RGBA", (500, 500), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([100, 100, 400, 400], fill=(200, 50, 80, 255))
    return img


@pytest.fixture
def noisy_speck_image():
    """객체 1개 + 작은 점 다수. 점들은 MIN_AREA_RATIO 로 필터링되어야 한다."""
    img = Image.new("RGB", (1000, 1000), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.ellipse([300, 300, 700, 700], fill=(0, 0, 0))
    # 작은 점들 추가 (4x4)
    for x, y in [(50, 50), (950, 50), (50, 950), (200, 200), (800, 800)]:
        d.rectangle([x, y, x + 3, y + 3], fill=(0, 0, 0))
    return img


@pytest.fixture
def saved_to_disk(tmp_path):
    """헬퍼. 임의의 PIL 이미지를 tmp_path 에 저장하고 경로 문자열을 반환한다."""
    def _save(img, name="input.png"):
        p = tmp_path / name
        img.save(p)
        return str(p)
    return _save
