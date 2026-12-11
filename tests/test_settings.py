# UserSettings 직렬화 / 클램핑 동작 테스트.
import json

from src.utils.settings import UserSettings, load_settings, save_settings


def test_defaults_within_range():
    s = UserSettings()
    s2 = UserSettings(**vars(s)).clamp()
    assert s2.canvas_w == s.canvas_w
    assert s2.canvas_h == s.canvas_h
    assert s2.fill_ratio == s.fill_ratio
    assert s2.close_kernel == s.close_kernel


def test_clamp_out_of_range():
    s = UserSettings(canvas_w=10, canvas_h=99999, fill_ratio=2.0, close_kernel=999).clamp()
    assert s.canvas_w >= 100
    assert s.canvas_h <= 4000
    assert s.fill_ratio <= 1.0
    assert s.close_kernel == 60


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    s = UserSettings(canvas_w=1500, canvas_h=900, fill_ratio=0.65, close_kernel=12)
    save_settings(s, path=path)
    assert path.exists()
    loaded = load_settings(path=path)
    assert loaded.canvas_w == 1500
    assert loaded.canvas_h == 900
    assert abs(loaded.fill_ratio - 0.65) < 1e-6
    assert loaded.close_kernel == 12


def test_load_missing_file_returns_defaults(tmp_path):
    path = tmp_path / "missing.json"
    s = load_settings(path=path)
    assert isinstance(s, UserSettings)


def test_load_broken_json_returns_defaults(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{not valid json", encoding="utf-8")
    s = load_settings(path=path)
    assert isinstance(s, UserSettings)


def test_load_unknown_keys_ignored(tmp_path):
    path = tmp_path / "extra.json"
    payload = {
        "canvas_w": 800,
        "canvas_h": 600,
        "fill_ratio": 0.75,
        "close_kernel": 7,
        "unknown_field": "ignored",
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    s = load_settings(path=path)
    assert s.canvas_w == 800
    assert s.canvas_h == 600
    assert abs(s.fill_ratio - 0.75) < 1e-6
    assert s.close_kernel == 7


# v3.1 추가 (최근 사용 저장 폴더)

def test_last_output_dir_default_empty():
    s = UserSettings()
    assert s.last_output_dir == ""


def test_last_output_dir_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    target = "C:\\pictures\\my_outputs"
    s = UserSettings(last_output_dir=target)
    save_settings(s, path=path)
    loaded = load_settings(path=path)
    assert loaded.last_output_dir == target


def test_last_output_dir_clamp_non_string():
    s = UserSettings(last_output_dir=None).clamp()  # type: ignore[arg-type]
    assert s.last_output_dir == ""


def test_load_pre_v3_1_config_uses_default_last_dir(tmp_path):
    """v3.0 config.json 에는 last_output_dir 키가 없다. 로드 시 기본값(빈 문자열) 사용.

    v3.0 / v3.1 에는 canvas_size 단일 값을 썼으므로 함께 호환되는지 검증.
    """
    path = tmp_path / "v3_0.json"
    payload = {"canvas_size": 600, "fill_ratio": 0.7, "close_kernel": 4}
    path.write_text(json.dumps(payload), encoding="utf-8")
    s = load_settings(path=path)
    # v3.2 마이그레이션. canvas_size 600 → canvas_w / canvas_h 양쪽 600.
    assert s.canvas_w == 600
    assert s.canvas_h == 600
    assert s.last_output_dir == ""


# v3.2 추가 (W/H 분리 + canvas_size 마이그레이션)

def test_v3_2_canvas_w_h_independent(tmp_path):
    """v3.2. canvas_w 와 canvas_h 를 따로 저장/로드 가능."""
    path = tmp_path / "config.json"
    s = UserSettings(canvas_w=1200, canvas_h=400)
    save_settings(s, path=path)
    loaded = load_settings(path=path)
    assert loaded.canvas_w == 1200
    assert loaded.canvas_h == 400


def test_v3_1_to_v3_2_migration_canvas_size(tmp_path):
    """v3.1 config.json 에 canvas_size 만 있어도 v3.2 가 canvas_w / canvas_h 양쪽에 적용."""
    path = tmp_path / "v3_1.json"
    payload = {"canvas_size": 800, "fill_ratio": 0.85, "close_kernel": 6, "last_output_dir": "C:\\out"}
    path.write_text(json.dumps(payload), encoding="utf-8")
    s = load_settings(path=path)
    assert s.canvas_w == 800
    assert s.canvas_h == 800
    assert s.last_output_dir == "C:\\out"


def test_v3_2_mixed_old_and_new_keys_prefer_new(tmp_path):
    """canvas_size 와 canvas_w / canvas_h 가 모두 있으면 새 키 우선."""
    path = tmp_path / "mixed.json"
    payload = {"canvas_size": 800, "canvas_w": 1200, "canvas_h": 600}
    path.write_text(json.dumps(payload), encoding="utf-8")
    s = load_settings(path=path)
    assert s.canvas_w == 1200
    assert s.canvas_h == 600


def test_use_subfolder_default_and_roundtrip(tmp_path):
    assert UserSettings().use_subfolder is False
    path = tmp_path / "config.json"
    save_settings(UserSettings(use_subfolder=True), path=path)
    assert load_settings(path=path).use_subfolder is True


def test_use_subfolder_clamp_non_bool():
    assert UserSettings(use_subfolder="yes").clamp().use_subfolder is False


def test_load_pre_v3_4_config_defaults_subfolder(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"canvas_w": 800, "canvas_h": 800}), encoding="utf-8")
    assert load_settings(path=path).use_subfolder is False


def test_split_kernel_default_clamp_roundtrip(tmp_path):
    assert UserSettings().split_kernel == 5
    assert UserSettings(split_kernel=99).clamp().split_kernel == 40
    assert UserSettings(split_kernel=-3).clamp().split_kernel == 0
    path = tmp_path / "config.json"
    save_settings(UserSettings(split_kernel=9), path=path)
    assert load_settings(path=path).split_kernel == 9
