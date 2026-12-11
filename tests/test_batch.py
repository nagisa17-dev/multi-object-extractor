# v3.4 일괄 처리 / 하위 폴더 / 입력 경로 수집 헬퍼 테스트.
from pathlib import Path

from PIL import Image

from src.core.pipeline import collect_image_paths, process_batch, resolve_save_dir


def test_resolve_save_dir_plain(tmp_path):
    assert resolve_save_dir(tmp_path, tmp_path / "a.png", False) == tmp_path


def test_resolve_save_dir_subfolder(tmp_path):
    assert resolve_save_dir(tmp_path, "x/상품 사진.jpg", True) == tmp_path / "상품 사진_objects"


def test_collect_image_paths_files_and_folder(tmp_path):
    d = tmp_path / "한글 폴더"
    d.mkdir()
    for name in ("b.png", "a.JPG", "note.txt", "c.webp"):
        (d / name).write_bytes(b"x")
    (d / "sub").mkdir()
    (d / "sub" / "deep.png").write_bytes(b"x")
    single = tmp_path / "z.png"
    single.write_bytes(b"x")

    got = collect_image_paths([str(single), str(d), str(d / "b.png")])
    # 입력 순서 유지, 폴더 안은 이름순, 비재귀, 비지원 확장자 제외, 중복 제거.
    assert [p.name for p in got] == ["z.png", "a.JPG", "b.png", "c.webp"]


def test_collect_image_paths_missing_and_unsupported(tmp_path):
    (tmp_path / "doc.pdf").write_bytes(b"x")
    assert collect_image_paths([str(tmp_path / "doc.pdf"), str(tmp_path / "nope.png")]) == []


def test_process_batch_saves_each_to_source_folder(three_shapes_image, four_shapes_image, tmp_path):
    d1 = tmp_path / "폴더 1"
    d2 = tmp_path / "폴더2"
    d1.mkdir()
    d2.mkdir()
    p1 = d1 / "first.png"
    p2 = d2 / "second.png"
    three_shapes_image.save(p1)
    four_shapes_image.save(p2)

    res = process_batch([p1, p2], canvas_w=300, canvas_h=200)
    assert res.processed == 2 and res.failed == []
    # four_shapes 의 로고(obj01)는 작아서 auto_selected=False -> 일괄 저장 제외.
    assert len(res.saved) == 6
    assert sorted(x.name for x in d1.glob("first_obj*.png")) == [f"first_obj0{i}.png" for i in (1, 2, 3)]
    assert sorted(x.name for x in d2.glob("second_obj*.png")) == [f"second_obj0{i}.png" for i in (2, 3, 4)]
    assert Image.open(d1 / "first_obj01.png").size == (300, 200)


def test_process_batch_subfolder_and_failure(three_shapes_image, tmp_path):
    good = tmp_path / "good.png"
    three_shapes_image.save(good)
    blank = tmp_path / "blank.png"
    Image.new("RGB", (200, 200), "white").save(blank)   # 객체 없음 -> 실패 기록

    res = process_batch([blank, good], format="JPG", use_subfolder=True)
    assert res.processed == 1
    assert len(res.failed) == 1 and Path(res.failed[0][0]).name == "blank.png"
    out = tmp_path / "good_objects"
    assert sorted(p.name for p in out.iterdir()) == ["good_obj01.jpg", "good_obj02.jpg", "good_obj03.jpg"]
