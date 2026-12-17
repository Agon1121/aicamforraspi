"""촬영 세션 하나의 파일과 전용 자식 프로세스 수명 관리."""
from contextlib import contextmanager
import os
import hashlib
import shutil
from metrics import Profile
from subject import classify
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
from threading import Event
import time

from equations import compare_answer
from config import PreprocessOptions
from preprocess import preprocess_image

ROOT = Path(__file__).resolve().parent
MODELS = Path.home() / ".paddlex" / "official_models"
SAMPLE = "1. 이차방정식 x² − 5x + 6 = 0의 두 근의 합을 구하시오."
SAMPLE_ANSWER = "시연용 예시 · 실제 추론 없음\n\n1번 정답   5\n\nx² − 5x + 6을 인수분해하면\n(x − 2)(x − 3) = 0입니다.\n두 근은 2와 3이므로 합은 5입니다."


class Cancelled(Exception):
    pass


def check(stop: Event, delay=0):
    if stop.wait(delay):
        raise Cancelled()


class Session:
    """프로그램이 직접 만든 임시 폴더만 지운다. 외부 입력은 복사본으로 다룬다."""

    def __init__(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ai-camera-")
        self.folder = Path(self.temp.name)
        self.shots = []
        self.profile = Profile()

    def capture(self, camera):
        path = self.folder / f"shot-{len(self.shots)+1:06}.jpg"
        try:
            camera.capture(path)
            from PIL import Image
            with Image.open(path) as image:
                image.load()
        except Exception:
            path.unlink(missing_ok=True)
            raise
        self.shots.append(path)

    def clear(self):
        self.temp.cleanup()
        self.shots.clear()


@contextmanager
def child(command, folder, **env):
    """DietPi에서는 전용 프로세스 그룹 전체(모델 runner 포함)를 정리한다."""
    filename = "server.log" if command[0] == "ollama" else "worker.log"
    with (folder / filename).open("wb") as log:
        proc = subprocess.Popen(
            command, stdout=subprocess.DEVNULL, stderr=log, start_new_session=os.name == "posix",
            env={**os.environ, "PYTHONUTF8": "1", **env},
        )
        try:
            yield proc
        finally:
            if os.name == "posix":
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                    for _ in range(30):
                        proc.poll()
                        os.killpg(proc.pid, 0)
                        time.sleep(0.05)
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            elif proc.poll() is None:
                if os.name == "nt" and command[0] == "ollama":
                    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if proc.poll() is None:
                    proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def run_worker(name, folder, argument, stop):
    check(stop)
    python = os.environ.get("CAMERA_OCR_PYTHON", sys.executable) if name == "ocr.py" else sys.executable
    command = [python, str(ROOT / name), str(folder), str(argument)]
    with child(command, folder) as proc:
        while proc.poll() is None:
            check(stop, 0.08)
        if proc.returncode:
            with (folder / "worker.log").open("rb") as log:
                log.seek(max(0, log.seek(0, 2) - 2048))
                lines = log.read().decode("utf-8", errors="replace").strip().splitlines()
            detail = lines[-1][:240] if lines else f"종료 코드 {proc.returncode}"
            raise RuntimeError(f"{name} 실행 실패\n{detail}")


def infer(folder, stop):
    # 기본 11434 포트와 기존 Ollama 서비스는 건드리지 않는다.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        address = sock.getsockname()
    port = address[1]
    with child(["ollama", "serve"], folder, OLLAMA_HOST=f"127.0.0.1:{port}",
               OLLAMA_NO_CLOUD="1", OLLAMA_NUM_PARALLEL="1", OLLAMA_MAX_LOADED_MODELS="1") as server:
        for _ in range(200):
            check(stop, 0.1)
            if server.poll() is not None:
                raise RuntimeError("전용 Ollama 서버를 시작하지 못했습니다.")
            try:
                with socket.create_connection(address, timeout=0.1):
                    break
            except OSError:
                continue
        else:
            raise TimeoutError("Ollama 준비 시간이 초과됐습니다.")
        run_worker("solver.py", folder, port, stop)


def process(session, stop, report, *, demo=False, models=MODELS, options=PreprocessOptions()):
    folder = session.folder
    stats = session.profile
    with stats.stage("전처리"):
        # 입력 순서를 지키면서 같은 파일을 여러 번 넣었을 때 중복 작업을 피한다.
        seen = {}
        for n, shot in enumerate(session.shots, 1):
            check(stop)
            report(f"이미지 정리  {n} / {len(session.shots)}")
            out = folder / f"page-{n:06}.png"
            with shot.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").digest()
            if digest in seen:
                shutil.copyfile(seen[digest], out)
            else:
                preprocess_image(shot, out, options)
                seen[digest] = out
    check(stop)
    with stats.stage("OCR") as ocr_row:
        report("문제 읽는 중")
        if demo:
            check(stop, 1.2)
            for page in folder.glob("page-*.png"):
                page.with_suffix(".md").write_text(SAMPLE, encoding="utf-8")
        else:
            run_worker("ocr.py", folder, models, stop)
        detail = folder / "ocr-time.txt"
        if detail.exists():
            ocr_row.note = detail.read_text(encoding="utf-8")
        pages = sorted(folder.glob("page-*.md"))
        if len(pages) != len(session.shots):
            raise RuntimeError("인식하지 못한 사진이 있습니다.")
        text = "\n\n".join(p.read_text(encoding="utf-8") for p in pages)
        subject = classify(text)
    check(stop)
    math_file = folder / "math.txt"
    math_result = ""
    if subject in ("수학","혼합"):
        with stats.stage("SymPy"):
            report("SymPy 계산 중")
            deadline = time.monotonic() + 25
            with child([sys.executable, str(ROOT/"equations.py"), str(folder)], folder) as proc:
                while proc.poll() is None and time.monotonic() < deadline:
                    check(stop, 0.05)
                if proc.returncode == 0:
                    if math_file.exists():
                        math_result = math_file.read_text(encoding="utf-8")
                else:
                    math_result = "검산 시간 한도 초과" if proc.returncode is None else "SymPy 실행 실패"
            if proc.returncode != 0:
                math_file.write_text(math_result,encoding="utf-8")
                (folder/"roots.json").unlink(missing_ok=True)
    else:
        stats.skip("SymPy")
    check(stop)
    with stats.stage("LLM"):
        report(subject+" 풀이 중")
        if demo:
            check(stop, 1.4)
            (folder / "answer.md").write_text(SAMPLE_ANSWER, encoding="utf-8")
        else:
            infer(folder, stop)
        check(stop)
        answer = (folder / "answer.md").read_text(encoding="utf-8")
        if math_result:
            comparison = compare_answer(folder,answer)
            if "다릅니다" in comparison:
                answer = "풀이 실패 · 계산 결과와 답이 다릅니다. 원문 조건을 확인하세요."
            details = "\n".join(filter(None,[comparison, math_result]))
            return f"[SymPy 실수 범위 검산]\n{details}\n\n[풀이]\n{answer}"
        return answer
