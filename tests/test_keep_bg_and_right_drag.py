# 배경 교체 끄기(keep_background)와 우클릭 드래그 영역 삭제(v3.11) 테스트.
import json
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from src.core.pipeline import compose_box, extract_and_compose
from src.utils.settings import UserSettings, load_settings, save_settings

SKY = (170, 221, 245)
SHADE = (150, 195, 216)   # SKY 가 어두워진 그림자


def _scene():
    """하늘색 배경. 빨간 사각형(+그림자) 하나와 초록 사각형 하나."""
    img = Image.new("RGB", (1000, 600), SKY)
    d = ImageDraw.Draw(img)
    d.rectangle([110, 110, 320, 420], fill=SHADE)
    d.rectangle([100, 100, 300, 400], fill=(200, 30, 30))
    d.rectangle([600, 100, 850, 400], fill=(20, 120, 40))
    return img


def test_keep_background_keeps_shadow_and_hides_neighbors(saved_to_disk):
    path = saved_to_disk(_scene())
    res = extract_and_compose(path, source_bg=SKY, output_bg=(0, 0, 0), keep_background=True, fill_ratio=0.5)
    red = res.objects[0].preview
    assert red.getpixel((2, 2)) == SKY                  # 결과 배경색(검정) 무시
    colors = {c for _, c in red.getcolors(maxcolors=10**6)}
    assert SHADE in colors and (20, 120, 40) not in colors
    off = extract_and_compose(path, source_bg=SKY, output_bg=(0, 0, 0), fill_ratio=0.5).objects[0].preview
    assert SHADE not in {c for _, c in off.getcolors(maxcolors=10**6)}


def test_keep_background_with_manual_box(saved_to_disk):
    res = extract_and_compose(saved_to_disk(_scene()), source_bg=SKY, keep_background=True)
    obj = compose_box(res, (90, 90, 240, 340), source_bg=SKY, keep_background=True)
    assert obj.preview.size == (1000, 1000)
    assert SHADE in {c for _, c in obj.preview.getcolors(maxcolors=10**6)}


def test_keep_background_setting(tmp_path):
    path = tmp_path / "config.json"
    save_settings(UserSettings(keep_background=True), path=path)
    assert load_settings(path=path).keep_background is True
    path.write_text(json.dumps({"keep_background": "yes"}), encoding="utf-8")
    assert load_settings(path=path).keep_background is False


def test_right_drag_in_window(monkeypatch, saved_to_disk):
    tk = pytest.importorskip("tkinter")
    import src.gui.main_window as mw

    monkeypatch.setattr(mw, "load_settings", lambda: UserSettings(source_bg="#AADDF5"))
    monkeypatch.setattr(mw, "save_settings", lambda s: None)
    # 스레드 대신 바로 실행.
    monkeypatch.setattr(
        mw.threading, "Thread", lambda target, args, daemon: SimpleNamespace(start=lambda: target(*args))
    )
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        win = mw.MainWindow(root)
        root.update()
        win._on_file_selected(saved_to_disk(_scene()), follow_source_dir=False)
        win._poll_queue()
        root.update()
        dz = win.drop_zone

        def right_drag(a, b):
            (x1, y1, _, _), (x2, y2, _, _) = dz._to_screen((*a, 1, 1)), dz._to_screen((*b, 1, 1))
            dz._on_delete_press(SimpleNamespace(x=x1, y=y1))
            if b != a:
                dz._on_motion(SimpleNamespace(x=x2, y=y2))
            dz._on_release(None)
            root.update()

        before = win.current_result.objects[1].preview.tobytes()
        win.gallery._vars[1].set(False)
        right_drag((200, 200), (200, 200))                    # 클릭만 하면 아무 일 없음
        right_drag((400, 450), (550, 550))                    # 닿은 영역이 없음
        assert len(win.current_result.objects) == 2
        right_drag((50, 50), (150, 150))                      # 첫 영역의 모서리에만 닿아도 삭제
        assert len(win.current_result.objects) == len(dz._boxes) == 1
        assert win.current_result.objects[0].preview.tobytes() == before   # 남은 객체의 그림은 그대로
        assert win.gallery.get_selected_indices() == []       # 체크 상태 유지

        win.settings_bar.keep_bg_var.set(True)
        win.settings_bar._sync_output_bg_state()
        assert str(win.settings_bar._color_widgets["output_bg"][0].cget("state")) == "disabled"
        win.settings_bar._handle_apply()                      # 다시 검출하면 모두 돌아온다
        win._poll_queue()
        assert win._settings.keep_background is True
        assert len(win.current_result.objects) == 2
        right_drag((50, 50), (900, 500))                      # 한 번에 여러 개
        assert win.current_result.objects == [] and dz._boxes == []
    finally:
        root.destroy()
