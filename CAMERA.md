# CAMERA ][ 문제 카메라

## 속도와 RAM 측정

전송 후에는 현재 단계의 경과 시간과 관측 최대 메모리가 나타난다. 결과나 오류 화면 상단에는 전처리, OCR, SymPy, LLM별 측정값이 나온다. OCR 아래의 준비 시간은 라이브러리와 모델을 불러오는 시간이며 인식 시간에는 PNG 읽기와 결과 저장이 포함된다. OCR 전체에는 프로세스 시작과 종료까지 포함하므로 두 수치의 합보다 조금 길다. 오른쪽 TIME은 전체 경과 시간이다.

RAM은 앱 본체와 자식 프로세스의 RSS 합계를 단계 시작과 종료 시점 및 약 0.1초마다 측정한 최댓값이다. 단위는 MiB다. 공유 메모리가 중복 집계되거나 짧은 피크가 빠질 수 있다. GPU 전용 메모리와 스왑은 포함하지 않는다. 시연 모드는 실제 모델의 사용량을 나타내지 않는다.

## OCR 설정

사진의 원래 해상도와 문서 배치 분석을 유지한다. 한 번 전송한 묶음에서 바이트가 동일한 파일은 전처리를 한 번만 하고 결과 PNG가 동일한 페이지는 OCR을 한 번만 수행한다. 인식 결과는 모든 페이지에 순서대로 복원한다. 세션 간에 사진이나 OCR 결과를 캐시하지 않는다.

- `CAMERA_OCR_THREADS`는 CPU 스레드 수다. 기본값은 논리 CPU 수와 8 중 작은 값이다.
- `CAMERA_OCR_MIN_PIXELS`는 인식용 작은 영역을 확대할 때 사용하는 최소 픽셀 수다. 기본값은 50176이다. 작은 기호가 누락된다면 기존 값 112896으로 비교한다. 영역의 최대 픽셀 수는 변경하지 않았다.
- `CAMERA_OCR_FAST_INIT=0`으로 기본 난수 초기화 생략을 해제한다. 빠른 초기화는 로컬 완전한 가중치를 읽기 직전의 임시 파라미터에만 적용한다. 저장된 모델은 수정하지 않는다.

## 문항 처리

국어는 지문과 선지 근거를 요구하고 수학은 정의역과 조건을 확인한다. 두 유형이 섞이면 각 문항에 맞춰 풀도록 요청한다. 유형은 OCR 결과의 키워드와 수식 기호로 추정한다. 국어와 일반 문항은 SymPy를 생략한다.

생성 한도는 사진 한 장에 800토큰, 사진 한 장 추가마다 300토큰씩 최대 1600토큰이다. 생성 중 긴 구절이 반복되면 중단한다. 길이 초과, 불완전한 응답, 특정 조건 변경 표현, 검산과의 불일치에는 풀이 실패를 표시한다. 이 규칙은 모든 수학적 모순을 판정하지 못한다.

SymPy는 기존 다항식 검산 외에 다음 형식의 일부를 계산한다. 예시는 Markdown 수식 안에서 사용할 수 있다.

- 미분과 매개변수 함수   `f(x)=x^3+ax`, `f'(2)`, `\frac{d}{dx}(x^3+ax)`
- 적분   `\int_0^1 x^2 dx`, `\int x^2 dx`
- 극한   `\lim_{x\to 0}\frac{\sin(x)}{x}`
- 절댓값과 매개변수   `|x-2|=3`, `ax+b=0`, `x^2+ax+b=0`

계산 변수는 x이며, 단순한 함수 정의·정수 적분 구간·일부 유한 절댓값 합을 지원한다. 부분식의 계산은 원래 문항 전체를 증명하지 않는다. 조건이 복잡한 문항은 원문을 함께 확인한다.

## 처리 시간과 방정식 검산

오른쪽 TIME은 전송부터 전처리, OCR, SymPy 검산, 풀이와 전용 서버 종료를 거쳐 결과가 준비될 때까지 걸린 초를 나타낸다. 처음으로 돌아가면 초기화한다. 촬영과 파일 선택 시간은 제외한다.

설치된 가상환경에서 `python -m pip install -r requirements.txt`로 SymPy와 psutil을 준비한다. 시연에서도 예시 OCR을 바탕으로 실제 검산을 실행한다. 입력 사진의 색은 그대로 유지한다.

- 독립된 식이나 Markdown 수식에서 유리계수 한 문자 다항방정식을 4차까지 실수 범위로 계산한다. 사칙연산, 괄호, 정수 지수, 숫자 분모인 간단한 LaTeX 분수를 지원한다.
- 해를 양변에 대입해 검산하고 결과를 풀이 모델에 전달한다. 이차식에 실근이 두 개면 중복도를 포함해 근의 합도 표시한다. OCR 원문은 유지한다.
- 방정식 하나에 유리수 해가 있고 모델이 ‘정답: x = 2, 3’처럼 명시한 경우 전체 실근 집합과 비교한다. 불일치는 추가 조건 때문일 수 있다. ‘두 근의 합을 구하시오’ 유형은 숫자로 제시한 정답을 계산된 합과 비교한다. 대입 일치는 OCR의 정확성이나 해설 전체를 보증하지 않는다.
- 연립방정식, 변수 분모, 부등식 등은 자동 검산 범위 밖이다. 식이 인식되지 않으면 일반 풀이만 진행한다. 한 묶음에 최대 12개, 총 25초로 검산을 제한한다. 임시 계산 결과는 복귀 시 삭제한다.


## Windows에서 저장된 문제 사진 풀기

`windows-test.cmd`를 더블클릭하거나 `python main.py gui --files`를 실행한다. 파일 추가로 사진을 여러 장 선택한 뒤 목록을 눌러 미리보기를 확인한다. 위로·아래로 순서를 정하고 전송한다. 목록에서 빼기와 처음으로는 원본 파일을 삭제하지 않는다.

이 모드는 실제 전처리, PaddleOCR-VL, Ollama를 실행한다. 아래 오프라인 추론 준비 항목의 모델과 패키지가 필요하다. Python 3.12 환경에 Pillow 외에 CPU용 PaddlePaddle과 PaddleOCR을 설치한다. 이미 별도 OCR 환경이 있으면 환경 변수 `CAMERA_OCR_PYTHON`을 그 환경의 python.exe 경로로 지정한다. Ollama 명령이 PATH에 있어야 하며 `ollama pull gemma4:e4b-it-q4_K_M`으로 모델을 미리 받는다. 모델을 찾지 못해도 시연 답으로 대체하지 않는다.

## 먼저 화면 확인하기

Windows에서는 `demo.cmd`를 더블클릭한다. Python 3.12와 Tk, Pillow가 필요하다. 실행기는 로컬 가상환경을 우선 사용하며 Pillow가 없으면 이 PC의 Codex 런타임에 있는 패키지를 찾는다. 다른 환경에서는 다음 명령을 사용한다.

```sh
python main.py gui --demo
```

시연 모드는 예제 한 장을 반복해 촬영한다. 파일 생성, 전처리, 화면 전환과 삭제를 실행한다. 글자 인식과 정답은 미리 준비한 예시다. 카메라나 GPIO를 열지 않으며 모델도 내려받지 않는다.

1. 촬영을 두 번 눌러 화면의 장수가 2장으로 바뀌는지 확인한다.
2. 전송을 누르면 카메라 미리보기가 멈추고 처리 단계가 나타난다. 처리 중에 다시 누르면 취소한다.
3. 결과는 드래그하거나 스크롤해서 읽는다. 처음으로를 누르면 모든 임시 파일을 지운 뒤 카메라로 돌아간다.

스페이스 키는 촬영, Enter는 전송 또는 복귀, Esc는 정리 후 앱 종료다. 화면 전원 아이콘은 짧게 누르면 촬영 세션을 재시작하고 3초간 누르면 앱 대기와 복귀를 전환한다. **재시작하면 이전 촬영본을 지운다.**

## Pi 4B에 설치하기

64비트 DietPi의 그래픽 세션에서 실행한다. 화면 크기는 800×480 기준이며 전체 화면에서 비율을 유지한다. 터미널 전용 설정이면 먼저 데스크톱이나 X 세션이 필요하다.

카메라는 CSI 연결 5MP 모듈, 미리보기는 640×480, 촬영은 2592×1944 JPEG 품질 95로 설정했다. [Picamera2 매뉴얼](https://datasheets.raspberrypi.com/camera/picamera2-manual.pdf)의 모드 전환 촬영 API를 사용한다. 실제 센서가 이 크기를 지원하는지 확인한다.

아래 명령은 해당 패키지를 제공하는 저장소가 설정된 장치에서 사용한다. 온라인으로 설치 파일과 모델을 미리 준비한다. DietPi 배포판에 따라 카메라 패키지 제공 여부가 다르므로 먼저 확인한다.

```sh
apt-cache policy python3-picamera2 python3-gpiozero python3-pil.imagetk
sudo apt install python3-venv python3-tk python3-picamera2 python3-gpiozero fonts-noto-cjk
python3 -m venv --system-site-packages .venv
. .venv/bin/activate
python -m pip install --no-cache-dir -r requirements.txt
python -c "import tkinter, PIL.ImageTk, picamera2, gpiozero"
python main.py gui --demo --fullscreen
```

이미 격리형 가상환경을 만들었다면 시스템의 카메라 패키지가 보이는지 확인한다. 카메라를 연결한 뒤 `python main.py gui --fullscreen`으로 미리보기와 촬영을 먼저 확인한다. 촬영만 확인할 때는 모델이 필요 없다.

## 배선 제안

첨부 그림은 스위치, LED, 피에조의 위치를 보여 준다. 배선과 극성은 그림만으로 확인할 수 없다. 아래 표는 코드에 사용한 제안값이다. 빵판의 열 번호와 Pi 물리 핀 번호는 별개다. 전원을 분리하고 배선한다.

| 왼쪽부터 | BCM | 물리 핀 | 연결 및 동작 |
|---|---:|---:|---|
| 전원 스위치 | 17 | 11 | 내부 풀업, 누르면 GND와 연결 |
| 촬영 스위치 | 27 | 13 | 내부 풀업, 누를 때 한 장 |
| 전송 스위치 | 22 | 15 | 내부 풀업, 처리 중 취소 또는 결과에서 복귀 |
| 빨간 LED | 23 | 16 | 직렬 저항을 거쳐 양극, 음극은 GND. 작동 시 켜지고 오류 시 점멸 |
| 초록 LED | 24 | 18 | 별도 직렬 저항을 거쳐 양극, 음극은 GND. 촬영 중 켜지고 실패 시 3초 점멸 |
| 수동 피에조 | 18 | 12 | 220Hz PWM 신호. 촬영을 시작할 때 3초간 울리며 연속 촬영 시 마지막 촬영 기준으로 연장 |
| 공통 접지 | GND | 6 | 접지 레일과 스위치의 반대쪽 단자 연결 |

[Pi GPIO 전기 사양](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#gpio)과 부품의 허용 전류를 확인한다. GPIO 입력은 3.3V 기준이다. LED별 전류 제한 저항을 사용하고 피에조의 부하가 GPIO 허용 범위를 넘으면 구동 회로를 사용한다. [버튼 입력](https://gpiozero.readthedocs.io/en/stable/api_input.html)과 [LED 및 PWM 출력](https://gpiozero.readthedocs.io/en/stable/api_output.html)은 GPIO Zero를 쓴다.

```sh
# 카메라와 GPIO 사용. 전원 버튼은 앱만 제어한다.
python main.py gui --fullscreen --gpio

# 물리 버튼으로 짧게 눌러 OS 재시작, 3초 이상 눌러 정상 종료
python main.py gui --fullscreen --gpio --system-power
```

OS 전원 제어는 해당 사용자가 systemctl로 재시작과 종료를 수행할 권한이 있어야 한다. 화면 아이콘은 OS를 종료하지 않는다. OS가 종료된 뒤 BCM17은 부팅을 시작하지 못한다. [Pi 4 부트로더의 WAKE_ON_GPIO](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#WAKE_ON_GPIO)와 I²C 사용 여부를 확인한 경우에만 전원 스위치를 BCM3 물리 핀 5로 옮기고 `--power-pin 3`을 지정할 수 있다. 이 경우 전원 공급이 유지된 정지 상태에서 누르는 즉시 깨울 수 있다. 정확한 3초 부팅 조건에는 별도의 전원 제어 회로가 필요하다. OS 부팅 시 자동 실행은 설정하지 않았다.

## 오프라인 추론 준비

실제 전송 전 [PaddleOCR-VL 공식 설치 안내](https://www.paddleocr.ai/latest/en/version3.x/pipeline_usage/PaddleOCR-VL.html)를 기준으로 CPU용 PaddlePaddle과 `paddleocr[doc-parser]>=3.8.0,<3.9.0`을 준비한다. 공식 수동 설치 예시는 x64 CPU 기준이므로 Pi ARM64에서 설치와 추론을 따로 검증해야 한다. 다른 환경에 설치했다면 `CAMERA_OCR_PYTHON`에 그 Python 실행 파일의 절대 경로를 지정한다.

기본 모델 폴더는 다음과 같다. `--models /경로/모델폴더`로 상위 폴더를 바꿀 수 있다.

```text
~/.paddlex/official_models/
├── PP-DocLayoutV4/
└── PaddleOCR-VL-1.8/
```

[Ollama ARM64](https://docs.ollama.com/linux)와 [gemma4:e4b-it-q4_K_M](https://ollama.com/library/gemma4:e4b-it-q4_K_M)을 미리 준비한다. GUI 실행 사용자에게 모델 저장소 읽기 권한이 있어야 한다. 시스템 서비스 계정이 받은 모델은 `OLLAMA_MODELS`에 실제 모델 저장소를 지정해야 할 수 있다. 이 앱은 모델을 자동으로 내려받거나 다른 모델로 대체하지 않는다.

전송하면 카메라를 닫고 촬영 순서대로 전처리한다. OCR 프로세스 한 개가 한 장씩 읽어 원문을 `page-000001.md` 형태로 저장한다. OCR 종료 후에만 별도 루프백 포트에서 Ollama를 실행하고 전체 묶음을 한 번에 질의한다. 풀이 결과는 `answer.md`에 쓴다. 응답 직후 [keep_alive=0](https://docs.ollama.com/faq#how-do-i-keep-a-model-loaded-in-memory-or-make-it-unload-immediately)으로 모델을 해제하고 전용 서버를 종료한다. 기존 Ollama 서비스와 다른 앱은 종료하지 않는다.

촬영본과 결과는 임시 폴더 하나에만 저장한다. 복귀·취소·재시작·정상 종료 시 이 폴더를 지운다. `input/`과 `output/`에 따로 보관한 파일은 유지한다. 도형 이미지 자체는 풀이 모델에 전달하지 않으며 수식은 텍스트로 표시한다. 긴 입력은 4096 토큰 문맥을 넘을 수 있으므로 실제 문제로 누락 여부를 확인해야 한다.

## 검증 범위

```sh
python -m unittest discover -v
RUN_GUI_TESTS=1 python -m unittest discover -v
```

두 번째 명령은 디스플레이가 필요하다. Windows에서 Tk 시연 화면과 임시 파일 정리, 취소, 버튼 및 LED 신호 계산, 모의 OCR과 Ollama 요청을 검사했다. Pi 실기, 실제 GPIO, 시스템 종료, ARM64에서의 모델 로딩과 정확도는 검증하지 않았다. [추가 검토 사항](review.diff)에 전원 회로와 메모리 관련 제약을 정리했다.
