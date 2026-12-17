# CAMERA ][ 국어·수학 문제 카메라

Windows에서 실제 사진을 처리하려면 **windows-test.cmd** 또는 `python main.py gui --files`를 실행한다. [설치와 사용 방법](CAMERA.md)

Raspberry Pi 4B, 5MP CSI 카메라와 7인치 터치스크린용 Python 프로그램이다. [촬영 화면과 설치 방법](CAMERA.md), [회로와 전원 검토 사항](review.diff)을 먼저 확인한다.

카메라 없이 실행하려면 Tk와 Pillow를 설치한 환경에서 `python main.py gui --demo`를 실행한다. 시연에서는 전처리와 SymPy 계산을 실제로 수행하며 OCR과 풀이에는 예시 데이터를 쓴다.

아래는 별도로 실행할 수 있는 이미지 전처리 명령이다. 이 명령에는 Pillow만 필요하다. `preprocess.py`에 이미지 처리 함수가 있고 `config.py`에 기본값과 크기 제한이 있다.

## DietPi에서 준비하기

64비트 Linux와 Python 3.11~3.13을 권장한다. [Pillow의 Python 지원표](https://pillow.readthedocs.io/en/stable/installation/python-support.html)와 [Pillow 13.0.0 배포 파일](https://pypi.org/project/pillow/13.0.0/#files)에서 이 범위의 CPython용 Linux ARM64 휠을 확인했다. 대상 장치에서 아키텍처가 `aarch64`인지, glibc가 2.27 이상인지 확인한다.

```sh
uname -m
getconf GNU_LIBC_VERSION
python3 --version
```

Python과 venv가 설치되어 있으면 프로젝트 폴더에서 다음 명령을 실행한다.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-cache-dir -r requirements.txt
python -m unittest discover -v
```

장치가 오프라인이면 대상과 CPU 아키텍처, 운영체제, Python 버전이 같은 환경에서 [설치 파일을 준비](https://pip.pypa.io/en/stable/cli/pip_download/)한다.

```sh
python -m pip download --only-binary=:all: --dest wheels -r requirements.txt
```

프로젝트와 `wheels/`를 장치로 옮긴다. 가상환경을 만든 뒤 위의 온라인 설치 명령 대신 [로컬 설치](https://pip.pypa.io/en/stable/cli/pip_install/)를 실행한다.

```sh
python -m pip install --no-index --find-links=wheels --no-cache-dir -r requirements.txt
```

## 디지털 문제 비교

`input/문제.png`를 준비하고 프로젝트 폴더에서 실행한다.

```sh
python main.py compare input/문제.png
```

451×361 RGB 입력의 경우 `output/문제/compare/`에 다음 파일이 생긴다.

| 파일 | 처리 | 크기 |
| --- | --- | --- |
| `original.png` | 기준본 | 451×361 |
| `gray.png` | 8비트 회색조 | 451×361 |
| `x2.png` | 가로·세로 2배 | 902×722 |
| `gray_x2.png` | 회색조 변환 후 가로·세로 2배 | 902×722 |

기준본은 EXIF 방향을 바로잡은 뒤 PNG로 저장한다. 투명 영역은 흰 배경에 합성하고 촬영 메타데이터는 제거한다. 원본 파일은 그대로 둔다. 비교본에는 노이즈 제거, 대비 조정, 이진화를 적용하지 않는다. 확대본 두 장은 차례로 생성해 저장한다.

이미 있는 파일은 덮어쓰지 않는다. 다른 폴더에 다시 저장하려면 `python main.py compare input/문제.png -o output/비교2`처럼 경로를 지정한다.

## 촬영 이미지 처리

```sh
python main.py preprocess input/촬영.jpg
```

기본 출력은 `output/촬영/processed.png`다. EXIF에 따른 가로·세로 방향을 바로잡고 원래 해상도를 유지한다. 기울기와 문서 모서리는 직접 지정한다. 아래 숫자는 2592×1944 사진을 가정한 예시다.

```sh
# 문제 영역을 자르고 시계 방향으로 1.5도 회전
python main.py preprocess input/촬영.jpg --roi 100 80 2450 1860 --rotate -1.5 -o output/촬영/crop.png

# 종이의 네 모서리를 기준으로 원근을 보정하고 조명을 균일하게 조정
python main.py preprocess input/촬영.jpg --corners 260 150 2350 190 2430 1780 180 1820 --normalize-light --grayscale -o output/촬영/page.png

# 원본 해상도와 비교할 축소본을 별도로 생성
python main.py preprocess input/촬영.jpg --max-side 1536 -o output/촬영/1536.png
```

| 옵션 | 사용 기준 |
| --- | --- |
| `--roi L T R B` | EXIF 보정 후 왼쪽, 위, 오른쪽, 아래 경계. 오른쪽과 아래 경계는 제외한다. |
| `--corners x1 y1 … x4 y4` | 좌상, 우상, 우하, 좌하 순의 경계 좌표. ROI를 지정했다면 잘라낸 영역의 왼쪽 위가 (0, 0)이다. 마주 보는 두 변 중 긴 쪽을 기준으로 출력 폭과 높이를 정한다. |
| `--rotate 각도` | 반시계 방향이 양수다. 모서리가 잘리지 않도록 캔버스를 넓히고 흰색으로 채운다. |
| `--grayscale` | 회색조로 바꾼다. 검정과 흰색 두 값으로 나누지 않는다. |
| `--scale 배율` | 가로와 세로에 같은 배율을 적용한다. 예를 들어 0.5는 절반, 2는 두 배다. |
| `--max-side 길이` | 긴 변이 지정한 픽셀 수보다 클 때만 줄인다. `--scale`과 동시에 쓸 수 없다. |
| `--normalize-light` | 흰 종이에 드리운 완만한 그림자를 줄인다. 색지나 진한 도형이 많은 영역에서는 밝기가 달라질 수 있다. |
| `--denoise` | 3×3 중앙값 필터 결과를 원본에 30% 섞는다. 작은 점과 얇은 획이 옅어질 수 있다. |
| `--contrast 배수`, `--sharpness 배수` | 각각 대비와 선명도를 조정한다. 기본값은 모두 1이다. |

처리 순서는 [EXIF 보정](https://pillow.readthedocs.io/en/stable/reference/ImageOps.html#PIL.ImageOps.exif_transpose), ROI, 회색조, [원근 보정](https://pillow.readthedocs.io/en/stable/reference/ImageTransform.html#PIL.ImageTransform.PerspectiveTransform), 회전, 조명 보정, 노이즈 제거, 크기 변경, 대비, 선명도 순이다. [회전과 원근 보정에는 BICUBIC, 크기 변경에는 LANCZOS](https://pillow.readthedocs.io/en/stable/reference/Image.html)를 사용한다.

원근 보정으로 행이 수평이 됐다면 추가 회전은 생략한다. 여러 번 보간하거나 축소하면 작은 지수와 소수점이 흐려질 수 있다. 촬영본의 축소 여부는 같은 문제의 기준본과 축소본에서 지수, 분수선, 근호, 적분 구간, 조건 번호와 읽기 순서를 대조한 뒤 결정한다.

## 검증 범위와 다음 단계

- Windows x64, Python 3.12.16, Pillow 13.0.0에서 `python -m unittest discover -v`로 합성 이미지 테스트를 실행했다. 실제 문제지의 OCR 정확도와 DietPi 성능은 측정하지 않았다.
- 과도한 메모리 할당을 막기 위해 입력과 중간·출력 이미지에 한 변 16,384픽셀, 전체 2,400만 픽셀 제한을 뒀다. `config.py`에서 조정할 수 있다. 이 값은 장치에서 측정한 한계치가 아니다.
- [PaddleOCR-VL 설치 안내](https://www.paddleocr.ai/latest/en/version3.x/pipeline_usage/PaddleOCR-VL.html)는 수동 설치 검증 범위로 Python 3.9~3.13을 제시한다. 안내의 PaddleOCR 3.8 계열에서 PaddlePaddle 엔진을 쓰려면 3.2.1 이상이 필요하다. [PaddlePaddle 3.2.1의 ARM64 휠](https://pypi.org/project/paddlepaddle/3.2.1/#files)은 있지만 DietPi ARM64 CPU에서 전체 파이프라인이 동작하는지는 확인해야 한다.
- [Ollama Linux ARM64 배포본](https://docs.ollama.com/linux)이 있다. 후보 모델 [gemma4:e4b-it-q4_K_M](https://ollama.com/library/gemma4:e4b-it-q4_K_M)의 배포 용량은 6.6GB다. 실제 메모리 요구량은 대상 장치에서 모델 로딩 성공 여부, 최대 RAM과 스왑 사용량, 추론 시간과 함께 측정해야 한다.
- GUI에서 전송하면 `pipeline.py`가 `ocr.py`의 종료를 기다린 뒤 전용 Ollama 서버와 `solver.py`를 시작한다. 모델 실행과 기기 동작의 검증 범위는 [카메라 안내](CAMERA.md)에 적었다.
