# Multi-Object Extractor

흰 배경 사진 한 장에 함께 찍힌 여러 물건을 찾아, 각각 별도의 이미지로 저장하는 Windows용 데스크톱 프로그램입니다.
인터넷 연결이나 AI 모델 없이 동작합니다.

*A Windows desktop tool that finds multiple objects in a white-background image and saves each one as its own centered image. Works offline, no AI model required. The UI is in Korean.*

![실행 화면](docs/screenshot.png)

## 주요 기능

- 객체 자동 검출: 흰 배경 이미지와 배경이 투명한 PNG를 지원합니다.
- 맞닿은 객체 분리: 끈처럼 가는 부분으로 이어진 물건을 나눕니다.
- 영역 직접 편집: 미리보기에서 영역을 조정하거나 추가, 삭제합니다.
- 출력 설정: 이미지 크기와 물건이 차지하는 비율을 정합니다.
- 여러 장 일괄 처리, 드래그 앤 드롭, 클립보드 붙여넣기

입력은 PNG, JPG, WebP, 출력은 PNG와 JPG를 지원합니다.

## 실행

Python 3.11 이상이 필요합니다. Windows 11과 Python 3.14에서 확인했습니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python run.py
```

## 사용법

1. 이미지를 왼쪽 영역에 끌어다 놓거나 `Ctrl+V`로 붙여넣습니다.
2. 검출된 영역을 확인합니다. 필요하면 드래그로 조정하거나 추가하고, `Delete`로 지웁니다.
3. 오른쪽에서 저장할 항목을 고릅니다. 로고처럼 작은 것은 처음부터 선택이 해제돼 있습니다.
4. `실행`을 누르면 `원본이름_obj01.png` 형식으로 저장합니다.

여러 장이나 폴더를 넣으면, 확인을 거쳐 주요 객체를 각 원본 폴더에 한 번에 저장합니다.

| 설정 | 설명 | 조정 방법 |
|---|---|---|
| 출력 | 결과 이미지의 가로 x 세로 (px) | |
| 비율 | 물건이 이미지에서 차지하는 최대 비율 | |
| 구분 | 가까운 조각을 하나로 묶는 정도 | 한 물건이 여러 개로 나뉘면 올리고, 다른 물건이 합쳐지면 내립니다. |
| 분리 | 끊어낼 연결 부분의 굵기 (px) | 끈으로 이어진 물건이 합쳐지면 올립니다. 0이면 끕니다. |

설정을 바꾼 뒤 `적용`을 누르면 다시 검출합니다.

## 알아둘 점

- 결과의 배경은 PNG도 투명이 아닌 흰색입니다.
- 흰색이나 아주 밝은 물건은 배경과 구분되지 않을 수 있습니다.
- 직접 그린 영역에는 그 안에 걸친 다른 물건도 함께 들어갑니다.
- 작은 물건은 확대되므로 흐릴 수 있습니다.
- **같은 이름의 결과 파일이 있으면 확인 없이 덮어씁니다.** 따로 보관하려면 저장 폴더를 바꾸세요.
- EXIF 회전 정보를 반영하지 않으므로, 휴대폰 사진은 돌아가 보일 수 있습니다.
- 이미지를 외부로 전송하지 않습니다. 다만 `logs/`에는 파일 경로가, 임시 폴더에는 붙여넣은 이미지가 남습니다.

## 개발

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

`build.bat`을 실행하면 `dist\MultiObjectExtractor.exe`를 만듭니다.

- `src/core`: 객체 검출과 이미지 처리
- `src/gui`: tkinter 화면
- `tests`: 자동 테스트. 예제 이미지는 코드로 직접 그립니다.

## 라이선스

소스 코드는 [MIT](LICENSE)입니다.
EXE에는 OpenCV 등 별도 라이선스의 라이브러리가 포함되므로, EXE를 배포할 때는 해당 라이선스 고지도 함께 제공해야 합니다.
