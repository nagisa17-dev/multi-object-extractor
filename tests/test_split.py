# v3.5 가는 연결부 분리 (split_kernel) + 작은 객체 기본 선택 해제 테스트.
from PIL import Image, ImageDraw

from src.core.object_extractor import extract_objects
from src.core.pipeline import extract_and_compose


def _bridged_image():
    """두 몸통이 3px 끈으로 이어지고, 오른쪽 몸통에는 위로 가는 체인이 달린 이미지."""
    img = Image.new("RGB", (1200, 800), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.ellipse([100, 200, 500, 700], fill=(200, 60, 60))      # 왼쪽 몸통
    d.ellipse([700, 200, 1100, 700], fill=(60, 60, 200))     # 오른쪽 몸통
    d.line([(500, 450), (700, 450)], fill=(40, 40, 40), width=3)   # 가는 연결 끈
    d.line([(900, 40), (900, 210)], fill=(120, 120, 120), width=3)  # 오른쪽 체인
    return img


def test_split_off_keeps_bridged_as_one():
    r = extract_objects(_bridged_image(), split_kernel=0)
    assert len(r.bboxes) == 1


def test_split_separates_thin_bridge():
    r = extract_objects(_bridged_image(), split_kernel=5)
    assert len(r.bboxes) == 2
    left, right = sorted(r.bboxes, key=lambda b: b.x)
    # 연결 끈은 양쪽 몸통에서 같은 거리인 중간(x~600)에서 나뉜다.
    assert left.x < 120 and left.x + left.w <= 610
    # 체인은 geodesic 으로 오른쪽 몸통에 붙는다 -> 오른쪽 bbox 위쪽이 체인 끝까지.
    assert right.y <= 45
    # labels 도 분리 결과를 반영.
    assert r.labels[450, 300] == left.label_id
    assert r.labels[450, 900] == right.label_id
    assert r.labels[100, 900] == right.label_id


def test_split_does_not_oversplit_single_object():
    """가는 목으로 이어졌지만 한쪽이 작은 seed 면 (min_area 미만) 나누지 않는다."""
    img = Image.new("RGB", (1000, 1000), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.ellipse([300, 300, 700, 900], fill=(80, 80, 80))
    d.line([(500, 300), (500, 200)], fill=(80, 80, 80), width=3)
    d.ellipse([490, 190, 510, 210], fill=(80, 80, 80))   # 작은 장식 (seed 면적 미달)
    assert len(extract_objects(img, split_kernel=5).bboxes) == 1


def test_small_objects_auto_deselected(four_shapes_image, saved_to_disk):
    path = saved_to_disk(four_shapes_image)
    res = extract_and_compose(path)
    flags = [o.auto_selected for o in res.objects]
    assert flags == [False, True, True, True]   # obj01 = 로고


def test_four_objects_with_bridge_and_logo(saved_to_disk):
    """객체 4개 중 2개가 가는 끈으로 붙어 있고 작은 로고가 함께 있는 이미지."""
    img = Image.new("RGB", (1600, 1400), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.rectangle([40, 40, 200, 100], fill=(30, 30, 30))   # 로고
    for x, y in [(200, 150), (1000, 150), (200, 820), (1000, 820)]:
        d.ellipse([x, y, x + 400, y + 500], fill=(200, 90, 60))
    d.line([(1200, 640), (1200, 830)], fill=(60, 60, 60), width=3)   # 오른쪽 위아래 연결
    path = saved_to_disk(img)

    on = extract_and_compose(path, close_kernel=3)
    assert [o.auto_selected for o in on.objects].count(True) == 4
    assert [o.auto_selected for o in on.objects].count(False) == 1   # 로고는 해제
    # 분리를 끄면 이어진 두 객체가 하나로 합쳐진다.
    off = extract_and_compose(path, close_kernel=3, split_kernel=0)
    assert [o.auto_selected for o in off.objects].count(True) == 3
