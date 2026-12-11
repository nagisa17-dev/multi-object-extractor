# v3.6 미리보기 영역 직접 편집 (compose_box / renumber_objects) + 설정 범위 테스트.
from PIL import Image

from src.core.pipeline import compose_box, extract_and_compose, renumber_objects
from src.utils.settings import UserSettings


def test_compose_box_crops_given_area(three_shapes_image, saved_to_disk):
    res = extract_and_compose(saved_to_disk(three_shapes_image, name="src.png"))
    obj = compose_box(res, (90, 190, 320, 520), canvas_w=400, canvas_h=300)
    assert (obj.bbox.x, obj.bbox.y, obj.bbox.w, obj.bbox.h) == (90, 190, 320, 520)
    assert obj.preview.size == (400, 300) and obj.preview.mode == "RGB"
    assert obj.auto_selected is True and obj.bbox.label_id == 0


def test_compose_box_clamps_outside_image(three_shapes_image, saved_to_disk):
    res = extract_and_compose(saved_to_disk(three_shapes_image))
    obj = compose_box(res, (1400, 900, 500, 500))   # 오른쪽 아래로 넘침 (이미지 1500x1000)
    assert obj.bbox.x + obj.bbox.w <= 1500 and obj.bbox.y + obj.bbox.h <= 1000


def test_compose_box_merges_two_objects(three_shapes_image, saved_to_disk):
    """영역 안 비흰색 픽셀은 모두 포함 -> 두 도형을 한 객체로 묶을 수 있다."""
    res = extract_and_compose(saved_to_disk(three_shapes_image))
    obj = compose_box(res, (90, 190, 820, 620), canvas_w=820, canvas_h=620, fill_ratio=1.0)
    px = obj.preview.load()
    w, _ = obj.preview.size
    left, right = px[w // 8, 310], px[w * 5 // 8, 310]
    assert left[0] > 150 and left[2] < 120     # 빨간 원
    assert right[2] > 150 and right[0] < 120   # 파란 사각형


def test_renumber_after_delete_and_add(three_shapes_image, saved_to_disk):
    res = extract_and_compose(saved_to_disk(three_shapes_image, name="my_src.png"))
    res.objects.pop(0)
    res.objects.append(compose_box(res, (0, 0, 50, 50)))
    renumber_objects(res)
    assert [o.suggested_filename for o in res.objects] == [
        "my_src_obj01.png", "my_src_obj02.png", "my_src_obj03.png"]
    assert [o.index for o in res.objects] == [0, 1, 2]


def test_widened_ranges():
    s = UserSettings(close_kernel=45, split_kernel=30).clamp()
    assert (s.close_kernel, s.split_kernel) == (45, 30)


def test_settings_bar_parse_int_range():
    import pytest

    from src.gui.settings_bar import SettingsBar

    assert SettingsBar._parse_int_range(" 37 ", "구분", 1, 60) == 37
    with pytest.raises(ValueError, match="1~60"):
        SettingsBar._parse_int_range("61", "구분", 1, 60)
    with pytest.raises(ValueError, match="0~40"):
        SettingsBar._parse_int_range("abc", "분리", 0, 40)
