# v3.7 한국어/영어 화면 전환 테스트 (번역표 일관성, 설정 저장, 실제 창 전환).
import re
import string

import pytest

from src import i18n
from src.i18n import LANGUAGES, STRINGS, get_language, set_language, t
from src.utils.settings import UserSettings, load_settings, save_settings


@pytest.fixture(autouse=True)
def _restore_language():
    yield
    set_language("ko")


def _fields(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_all_languages_have_same_keys():
    for code in LANGUAGES:
        assert STRINGS[code].keys() == STRINGS["ko"].keys(), code


def test_placeholders_match_between_languages():
    for key, ko in STRINGS["ko"].items():
        assert _fields(STRINGS["en"][key]) == _fields(ko), key


def test_english_has_no_korean():
    hangul = re.compile("[가-힣]")
    assert not [k for k, v in STRINGS["en"].items() if hangul.search(v)]


def test_switch_and_format():
    set_language("en")
    assert get_language() == "en"
    assert t("status_saved", n=3) == "Saved 3 files."
    set_language("ko")
    assert t("status_saved", n=3) == "3개 파일이 저장되었습니다."


def test_unknown_language_falls_back_to_default():
    set_language("fr")
    assert get_language() == i18n.DEFAULT_LANGUAGE


def test_language_setting_roundtrip_and_clamp(tmp_path):
    path = tmp_path / "config.json"
    save_settings(UserSettings(language="en"), path=path)
    assert load_settings(path=path).language == "en"
    assert UserSettings(language="xx").clamp().language == "ko"
    # 언어 키가 없는 이전 config.json 은 한국어.
    path.write_text('{"canvas_w": 800}', encoding="utf-8")
    assert load_settings(path=path).language == "ko"


def test_pipeline_messages_follow_language(four_shapes_image, saved_to_disk):
    from src.core.pipeline import extract_and_compose

    set_language("en")
    seen = []
    extract_and_compose(saved_to_disk(four_shapes_image), progress_cb=lambda m, r: seen.append(m))
    assert seen[0] == "Reading the image..." and seen[-1] == "Done."


def test_main_window_switches_language_keeping_result(three_shapes_image, saved_to_disk, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import src.gui.main_window as mw
    from src.core.pipeline import extract_and_compose

    saved = []
    monkeypatch.setattr(mw, "load_settings", lambda: UserSettings())
    monkeypatch.setattr(mw, "save_settings", lambda s: saved.append(s.language))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    root.withdraw()
    try:
        win = mw.MainWindow(root)
        assert win.btn_run.cget("text") == "실행"
        win.current_result = extract_and_compose(saved_to_disk(three_shapes_image))
        win._on_extraction_done(win.current_result)
        win.gallery.deselect_all()
        win.format_var.set("JPG")

        win.lang_var.set("English")
        win._on_language_selected()
        assert saved[-1] == "en" and win._settings.language == "en"
        assert win.btn_run.cget("text") == "Run"
        assert win.btn_select_all.cget("text") == "Select all"
        # 결과, 체크 해제, 포맷은 유지된다.
        assert len(win.gallery._vars) == len(win.current_result.objects) == 3
        assert win.gallery.get_selected_indices() == []
        assert win.format_var.get() == "JPG"
        assert str(win.btn_run.cget("state")) == "normal"

        win.lang_var.set("한국어")
        win._on_language_selected()
        assert win.btn_run.cget("text") == "실행"
    finally:
        root.destroy()
