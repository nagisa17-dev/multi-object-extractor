# 색상 코드(#RRGGBB)와 RGB 튜플을 서로 바꾸는 유틸.
import re

_HEX_RE = re.compile(r"#?([0-9a-fA-F]{6}|[0-9a-fA-F]{3})")


def parse_hex(text: str) -> tuple[int, int, int]:
    """'#RRGGBB' / 'RRGGBB' / '#RGB' -> (r, g, b). 형식이 아니면 ValueError."""
    m = _HEX_RE.fullmatch(text.strip())
    if m is None:
        raise ValueError(f"invalid color code {text!r}")
    h = m.group(1)
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb)
