# v3.10 갤러리는 내용이 화면보다 길 때만 스크롤되어야 한다.
from types import SimpleNamespace

import pytest
from PIL import Image


def test_gallery_scrolls_only_when_content_overflows():
    tk = pytest.importorskip("tkinter")
    from src.gui.object_gallery import ObjectGallery

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        root.geometry("680x480+0+0")
        gallery = ObjectGallery(root)
        gallery.pack(fill="both", expand=True)

        def top_after_wheel(n, delta):
            obj = SimpleNamespace(thumbnail=Image.new("RGB", (200, 200)), suggested_filename="a.png")
            gallery.set_objects([obj] * n)
            root.update()
            for _ in range(3):
                gallery._on_wheel(SimpleNamespace(delta=delta))
            root.update()
            return gallery._canvas.canvasy(0)

        assert top_after_wheel(2, -120) == 0
        assert top_after_wheel(2, 120) == 0
        assert top_after_wheel(10, -120) > 0
        assert top_after_wheel(2, -120) == 0   # 많았다가 줄어도 고정
    finally:
        root.destroy()
