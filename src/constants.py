# 앱 전역에서 사용하는 상수 정의 모듈.
APP_NAME = "Multi-Object Extractor"
APP_VERSION = "3.11.1"

# canvas defaults (사용자 설정 가능)
CANVAS_W_DEFAULT = 1000
CANVAS_H_DEFAULT = 1000
CANVAS_SIZE = 1000   # 하위 호환 (단일 정사각 가정 코드 경로 남아 있는 경우)
FILL_RATIO = 0.8
BG_COLOR = (255, 255, 255)

# canvas user settings bounds
CANVAS_SIZE_PRESETS: tuple[int, ...] = (500, 600, 800, 1000, 1500)
CANVAS_SIZE_MIN = 100
CANVAS_SIZE_MAX = 4000
FILL_RATIO_MIN = 0.50
FILL_RATIO_MAX = 1.00
FILL_RATIO_STEP = 0.05

# fill_ratio 콤보박스 선택 가능 값 (50, 55, 60, ..., 100).
FILL_RATIO_CHOICES: tuple[float, ...] = tuple(
    round(FILL_RATIO_MIN + i * FILL_RATIO_STEP, 2)
    for i in range(int((FILL_RATIO_MAX - FILL_RATIO_MIN) / FILL_RATIO_STEP) + 1)
)

# detection
WHITE_THRESHOLD = 240
MORPH_OPEN_KERNEL = 3
MORPH_CLOSE_KERNEL = 5
MIN_AREA_RATIO = 0.001
MAX_AREA_RATIO = 0.90
MIN_SIDE_PX = 30
ROW_TOLERANCE = 50

# detection user settings bounds (closing kernel 만 노출)
CLOSE_KERNEL_MIN = 1
CLOSE_KERNEL_MAX = 60   # v3.6: 30 -> 60 (고해상도 이미지용)

# v3.5: 가는 연결부 분리 (끈/헤일로 끝으로 붙은 객체). 0 = 끔.
# 이 값(px) 미만 폭의 연결부만으로 이어진 몸통들을 각각 다른 객체로 나눈다.
SPLIT_KERNEL = 5
SPLIT_KERNEL_MIN = 0
SPLIT_KERNEL_MAX = 40   # v3.6: 15 -> 40

# v3.5: 가장 큰 객체 대비 면적이 이 비율 미만이면 기본 선택 해제 (로고/문구 등).
AUTO_SELECT_MIN_REL_AREA = 0.30

# alpha
ALPHA_SOFT_LOW = 230   # gray <= this -> fully opaque
ALPHA_SOFT_HIGH = 250  # gray >= this -> fully transparent

# input / output (v3.4)
ACCEPTED_IMAGE_EXTS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp"})
USE_SUBFOLDER_DEFAULT = False   # True 면 저장 위치 아래 '{원본stem}_objects' 하위 폴더에 저장
SUBFOLDER_SUFFIX = "_objects"

# warning
SMALL_OBJECT_WARN_PX = 200
