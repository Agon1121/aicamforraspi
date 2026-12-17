"""GUI와 GPIO에서 공통으로 쓰는 촬영 및 전송 상태."""
from concurrent.futures import ThreadPoolExecutor
from queue import Empty, SimpleQueue
from threading import Event
import time

from hardware import Feedback
from pipeline import Session, process


class Station:
    def __init__(self, camera, *, demo=False, processor=process, **options):
        self.camera = camera
        self.files = camera is None
        self.demo = demo
        self.process = processor
        self.options = options
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.messages = SimpleQueue()
        self.future = None
        self.stop = Event()
        self.target = None
        self.new_session()

    def new_session(self):
        self.session = Session()
        self.stop.clear()
        self.feedback = Feedback()
        self.state = "preview"
        self.started = self.elapsed = None
        self.status = "카메라 준비 중"
        self.text = ""
        self.preview = None
        self.next_frame = 0

    def reset(self, target="preview"):
        if self.state == "cleaning":
            if target == "quit":
                self.target = target
            return
        self.target = target
        self.state = "cleaning"
        self.status = "파일 정리 중"
        self.preview = None
        self.text = ""
        self.stop.set()

    def action(self, key, physical_power=False):
        if self.state == "cleaning":
            return
        if self.state == "off":
            if key == "power":
                self.new_session()
            return
        if key in ("power", "restart"):
            if physical_power:
                self.reset("poweroff" if key == "power" else "reboot")
            else:
                self.reset("off" if key == "power" else "preview")
        elif key == "capture" and not self.files and self.state == "preview" and self.preview is not None:
            self.feedback.shutter(time.monotonic())
            self.state = "capturing"
        elif key == "send":
            if self.state == "preview" and self.session.shots:
                self.started = time.monotonic()
                self.state = "processing"
                self.status = "전송 준비 중"
                self.preview = None
            elif self.state in ("processing", "result", "error"):
                self.reset()

    def _batch(self):
        if self.camera:
            self.camera.close()
        return self.process(self.session, self.stop, self.messages.put, demo=self.demo, **self.options)

    def _clear(self):
        try:
            if self.camera:
                self.camera.close()
        finally:
            self.session.clear()

    def _finished(self, now):
        job, self.future = self.future, None
        if self.state == "cleaning" and self.kind != "cleaning":
            # 취소한 작업의 응답으로 새 화면을 덮지 않는다.
            return
        try:
            result = job.result()
            if self.kind == "preview":
                if self.state in ("preview", "capturing"):
                    self.preview = result
                    self.next_frame = now + (1 if self.demo else 0.045)
            elif self.kind == "capturing":
                self.state = "preview"
            elif self.kind == "processing":
                self.elapsed = now - self.started
                self.state = "result"
                self.text = result
            elif self.kind == "cleaning":
                if self.target == "preview":
                    self.new_session()
                else:
                    self.state = self.target
                    self.feedback = Feedback()
        except Exception as exc:
            if self.kind == "processing":
                self.elapsed = now - self.started
            if self.kind == "capturing":
                self.feedback.failed(now)
            self.feedback.error = True
            self.state = "error"
            self.preview = None
            self.text = "오류가 발생했습니다\n\n" + str(exc)[:500]

    def tick(self):
        now = time.monotonic()
        while True:
            try:
                message = self.messages.get_nowait()
            except Empty:
                break
            if self.state == "processing":
                self.status = message
        if self.future is not None and self.future.done():
            self._finished(now)
        if self.future is not None:
            return
        self.kind = self.state
        if self.state == "preview" and not self.files and now >= self.next_frame:
            self.future = self.pool.submit(self.camera.preview)
        elif self.state == "capturing":
            self.future = self.pool.submit(self.session.capture, self.camera)
        elif self.state == "processing":
            self.future = self.pool.submit(self._batch)
        elif self.state == "cleaning":
            self.future = self.pool.submit(self._clear)

    def close(self):
        self.stop.set()
        self.pool.shutdown(wait=True)
        self._clear()
