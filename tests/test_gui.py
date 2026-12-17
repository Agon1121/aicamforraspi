"""디스플레이가 있는 환경에서 RUN_GUI_TESTS=1로 실행하는 Tk 시연 검사."""
import os
import time
import unittest


@unittest.skipUnless(os.environ.get("RUN_GUI_TESTS") == "1", "Tk 디스플레이 필요")
class DemoWindow(unittest.TestCase):
    def test_files(self):
        import tkinter as tk
        from gui import Window
        from station import Station
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from PIL import Image
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        root.attributes("-alpha",0)
        s = Station(None)
        self.addCleanup(s.close)
        w = Window(root,s)
        root.deiconify()
        root.update()
        w.tick()
        def wait(state):
            deadline = time.monotonic()+6
            while s.state != state and time.monotonic()<deadline:
                root.update()
                time.sleep(.01)
            self.assertEqual(s.state,state,s.text)
        with TemporaryDirectory() as tmp:
            files = [Path(tmp)/f"문제{i}.png" for i in (1,2)]
            for i,path in enumerate(files):
                Image.new("RGB",(100+i,60)).save(path)
            with patch("gui.filedialog.askopenfilenames",return_value=files):
                w.dispatch("capture")
            self.assertIsNotNone(w.photo_file)
            w.move(1)
            self.assertEqual(s.session.shots,files[::-1])
            folder = s.session.folder
            def worker(name,path,models,stop):
                with Image.open(path/"page-000001.png") as im:
                    self.assertEqual(im.width,101)
                for page in path.glob("page-*.png"):
                    page.with_suffix(".md").write_text("OCR")
            def solve(path,stop):
                (path/"answer.md").write_text("answer")
            with patch("pipeline.run_worker",worker),patch("pipeline.infer",solve):
                w.dispatch("send")
                wait("result")
            self.assertEqual(s.text,"answer")
            w.dispatch("send")
            wait("preview")
            self.assertFalse(folder.exists())
            self.assertIsNone(s.elapsed)
            self.assertTrue(all(f.exists() for f in files))

    def test_two_shots_result_cancel_and_off(self):
        import tkinter as tk
        from gui import Window
        from hardware import DemoCamera
        from station import Station

        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        root.attributes("-alpha",0)
        s = Station(DemoCamera(),demo=True)
        self.addCleanup(s.close)
        w = Window(root,s)
        root.deiconify()
        root.update()
        failures = []
        root.report_callback_exception = lambda *args: failures.append(args[1])
        w.tick()

        def wait_for(state):
            deadline = time.monotonic()+20
            while time.monotonic() < deadline:
                root.update()
                if failures:
                    raise failures[0]
                if s.state == state and (state!="preview" or s.preview is not None):
                    return
                time.sleep(.01)
            self.fail(f"{s.state} {s.text}")

        def press(y):
            for event in ("<ButtonPress-1>","<ButtonRelease-1>"):
                w.canvas.event_generate(event,x=660,y=y)

        wait_for("preview")
        folder = s.session.folder
        for i in range(2):
            press(336)
            wait_for("preview")
            self.assertEqual(len(s.session.shots),i+1)
        press(414)
        wait_for("result")
        self.assertIn("시연용 예시",w.body.get("1.0","end"))
        self.assertIn("대입 일치",s.text)
        panel = w.body.get("1.0","end")
        for label in ("전처리","OCR","SymPy","LLM","MiB"):
            self.assertIn(label,panel)
        for row in s.session.profile.rows:
            self.assertGreater(row.seconds,0)
            self.assertGreater(row.peak,0)
        self.assertGreater(s.elapsed,0)
        self.assertEqual(len(list(folder.glob("*.md"))),3)
        press(414)
        wait_for("preview")
        self.assertFalse(folder.exists())
        self.assertIsNone(s.elapsed)
        self.assertFalse(w.body.get("1.0","end").strip())
        press(336)
        wait_for("preview")
        press(414)
        wait_for("processing")
        root.update()
        press(414)
        wait_for("preview")
        self.assertEqual(len(s.session.shots),0)
        s.action("power")
        wait_for("off")
        s.action("power")
        wait_for("preview")
