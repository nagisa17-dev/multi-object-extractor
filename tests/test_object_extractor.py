# object_extractor.extract_objects 의 bbox 검출 정합성을 검증하는 테스트.
import numpy as np
from PIL import Image, ImageDraw

from src.core.object_extractor import DetectionResult, extract_objects


def test_detects_three_shapes(three_shapes_image):
    result = extract_objects(three_shapes_image)
    assert isinstance(result, DetectionResult)
    assert len(result.bboxes) == 3


def test_detects_four_shapes(four_shapes_image):
    bboxes = extract_objects(four_shapes_image).bboxes
    assert len(bboxes) == 4


def test_bbox_sorted_top_to_bottom_left_to_right(four_shapes_image):
    bboxes = extract_objects(four_shapes_image).bboxes
    # logo (top) 가 먼저 와야 한다. 그 뒤로 3개의 doll 이 좌->우.
    assert bboxes[0].centroid[1] < bboxes[1].centroid[1]   # logo above dolls
    # 3개의 doll 이 좌에서 우로 정렬되었는지 확인한다.
    doll_xs = [b.centroid[0] for b in bboxes[1:]]
    assert doll_xs == sorted(doll_xs)


def test_skips_label_zero_background(three_shapes_image):
    """L7. 전체 이미지 배경은 컴포넌트로 포함되지 않아야 한다."""
    bboxes = extract_objects(three_shapes_image).bboxes
    img_area = 1500 * 1000
    for b in bboxes:
        assert b.area < img_area * 0.9   # MAX_AREA_RATIO


def test_filters_tiny_noise(noisy_speck_image):
    """MIN_AREA_RATIO 미만의 점들은 제외되어야 한다."""
    bboxes = extract_objects(noisy_speck_image).bboxes
    assert len(bboxes) == 1   # 큰 원만 남는다.


def test_rgba_input_uses_alpha_channel(rgba_already_cropped_image):
    """L11. 입력이 RGBA 면 흰 배경 검출은 건너뛰고 알파 채널을 마스크로 사용한다."""
    bboxes = extract_objects(rgba_already_cropped_image).bboxes
    assert len(bboxes) == 1
    b = bboxes[0]
    assert 90 < b.x < 110 and 90 < b.y < 110
    assert 280 < b.w < 320 and 280 < b.h < 320


def test_bbox_dimensions_are_integers(three_shapes_image):
    bboxes = extract_objects(three_shapes_image).bboxes
    for b in bboxes:
        assert isinstance(b.x, int) and isinstance(b.y, int)
        assert isinstance(b.w, int) and isinstance(b.h, int)
        assert isinstance(b.area, int)


def test_white_threshold_param_affects_detection():
    """white_threshold 파라미터가 검출 결과에 영향을 주는지 확인한다."""
    # 배경 245 위 검은 원. 기본 threshold (240) 로는 검은 원 1개만 검출된다.
    img = Image.new("RGB", (500, 500), (245, 245, 245))
    ImageDraw.Draw(img).ellipse([100, 100, 400, 400], fill=(0, 0, 0))

    bboxes_default = extract_objects(img).bboxes                          # threshold 240.
    bboxes_relaxed = extract_objects(img, white_threshold=250).bboxes     # 배경도 객체로 잡혀 단일 큰 영역이 MAX_AREA_RATIO 로 제외.

    # 두 호출 결과가 동일하지 않으면 파라미터가 동작에 영향을 준 것이다.
    assert len(bboxes_default) != len(bboxes_relaxed)


# v3 추가

def test_detection_result_carries_labels(three_shapes_image):
    """v3. DetectionResult.labels 는 HxW int 배열이며 bbox.label_id 매핑이 일관된다."""
    result = extract_objects(three_shapes_image)
    assert result.labels.shape == (1000, 1500)
    for b in result.bboxes:
        assert b.label_id >= 1
        mask = (result.labels == b.label_id)
        assert mask.any(), f"label {b.label_id} not found in labels array"
        # 라벨 마스크의 bounding box 가 bbox 와 일치해야 한다.
        ys, xs = mask.nonzero()
        assert xs.min() == b.x
        assert ys.min() == b.y
        assert xs.max() == b.x + b.w - 1
        assert ys.max() == b.y + b.h - 1


def test_label_ids_are_unique(four_shapes_image):
    """v3. bbox 별 label_id 는 중복되지 않는다."""
    bboxes = extract_objects(four_shapes_image).bboxes
    ids = [b.label_id for b in bboxes]
    assert len(ids) == len(set(ids))


def test_close_kernel_changes_separation():
    """v3. close_kernel 이 작아지면 가까운 두 점이 따로 검출되어야 한다."""
    img = Image.new("RGB", (500, 500), (255, 255, 255))
    d = ImageDraw.Draw(img)
    # 두 작은 사각형 사이 7px 간격.
    d.rectangle([100, 200, 240, 340], fill=(0, 0, 0))
    d.rectangle([247, 200, 387, 340], fill=(0, 0, 0))

    small_close = extract_objects(img, close_kernel=3).bboxes
    big_close = extract_objects(img, close_kernel=20).bboxes
    # 큰 closing kernel 은 둘을 묶고, 작은 closing kernel 은 둘을 분리한다.
    assert len(small_close) == 2
    assert len(big_close) == 1
