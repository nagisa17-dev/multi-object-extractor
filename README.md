# Multi-Object Extractor

[한국어](#한국어) | [English](#english)

![Screenshot](docs/screenshot.png)

---

## 한국어

흰색 등 단색이나 그라데이션 배경의 사진 한 장에 함께 찍힌 여러 물건을 찾아, 각각 별도의 이미지로 저장하는 Windows용 데스크톱 프로그램입니다.
인터넷 연결이나 AI 모델 없이 동작합니다. 화면 언어는 오른쪽 위에서 한국어와 English 중에 고릅니다.

![실행 화면 (한국어)](docs/screenshot_ko.png)

### 주요 기능

- 객체 자동 검출: 흰 배경 이미지와 배경이 투명한 PNG를 지원합니다.
- 배경색 지정: 하늘색, 회색, 검정 같은 단색 배경도 스포이드나 색상 코드로 지정해 분리합니다. 그라데이션 배경은 자동으로 인식합니다.
- 그림자 제거: 색이 있는 배경에 생긴 그림자를 배경으로 처리합니다.
- 결과 배경: 저장할 배경색을 고르거나, 원본 배경과 그림자를 그대로 남길 수 있습니다.
- 맞닿은 객체 분리: 끈처럼 가는 부분으로 이어진 물건을 나눕니다.
- 영역 직접 편집: 미리보기에서 영역을 조정하거나 추가, 삭제합니다. 우클릭으로 끌면 닿은 영역을 한꺼번에 지웁니다.
- 출력 설정: 이미지 크기와 물건이 차지하는 비율을 정합니다.
- 여러 장 일괄 처리, 드래그 앤 드롭, 클립보드 붙여넣기
- 화면 언어 전환 (한국어 / English). 고른 언어는 저장됩니다.

입력은 PNG, JPG, WebP, 출력은 PNG와 JPG를 지원합니다.

### 실행

Python 3.11 이상이 필요합니다. Windows 11과 Python 3.14에서 확인했습니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python run.py
```

예제 이미지 `docs/sample.webp`로 바로 시험해 볼 수 있습니다.

### 사용법

1. 이미지를 왼쪽 영역에 끌어다 놓거나 `Ctrl+V`로 붙여넣습니다.
2. 검출된 영역을 확인합니다. 필요하면 드래그로 조정하거나 추가하고, `Delete`나 우클릭 드래그로 지웁니다.
3. 오른쪽에서 저장할 항목을 고릅니다. 로고처럼 작은 것은 처음부터 선택이 해제돼 있습니다.
4. `실행`을 누르면 `원본이름_obj01.png` 형식으로 저장합니다.

여러 장이나 폴더를 넣으면, 확인을 거쳐 주요 객체를 각 원본 폴더에 한 번에 저장합니다.

| 설정 | 설명 | 조정 방법 |
|---|---|---|
| 출력 | 결과 이미지의 가로 x 세로 (px) | |
| 비율 | 물건이 이미지에서 차지하는 최대 비율 | |
| 구분 | 가까운 조각을 하나로 묶는 정도 | 한 물건이 여러 개로 나뉘면 올리고, 다른 물건이 합쳐지면 내립니다. |
| 분리 | 끊어낼 연결 부분의 굵기 (px) | 끈으로 이어진 물건이 합쳐지면 올립니다. 0이면 끕니다. |
| 원본 배경 | 원본에서 배경으로 볼 색 | 배경이 흰색이 아니면 `스포이드`로 원본의 배경을 클릭합니다. |
| 결과 배경 | 저장되는 이미지의 배경색 | |
| 배경 교체 끄기 | 원본 배경과 그림자를 그대로 둡니다. | |

설정을 바꾼 뒤 `적용`을 누르면 다시 검출합니다.

#### 설정에 따른 검출 결과 예시

**구분** 값이 작으면 캐릭터와 이름표가 따로 잡히고, 커질수록 가까운 조각이 하나로 묶입니다.
예제 이미지(`docs/sample.webp`)에서 5는 캐릭터 4개만 선택(이름표, 로고는 해제), 30은 캐릭터와 이름표를 한 장으로, 60은 위아래 캐릭터까지 합쳐집니다.

![구분 값에 따른 결과](docs/settings_merge.png)

**분리** 값은 가는 끈으로 이어진 물건을 끊어 냅니다. 0이면 끈으로 이어진 두 물건이 한 장으로, 5면 각각 따로 저장됩니다.

![분리 값에 따른 결과](docs/settings_split.png)

**원본 배경** 색을 지정하면 흰색이 아닌 단색 배경에서도 물건을 찾습니다. 그라데이션 배경은 설정 없이 자동으로 처리합니다.

![원본 배경에 따른 결과](docs/settings_background.png)

빨간 영역은 저장 대상으로 선택된 객체, 회색은 크기가 작아 선택이 해제된 객체입니다.

### 알아둘 점

- 결과의 배경은 PNG도 투명이 아니라 `결과 배경`에서 고른 색입니다. 기본은 흰색입니다.
- 배경과 색이 비슷한 물건은 구분되지 않을 수 있습니다.
- 무늬가 있거나 여러 색으로 나뉜 배경은 지원하지 않습니다.
- 흰색, 회색, 검정 배경에서는 그림자를 지우지 않습니다.
- 직접 그린 영역에는 그 안에 걸친 다른 물건도 함께 들어갑니다.
- 작은 물건은 확대되므로 흐릴 수 있습니다.
- **같은 이름의 결과 파일이 있으면 확인 없이 덮어씁니다.** 따로 보관하려면 저장 폴더를 바꾸세요.
- EXIF 회전 정보를 반영하지 않으므로, 휴대폰 사진은 돌아가 보일 수 있습니다.
- 이미지를 외부로 전송하지 않습니다. 다만 `logs/`에는 파일 경로가, 임시 폴더에는 붙여넣은 이미지가 남습니다.

### 개발

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

`build.bat`을 실행하면 `dist\MultiObjectExtractor.exe`를 만듭니다.

- `src/core`: 객체 검출과 이미지 처리
- `src/gui`: tkinter 화면
- `src/i18n.py`: 화면 문구 (한국어 / English). 문구를 추가할 때는 두 언어 모두 넣습니다.
- `tests`: 자동 테스트. 테스트용 이미지는 코드로 직접 그립니다.

### 라이선스

소스 코드는 [MIT](LICENSE)입니다.
EXE에는 OpenCV 등 별도 라이선스의 라이브러리가 포함되므로, EXE를 배포할 때는 해당 라이선스 고지도 함께 제공해야 합니다.
예제 이미지 `docs/sample.webp`는 이 저장소의 시연용으로 AI가 생성한 그림입니다.

---

## English

A Windows desktop app that finds several objects photographed together on a solid (white by default) or gradient background and saves each one as its own image.
It works offline and needs no AI model. Switch the interface between Korean and English from the top-right corner.

### Features

- Automatic object detection on white backgrounds and on transparent PNGs.
- Background color: handle sky blue, gray, black and other solid backgrounds by picking the color with an eyedropper or typing a color code. Gradient backgrounds are recognized automatically.
- Shadow removal: shadows on colored backgrounds are treated as background.
- Output background: choose the saved background color, or keep the original background and shadows.
- Separates objects that touch through thin parts such as strings.
- Edit areas directly in the preview: resize, add or delete them. Right-drag removes every area it touches.
- Output settings: image size and how much of the image the object fills.
- Batch processing, drag and drop, and pasting from the clipboard.
- Korean / English interface. Your choice is remembered.

Input: PNG, JPG, WebP. Output: PNG or JPG.

### Getting started

Requires Python 3.11 or later. Tested on Windows 11 with Python 3.14.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python run.py
```

Try it right away with the sample image `docs/sample.webp`.

### How to use

1. Drop an image onto the left panel or paste it with `Ctrl+V`.
2. Check the detected areas. Drag to adjust or add an area, and press `Delete` or right-drag to remove areas.
3. Pick the items to save on the right. Small items such as logos start unselected.
4. Click `Run`. Files are saved as `<image name>_obj01.png`.

When you drop several images or a folder, the app asks once, then saves the main objects next to each source image.

| Setting | Meaning | How to tune |
|---|---|---|
| Size | Width x height of the output image (px) | |
| Fill | Maximum share of the image the object fills | |
| Merge | How strongly nearby pieces are joined | Raise it if one object is split into pieces. Lower it if separate objects are merged. |
| Split | Thickness of the connections to cut (px) | Raise it if objects joined by a string stay merged. 0 turns it off. |
| Source BG | Color treated as background in the source image | If the background is not white, click it with `Eyedropper`. |
| Output BG | Background color of the saved images | |
| Keep BG | Keeps the original background and shadows | |

After changing settings, click `Apply` to detect again.

#### How settings change the result

With a low **Merge** value, each character and its name tag are detected separately. Higher values join nearby pieces.
On the sample image (`docs/sample.webp`), 5 selects only the 4 characters (name tags and logo pieces are unselected), 30 joins each character with its name tag, and 60 also merges characters stacked above each other.

![Result by Merge value](docs/settings_merge.png)

**Split** cuts thin connections such as strings. At 0, two objects joined by a string become one image. At 5, they are saved separately.

![Result by Split value](docs/settings_split.png)

Set **Source BG** to find objects on solid backgrounds other than white. Gradient backgrounds are handled automatically, with no setting.

![Result by Source BG](docs/settings_background.png)

Red boxes are objects selected for saving. Gray boxes are small objects that start unselected.

### Good to know

- The output background is the color set in `Output BG` (white by default), not transparent, even for PNG.
- Objects close in color to the background may not be separated from it.
- Patterned or multi-color backgrounds are not supported.
- Shadows are not removed on white, gray or black backgrounds.
- An area you draw by hand includes anything else inside it.
- Small objects are scaled up and may look blurry.
- **Existing output files with the same name are overwritten without asking.** Choose another folder to keep them.
- EXIF rotation is ignored, so phone photos may appear rotated.
- Images are never sent anywhere. File paths are written to `logs/`, and pasted images are kept in the temp folder.

### Development

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

Run `build.bat` to build `dist\MultiObjectExtractor.exe`.

- `src/core`: object detection and image processing
- `src/gui`: tkinter interface
- `src/i18n.py`: interface text (Korean / English). Add every new string in both languages.
- `tests`: automated tests. Test images are drawn in code.

### License

The source code is [MIT](LICENSE).
The EXE bundles libraries under their own licenses, such as OpenCV. Include their license notices when you distribute the EXE.
The sample image `docs/sample.webp` is AI-generated for demonstrating this repository.
