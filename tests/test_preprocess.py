"""합성 이미지로 픽셀, 좌표, 출력 파일과 크기 제한을 검사한다."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageEnhance

from config import PreprocessOptions
from preprocess import compare_variants, preprocess_image


class PreprocessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "입력.png"
        self.target = self.root / "출력.png"

    def process(self, image, **kwargs):
        image.save(self.source)
        path = preprocess_image(self.source, self.target, PreprocessOptions(**kwargs))
        with Image.open(path) as result:
            return result.copy()

    def assert_pixels_equal(self, actual, expected):
        self.assertEqual(actual.mode, expected.mode)
        self.assertEqual(actual.size, expected.size)
        self.assertEqual(actual.tobytes(), expected.tobytes())

    def test_default_keeps_fine_marks_and_color(self):
        image = Image.new("RGB", (451, 361), "white")
        draw = ImageDraw.Draw(image)
        draw.line((30, 70, 145, 70), fill="black", width=1)
        draw.point((161, 99), fill="black")
        draw.line([(200, 90), (206, 102), (210, 61), (265, 61)], fill="navy")
        draw.rectangle((267, 54, 269, 57), fill="gray")
        self.assertEqual(self.process(image), image)

    def test_comparison_pixel_values_and_input_unchanged(self):
        image = Image.new("RGB", (451, 361), "white")
        ImageDraw.Draw(image).rectangle((25, 20, 70, 28), fill="red")
        image.save(self.source)
        before = self.source.read_bytes()
        paths = compare_variants(self.source, self.root / "결과")
        gray = image.convert("L")
        for key, expected in (("original", image), ("gray", gray)):
            with self.subTest(key=key), Image.open(paths[key]) as result:
                self.assert_pixels_equal(result, expected)
        for key, base in (("x2", image), ("gray_x2", gray)):
            with self.subTest(key=key), Image.open(paths[key]) as result:
                self.assert_pixels_equal(result, base.resize((902, 722), Image.Resampling.LANCZOS))
        self.assertEqual(self.source.read_bytes(), before)

    def test_exif_before_roi_and_no_embedded_exif(self):
        image = Image.new("L", (3, 2))
        image.putdata([1, 2, 3, 4, 5, 6])
        exif = Image.Exif()
        exif[274] = 6  # 시계 방향 90도
        exif[270] = "camera metadata"
        image.save(self.source, exif=exif)
        preprocess_image(self.source, self.target, PreprocessOptions(roi=(0, 1, 2, 3)))
        with Image.open(self.target) as result:
            self.assertEqual(result.size, (2, 2))
            self.assertEqual(result.tobytes(), bytes([5, 2, 6, 3]))
            self.assertFalse(result.getexif())

    def test_transparent_background_turns_white(self):
        image = Image.new("RGBA", (8, 6), (0, 0, 0, 0))
        image.putpixel((3, 2), (0, 0, 0, 255))
        result = self.process(image, grayscale=True)
        self.assertEqual(result.getpixel((0, 0)), 255)
        self.assertEqual(result.getpixel((3, 2)), 0)

    def test_16_bit_grayscale_uses_full_range(self):
        image = Image.new("I;16", (3, 1))
        for x, value in enumerate((0, 32896, 65535)):
            image.putpixel((x, 0), value)
        result = self.process(image)
        self.assertEqual(result.tobytes(), bytes([0, 128, 255]))

    def test_rotate_expands_on_white(self):
        result = self.process(Image.new("L", (80, 40), 0), rotate=-12.5)
        self.assertGreater(result.width, 80)
        self.assertGreater(result.height, 40)
        self.assertEqual(result.getpixel((0, 0)), 255)
        self.assertEqual(result.getpixel((result.width // 2, result.height // 2)), 0)

    def test_perspective_maps_diagonal_intersection_to_center(self):
        image = Image.new("RGB", (200, 200), "white")
        draw = ImageDraw.Draw(image)
        # 사다리꼴의 두 대각선은 (100, 84)에서 교차한다.
        draw.rectangle((96, 80, 104, 88), fill="black")
        draw.rectangle((38, 18, 46, 26), fill="red")
        draw.rectangle((184, 174, 192, 182), fill="blue")
        result = self.process(image, corners=((40, 20), (160, 20), (190, 180), (10, 180)))
        self.assertEqual(result.size, (180, 163))
        self.assertEqual(result.getpixel((90, 81)), (0, 0, 0))
        self.assertEqual(result.getpixel((2, 2)), (255, 0, 0))
        self.assertEqual(result.getpixel((178, 161)), (0, 0, 255))

    def test_roi_precedes_corners_and_full_rectangle_has_no_shift(self):
        image = Image.new("L", (48, 48), "white")
        image.putpixel((15, 17), 0)
        result = self.process(image, roi=(10, 10, 42, 42), corners=((0, 0), (32, 0), (32, 32), (0, 32)))
        self.assertEqual(result, image.crop((10, 10, 42, 42)))

    def test_max_side_shrinks_only(self):
        image = Image.new("RGB", (320, 240), "red")
        self.assertEqual(self.process(image, max_side=200).size, (200, 150))
        other = self.root / "또다른결과.png"
        preprocess_image(self.source, other, PreprocessOptions(max_side=400))
        with Image.open(other) as result:
            self.assert_pixels_equal(result, image)

    def test_uneven_light_and_black_ink(self):
        image = Image.new("L", (960, 240), 245)
        image.paste(165, (0, 0, 480, 240))
        image.putpixel((100, 110), 0)
        result = self.process(image, normalize_light=True)
        self.assertGreater(result.getpixel((100, 100)), 220)
        self.assertEqual(result.getpixel((100, 110)), 0)
        self.assertEqual(result.getpixel((840, 90)), 245)

    def test_denoise_retains_a_dark_dot(self):
        image = Image.new("L", (32, 32), "white")
        image.putpixel((15, 15), 0)
        result = self.process(image, denoise=True)
        self.assertTrue(0 < result.getpixel((15, 15)) < 128)

    def test_contrast_then_sharpness(self):
        image = Image.new("RGB", (40, 20), "lightgray")
        ImageDraw.Draw(image).line((5, 10, 35, 10), fill="gray")
        result = self.process(image, contrast=1.2, sharpness=1.25)
        contrasted = ImageEnhance.Contrast(image).enhance(1.2)
        self.assertEqual(result, ImageEnhance.Sharpness(contrasted).enhance(1.25))

    def test_invalid_options_create_no_file(self):
        Image.new("L", (100, 100)).save(self.source)
        for settings in (
            dict(roi=(0, 0, 0, 10)), dict(roi=(-1, 0, 50, 50)),
            dict(scale=0), dict(scale=float("nan")), dict(scale=1e308), dict(scale=50),
            dict(rotate=float("inf")), dict(contrast=-1), dict(contrast=0), dict(sharpness=float("nan")),
            dict(max_side=0), dict(max_side=50, scale=2),
            dict(corners=((0, 0), (100, 100), (100, 0), (0, 100))),
            dict(corners=((0, 0), (1, 0), (2, 0), (3, 0))),
            dict(corners=((0, 0), (101, 0), (100, 100), (0, 100))),
        ):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                preprocess_image(self.source, self.target, PreprocessOptions(**settings))
            self.assertFalse(self.target.exists())

    def test_existing_comparison_file_prevents_partial_run(self):
        Image.new("L", (5, 5)).save(self.source)
        previous = self.root / "gray_x2.png"
        previous.write_bytes(b"previous")
        with self.assertRaises(FileExistsError):
            compare_variants(self.source, self.root)
        self.assertEqual(previous.read_bytes(), b"previous")
        self.assertFalse((self.root / "original.png").exists())

    def test_failed_save_removes_only_new_comparison_files(self):
        Image.new("L", (5, 5)).save(self.source)
        previous = self.root / "previous.png"
        previous.write_bytes(b"previous")
        with patch.object(Image.Image, "save", side_effect=[None, OSError("disk full")]):
            with self.assertRaisesRegex(OSError, "disk full"):
                compare_variants(self.source, self.root)
        self.assertEqual(set(self.root.iterdir()), {previous, self.source})
        self.assertEqual(previous.read_bytes(), b"previous")
        self.assertEqual(len(compare_variants(self.source, self.root)), 4)
