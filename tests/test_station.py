from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest.mock import patch

from PIL import Image

from hardware import Buttons, Feedback
from pipeline import Session, Cancelled, child, process
from station import Station


class Camera:
    def __init__(self):
        self.closed = False
        self.count = 0

    def preview(self):
        self.closed = False
        return Image.new("RGB", (64, 48), "white")

    def capture(self, path):
        self.count += 1
        Image.new("RGB", (64,48), (self.count*40,0,0)).save(path)

    def close(self):
        self.closed = True


class Controls(unittest.TestCase):
    def test_power_boundary_and_no_double_trigger(self):
        for duration, expected in [(2.99, "restart"),(3, "power"),(4, "power")]:
            b = Buttons()
            events = []
            for t,v in [(0,0),(.06,0),(1,1),(1.06,1),(1+duration,1),
                        (1+duration,0),(1.1+duration,0)]:
                events += list(b.poll((v,0,0),t))
            self.assertEqual(events, [expected])

    def test_key_down_at_start_and_bounce(self):
        b = Buttons()
        events = []
        for t,v in [(0,1), (4,1), (5,0), (5.1,0), (6,1), (6.015,0), (6.03,1), (6.1,1), (7,1)]:
            events += list(b.poll((0,v,v), t))
        self.assertEqual(events, ["capture","send"])

    def test_led_and_piezo(self):
        f = Feedback()
        f.shutter(1)
        self.assertEqual(f.signals(1.1), (True,True,True))
        self.assertEqual(f.signals(3.99), (True,False,True))
        self.assertEqual(f.signals(4), (True,False,False))
        f.failed(4)
        self.assertNotEqual(f.signals(4)[0],f.signals(4.3)[0])
        self.assertNotEqual(f.signals(4)[1],f.signals(4.15)[1])


class Flow(unittest.TestCase):
    def start(self, **options):
        self.s = Station(Camera(), **options)
        self.addCleanup(self.s.close)
        self.wait("preview")

    def wait(self,state):
        deadline = time.monotonic()+5
        while time.monotonic()<deadline:
            self.s.tick()
            if self.s.state == state and (state!="preview" or self.s.preview is not None):
                return
            time.sleep(.005)
        self.fail(f"{self.s.state} {self.s.text}")

    def test_batch_order_and_clean_return(self):
        self.start()
        self.s.action("send")
        self.assertEqual(self.s.state,"preview")
        for _ in range(2):
            self.s.action("capture")
            self.s.action("send")
            self.wait("preview")
        folder = self.s.session.folder
        calls = []
        def recognize(script, path, models, stop):
            self.assertTrue(self.s.camera.closed)
            calls.append(script)
            for file in sorted(path.glob("page-*.png")):
                with Image.open(file) as image:
                    calls.append(round(image.getpixel((0,0))[0]/40))
                file.with_suffix(".md").write_text(file.name)
        def solve(path,stop):
            calls.append("solver")
            (path/"answer.md").write_text("두 문항",encoding="utf-8")
        with patch("pipeline.run_worker",recognize), patch("pipeline.infer",solve):
            self.s.action("send")
            self.wait("result")
        self.assertEqual(calls,["ocr.py",1,2,"solver"])
        self.assertEqual(self.s.text,"두 문항")
        self.assertEqual(len(list(folder.glob("*.md"))),3)
        self.s.action("send")
        self.wait("preview")
        self.assertFalse(folder.exists())
        self.assertEqual(self.s.text,"")
        self.assertFalse(self.s.session.shots)

    def test_cancel_waits_for_worker(self):
        started = threading.Event()
        def run(session,stop,report,**kw):
            started.set()
            if not stop.wait(3):
                raise TimeoutError
            (session.folder/"late.md").write_text("late")
            return "discard"
        self.start(processor=run)
        self.s.action("capture")
        self.wait("preview")
        folder = self.s.session.folder
        self.s.action("send")
        self.s.tick()
        self.assertTrue(started.wait(2))
        self.s.action("send")
        self.wait("preview")
        self.assertFalse(folder.exists())
        self.assertFalse(self.s.text)

    def test_failed_shot(self):
        self.start()
        self.s.camera.capture = lambda file: file.write_bytes(b"bad")
        self.s.action("capture")
        self.wait("error")
        self.assertTrue(self.s.feedback.error)
        self.assertGreater(self.s.feedback.fail_until,time.monotonic())
        self.assertFalse(self.s.session.shots)
        self.assertFalse(list(self.s.session.folder.iterdir()))

    def test_standby_and_restart(self):
        self.start()
        self.s.action("capture")
        self.wait("preview")
        folder = self.s.session.folder
        self.s.action("restart")
        self.wait("preview")
        self.assertFalse(folder.exists())
        self.s.action("power")
        self.wait("off")
        self.s.action("restart")
        self.assertEqual(self.s.state,"off")
        self.s.action("power")
        self.wait("preview")

    def test_no_solver_on_failed_ocr(self):
        with TemporaryDirectory() as external:
            original = Path(external)/"original.md"
            original.write_text("keep")
            session = Session()
            self.addCleanup(session.clear)
            session.capture(Camera())
            with patch("pipeline.infer") as infer, self.assertRaisesRegex(RuntimeError,"ocr.py"):
                process(session,threading.Event(),lambda msg:None,models=Path(external))
            infer.assert_not_called()
            session.clear()
            self.assertEqual(original.read_text(),"keep")

    def test_owned_child_terminated_on_cancel(self):
        with TemporaryDirectory() as folder:
            with self.assertRaises(Cancelled):
                with child([sys.executable,"-c","import time; time.sleep(10)"], Path(folder)) as proc:
                    raise Cancelled()
            self.assertIsNotNone(proc.poll())
