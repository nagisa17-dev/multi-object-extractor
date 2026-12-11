# 전체 파이프라인 (extract_and_compose + save_selected) end-to-end 테스트.
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from src.core.pipeline import extract_and_compose, save_selected


def test_extract_three_objects(three_shapes_image, saved_to_disk):
    path = saved_to_disk(three_shapes_image)
    result = extract_and_compose(path)
    assert len(result.objects) == 3
    for obj in result.objects:
        assert obj.preview.size == (1000, 1000)
        assert obj.preview.mode == "RGB"
        assert obj.thumbnail.size[0] <= 200 and obj.thumbnail.size[1] <= 200
        assert obj.suggested_filename.endswith(".png")
        assert "_obj" in obj.suggested_filename


def test_extract_filename_pattern(three_shapes_image, saved_to_disk):
    path = saved_to_disk(three_shapes_image, name="my_source.png")
    result = extract_and_compose(path)
    expected = ["my_source_obj01.png", "my_source_obj02.png", "my_source_obj03.png"]
    actual = [o.suggested_filename for o in result.objects]
    assert actual == expected


def test_save_selected_writes_files(three_shapes_image, saved_to_disk, tmp_path):
    path = saved_to_disk(three_shapes_image)
    result = extract_and_compose(path)
    out_dir = tmp_path / "output"
    saved = save_selected(result, [0, 2], str(out_dir))   # 가운데 객체는 건너뛴다.
    assert len(saved) == 2
    assert all(Path(p).exists() for p in saved)
    # 저장된 파일은 1000x1000 이어야 한다.
    for p in saved:
        assert Image.open(p).size == (1000, 1000)


def test_save_all_selected(three_shapes_image, saved_to_disk, tmp_path):
    path = saved_to_disk(three_shapes_image)
    result = extract_and_compose(path)
    out_dir = tmp_path / "output"
    saved = save_selected(result, list(range(len(result.objects))), str(out_dir))
    assert len(saved) == 3


def test_progress_callback_invoked(three_shapes_image, saved_to_disk):
    path = saved_to_disk(three_shapes_image)
    messages = []
    def cb(msg, ratio):
        messages.append((msg, ratio))
    extract_and_compose(path, progress_cb=cb)
    assert len(messages) >= 2
    assert messages[-1][1] == 1.0   # 마지막 ratio 는 1.0.


def test_no_objects_raises(saved_to_disk, tmp_path):
    img = Image.new("RGB", (500, 500), (255, 255, 255))   # 전부 흰색.
    path = saved_to_disk(img, name="empty.png")
    with pytest.raises(ValueError, match="객체"):
        extract_and_compose(path)


def test_jpg_output_format(three_shapes_image, saved_to_disk, tmp_path):
    path = saved_to_disk(three_shapes_image)
    result = extract_and_compose(path)
    out_dir = tmp_path / "out"
    saved = save_selected(result, [0], str(out_dir), format="JPG")
    assert saved[0].endswith(".jpg")
    assert Path(saved[0]).exists()


def test_small_object_warning(saved_to_disk):
    """SMALL_OBJECT_WARN_PX 미만 객체는 경고가 붙어야 한다."""
    img = Image.new("RGB", (1000, 1000), (255, 255, 255))
    ImageDraw.Draw(img).ellipse([400, 400, 550, 550], fill=(0, 0, 0))   # ~150px 객체.
    path = saved_to_disk(img, name="small.png")
    result = extract_and_compose(path)
    assert result.objects[0].warning is not None


def test_korean_path(three_shapes_image, tmp_path):
    """한글 경로 + 한글 파일명에서도 동작해야 한다."""
    korean_dir = tmp_path / "한글폴더"
    korean_dir.mkdir()
    src_path = korean_dir / "원본.png"
    three_shapes_image.save(src_path)
    result = extract_and_compose(str(src_path))
    out_dir = korean_dir / "결과"
    saved = save_selected(result, [0, 1, 2], str(out_dir))
    assert all(Path(p).exists() for p in saved)


# v3 추가

def test_custom_canvas_size_propagates(three_shapes_image, saved_to_disk):
    """v3. canvas_size 파라미터(호환)가 preview/저장본 크기에 반영되어야 한다."""
    path = saved_to_disk(three_shapes_image)
    result = extract_and_compose(path, canvas_size=500)
    for obj in result.objects:
        assert obj.preview.size == (500, 500)


def test_custom_fill_ratio_propagates(three_shapes_image, saved_to_disk):
    """v3. fill_ratio 0.6 적용 시 객체의 max 변이 canvas_size * 0.6."""
    import numpy as np

    path = saved_to_disk(three_shapes_image)
    result = extract_and_compose(path, canvas_size=1000, fill_ratio=0.6)
    obj = result.objects[0]
    arr = np.array(obj.preview)
    bg_mask = (arr != 255).any(axis=2)
    ys, xs = bg_mask.nonzero()
    side = max(xs.max() - xs.min() + 1, ys.max() - ys.min() + 1)
    assert abs(side - 600) <= 4


def test_v3_2_rectangular_canvas(three_shapes_image, saved_to_disk):
    """v3.2. canvas_w 와 canvas_h 다른 값을 받아 직사각형 preview 생성."""
    path = saved_to_disk(three_shapes_image)
    result = extract_and_compose(path, canvas_w=1500, canvas_h=500, fill_ratio=0.8)
    for obj in result.objects:
        assert obj.preview.size == (1500, 500)


def test_overlapping_bboxes_do_not_leak_other_object(saved_to_disk):
    """v3 핵심. bbox 사각형이 겹쳐도 다른 객체 픽셀이 결과에 섞이지 않아야 한다.

    구성. 빨간 L자 + L자의 빈 안쪽에 파란 작은 사각형. 두 객체의 픽셀은 닿지 않지만,
    빨간 객체의 bbox 가 파란 객체를 통째로 포함한다. component_mask 가 없으면 빨간
    객체 결과에 파란 사각형이 그대로 잘려 나가 함께 출력된다.
    """
    import numpy as np

    img = Image.new("RGB", (600, 600), (255, 255, 255))
    d = ImageDraw.Draw(img)
    # 빨간 L자 (두 직사각형 합성).
    d.rectangle([100, 100, 400, 140], fill=(220, 30, 30))   # 위쪽 가로 팔.
    d.rectangle([100, 100, 140, 300], fill=(220, 30, 30))   # 왼쪽 세로 팔.
    # 파란 작은 사각형. 빨간 L 의 bbox(x[100,400], y[100,300]) 안쪽이지만 L 픽셀과 닿지 않음.
    d.rectangle([300, 200, 380, 260], fill=(30, 30, 220))

    path = saved_to_disk(img, name="overlap.png")
    result = extract_and_compose(path)
    assert len(result.objects) == 2, "두 객체가 component 로 분리되어야 한다."

    # 빨간 L 의 bbox 가 파란 사각형 bbox 를 포함하는지 (겹침 보장) 검증.
    bboxes = [o.bbox for o in result.objects]
    bboxes_sorted = sorted(bboxes, key=lambda b: b.area, reverse=True)
    big, small = bboxes_sorted[0], bboxes_sorted[1]
    assert big.x <= small.x and big.y <= small.y
    assert big.x + big.w >= small.x + small.w
    assert big.y + big.h >= small.y + small.h

    # 각 객체 결과의 평균 색에 다른 객체 채널이 거의 섞이지 않아야 한다.
    def dominant_channel(pil_img):
        arr = np.array(pil_img)
        mask = (arr != 255).any(axis=2)
        return (
            int(arr[..., 0][mask].mean()),
            int(arr[..., 1][mask].mean()),
            int(arr[..., 2][mask].mean()),
        )

    for obj in result.objects:
        r, g, b = dominant_channel(obj.preview)
        if r > b:
            # 빨간 L 객체. 파란 채널 평균이 작아야 한다.
            assert b < 80, f"red object leaked blue avg=({r},{g},{b})"
        else:
            # 파란 사각형 객체. 빨간 채널 평균이 작아야 한다.
            assert r < 80, f"blue object leaked red avg=({r},{g},{b})"
