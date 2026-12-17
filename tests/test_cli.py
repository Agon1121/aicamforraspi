"""임시 작업 폴더에서 실제 명령행을 실행하는 통합 테스트."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image


MAIN = Path(__file__).resolve().parents[1] / "main.py"


class CliTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "input").mkdir()

    def run_cli(self, *args, success=True):
        result = subprocess.run(
            [sys.executable, str(MAIN), *args],
            cwd=self.root, capture_output=True, timeout=30,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(result.stderr.strip())
            self.assertNotIn(b"Traceback", result.stderr)

    def check_png(self, path, size, mode):
        with Image.open(self.root / path) as image:
            image.load()
            self.assertEqual((image.format, image.size, image.mode), ("PNG", size, mode))

    def test_compare_digital_image(self):
        Image.new("RGB", (451, 361), "white").save(self.root / "input/문제.png")
        self.run_cli("compare", "input/문제.png")
        folder = Path("output/문제/compare")
        self.check_png(folder / "original.png", (451, 361), "RGB")
        self.check_png(folder / "gray.png", (451, 361), "L")
        self.check_png(folder / "x2.png", (902, 722), "RGB")
        self.check_png(folder / "gray_x2.png", (902, 722), "L")

    def test_preprocess_crop_before_scaling(self):
        Image.new("RGB", (120, 100), "blue").save(self.root / "사진.png")
        self.run_cli(
            "preprocess", "사진.png", "-o", "결과.png", "--grayscale",
            "--roi", "10", "10", "110", "90", "--scale", "0.5",
        )
        self.check_png("결과.png", (50, 40), "L")

    def test_default_preserves_camera_resolution(self):
        Image.new("RGB", (2592, 1944), "white").save(self.root / "input/사진.jpg")
        self.run_cli("preprocess", "input/사진.jpg")
        self.check_png("output/사진/processed.png", (2592, 1944), "RGB")

    def test_crop_rectify_and_limit_long_side(self):
        Image.new("RGB", (240, 200), "white").save(self.root / "기울임.jpg")
        self.run_cli(
            "preprocess", "기울임.jpg", "--roi", "20", "10", "220", "190",
            "--corners", "10", "10", "190", "10", "200", "160", "0", "160",
            "--normalize-light", "--grayscale", "--max-side", "100",
        )
        self.check_png("output/기울임/processed.png", (100, 75), "L")

    def test_rejects_out_of_bounds_roi(self):
        Image.new("RGB", (100, 80)).save(self.root / "사진.png")
        self.run_cli(
            "preprocess", "사진.png", "--roi", "0", "0", "101", "80", success=False,
        )

    def test_rejects_invalid_image(self):
        (self.root / "손상.png").write_bytes(b"not a PNG")
        self.run_cli("preprocess", "손상.png", success=False)

    def test_rejects_overwriting_source(self):
        source = self.root / "원본.png"
        Image.new("RGB", (32, 24), "red").save(source)
        before = source.read_bytes()
        self.run_cli("preprocess", "원본.png", "-o", "./원본.png", "--grayscale", success=False)
        self.assertEqual(source.read_bytes(), before)
