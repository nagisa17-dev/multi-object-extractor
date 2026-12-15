# v3.8 배경색 지정 (원본 배경 인식색 / 결과 배경색 / 스포이드 / 색상 코드) 테스트.
import sys
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from src.core.pipeline import compose_box, extract_and_compose, process_batch
from src.utils.color import parse_hex, to_hex
from src.utils.settings import UserSettings, load_settings, save_settings

SKY = (120, 180, 230)


def _scene(bg):
    """단색 배경 위에 빨간 원(안쪽에 배경색 점)과 초록 사각형."""
    img = Image.new("RGB", (1000, 600), bg)
    d = ImageDraw.Draw(img)
    d.ellipse([100, 100, 400, 400], fill=(200, 30, 30))
    d.ellipse([220, 220, 280, 280], fill=bg)
    d.rectangle([600, 100, 850, 450], fill=(20, 120, 40))
    return img


def test_parse_hex():
    assert parse_hex(" #1a2B3c ") == (0x1A, 0x2B, 0x3C)
    assert parse_hex("fff") == (255, 255, 255)
    assert to_hex((1, 171, 255)) == "#01ABFF"
    for bad in ("", "#12345", "red", "#GGGGGG", "#1234567"):
        with pytest.raises(ValueError):
            parse_hex(bad)


def test_settings_roundtrip_and_fallback(tmp_path):
    path = tmp_path / "config.json"
    save_settings(UserSettings(source_bg="abc", output_bg="#102030"), path=path)
    s = load_settings(path=path)
    assert (s.source_bg, s.output_bg) == ("#AABBCC", "#102030")
    path.write_text('{"source_bg": "nope", "output_bg": 5}', encoding="utf-8")
    s = load_settings(path=path)
    assert (s.source_bg, s.output_bg) == ("#FFFFFF", "#FFFFFF")


@pytest.mark.parametrize("bg", [SKY, (0, 0, 0), (200, 200, 200)])
def test_detects_on_colored_background(bg, saved_to_disk):
    path = saved_to_disk(_scene(bg))
    with pytest.raises(ValueError):   # 흰 배경 가정으로는 전체가 한 덩어리
        extract_and_compose(path)
    res = extract_and_compose(path, source_bg=bg)
    assert len(res.objects) == 2
    assert res.objects[0].preview.getpixel((2, 2)) == (255, 255, 255)


def test_output_background_color(saved_to_disk):
    res = extract_and_compose(saved_to_disk(_scene((255, 255, 255))), output_bg=(10, 20, 30))
    assert len(res.objects) == 2
    for o in res.objects:
        assert o.preview.getpixel((2, 2)) == (10, 20, 30)
        assert o.thumbnail.getpixel((2, 2)) == (10, 20, 30)
    # 고리 안쪽처럼 큰 구멍은 결과 배경색이 보인다.
    assert res.objects[0].preview.getpixel((500, 500)) == (10, 20, 30)


def test_small_highlight_stays_opaque(saved_to_disk):
    img = _scene((255, 255, 255))
    ImageDraw.Draw(img).rectangle([702, 252, 704, 254], fill=(255, 255, 255))   # 작은 흰 하이라이트
    green = extract_and_compose(saved_to_disk(img), output_bg=(0, 0, 0)).objects[1]
    scale = 800 / 351
    x = round((1000 - 251 * scale) / 2 + (703.5 - 600) * scale)
    y = round(100 + (253.5 - 100) * scale)
    assert min(green.preview.getpixel((x, y))) > 240


def test_no_light_fringe_on_dark_output(saved_to_disk):
    """부드러운 가장자리에 섞인 흰색이 어두운 결과 배경에서 띠로 남지 않아야 한다."""
    img = _scene((255, 255, 255)).resize((500, 300), Image.LANCZOS)
    res = extract_and_compose(saved_to_disk(img), output_bg=(0, 0, 0))
    green = res.objects[1].preview
    row = [green.getpixel((x, 500)) for x in range(1000)]
    assert max(p[0] for p in row) < 60   # 원래 빨강 성분은 20


def test_compose_box_and_batch_use_colors(saved_to_disk, tmp_path):
    path = saved_to_disk(_scene(SKY), name="sky.png")
    res = extract_and_compose(path, source_bg=SKY)
    obj = compose_box(res, (80, 80, 350, 350), source_bg=SKY, output_bg=(0, 0, 0))
    assert obj.preview.getpixel((2, 2)) == (0, 0, 0)
    from pathlib import Path

    batch = process_batch([Path(path)], source_bg=SKY, output_bg=(0, 0, 0))
    assert batch.processed == 1 and len(batch.saved) == 2
    assert Image.open(batch.saved[0]).getpixel((2, 2)) == (0, 0, 0)


@pytest.fixture
def window(monkeypatch):
    tk = pytest.importorskip("tkinter")
    import src.gui.main_window as mw

    monkeypatch.setattr(mw, "load_settings", lambda: UserSettings())
    monkeypatch.setattr(mw, "save_settings", lambda s: None)
    monkeypatch.setattr(mw.messagebox, "showerror", lambda *a, **k: None)
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip(f"no display: {sys.exc_info()[1]}")
    win = mw.MainWindow(root)
    root.update()
    yield win
    root.destroy()


def _run_worker(win, path):
    win._worker_process(path, win._settings)
    win._poll_queue()
    win.root.update()


def test_eyedropper_after_failed_detection(window, saved_to_disk):
    """회색/하늘색 배경이라 검출에 실패해도 원본이 남아 스포이드로 찍고 다시 검출할 수 있다."""
    win, dz = window, window.drop_zone
    path = saved_to_disk(_scene(SKY))
    win._on_pick_color("source_bg")          # 이미지가 없으면 대기 상태가 되지 않는다
    assert dz._on_color is None

    _run_worker(win, path)
    assert win.current_result.objects == [] and dz._mode == "preview"

    win._on_pick_color("source_bg")
    dz._on_press(SimpleNamespace(x=dz._ox - 5, y=dz._oy + 5))   # 이미지 밖 클릭은 무시
    assert dz._on_color is not None
    dz._on_press(SimpleNamespace(x=dz._ox + 5, y=dz._oy + 5))
    assert dz._on_color is None and dz._drag is None
    assert win.settings_bar.color_vars["source_bg"].get() == to_hex(SKY)
    assert str(win.settings_bar._swatches["source_bg"].cget("background")) == to_hex(SKY)

    win._settings = win.settings_bar.get_settings()
    _run_worker(win, path)
    assert len(win.current_result.objects) == 2


def test_eyedropper_cancel_and_bad_code(window, saved_to_disk):
    win, dz = window, window.drop_zone
    _run_worker(win, saved_to_disk(_scene((255, 255, 255))))
    win._on_pick_color("output_bg")
    dz._finish_pick(None)
    assert dz._on_color is None
    assert win.settings_bar.color_vars["output_bg"].get() == "#FFFFFF"
    win.settings_bar.set_color("output_bg", "#12")
    with pytest.raises(ValueError, match="#RRGGBB"):
        win.settings_bar.get_settings()
