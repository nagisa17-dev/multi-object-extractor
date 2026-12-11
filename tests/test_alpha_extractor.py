# alpha_extractor.create_alpha 의 알파 생성 동작을 검증하는 테스트.
import numpy as np

from src.core.alpha_extractor import create_alpha


def test_white_pixels_become_transparent():
    bgr = np.full((100, 100, 3), 255, dtype=np.uint8)   # 전부 흰색
    rgba = create_alpha(bgr)
    assert rgba.mode == "RGBA"
    alpha = np.array(rgba.split()[3])
    assert alpha.max() == 0   # 전부 투명


def test_dark_pixels_become_opaque():
    bgr = np.full((100, 100, 3), 30, dtype=np.uint8)
    rgba = create_alpha(bgr)
    alpha = np.array(rgba.split()[3])
    assert alpha.min() == 255   # 전부 불투명


def test_soft_edge_has_intermediate_alpha():
    bgr = np.zeros((10, 10, 3), dtype=np.uint8)
    bgr[:, :] = 240    # soft band (230~250) 내부 값.
    rgba = create_alpha(bgr)
    alpha = np.array(rgba.split()[3])
    assert 0 < alpha[0, 0] < 255   # 완전 불투명도 완전 투명도 아님.


# v3 추가

def test_component_mask_drops_outside_pixels():
    """v3. component_mask 가 0 인 픽셀은 색에 상관없이 알파 0 이 되어야 한다."""
    bgr = np.zeros((10, 10, 3), dtype=np.uint8)
    bgr[:, :] = 30   # 전부 불투명 후보 (어두운 픽셀).
    mask = np.zeros((10, 10), dtype=np.uint8)
    mask[2:6, 2:6] = 1   # 가운데 4x4 만 마스크 활성.

    rgba = create_alpha(bgr, component_mask=mask)
    alpha = np.array(rgba.split()[3])

    assert alpha[3, 3] == 255   # 마스크 안쪽 = 불투명
    assert alpha[0, 0] == 0     # 마스크 바깥 = 투명
    assert alpha[8, 8] == 0


def test_component_mask_shape_mismatch_raises():
    """v3. 마스크 크기가 다르면 ValueError."""
    import pytest

    bgr = np.zeros((10, 10, 3), dtype=np.uint8)
    bad_mask = np.zeros((5, 5), dtype=np.uint8)
    with pytest.raises(ValueError, match="component_mask"):
        create_alpha(bgr, component_mask=bad_mask)


def test_rgba_input_with_component_mask():
    """v3. RGBA 입력에도 마스크 적용 가능."""
    rgba = np.zeros((10, 10, 4), dtype=np.uint8)
    rgba[:, :] = (100, 100, 100, 255)
    mask = np.zeros((10, 10), dtype=np.uint8)
    mask[0:5, :] = 1

    out = create_alpha(rgba, component_mask=mask)
    alpha = np.array(out.split()[3])
    assert alpha[2, 5] == 255
    assert alpha[7, 5] == 0
