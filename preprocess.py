"""Pillow 기반 단일 이미지 전처리 및 디지털 문제 비교용 PNG 생성."""

import math
from contextlib import ExitStack
from pathlib import Path

from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageOps

from config import MAX_PIXELS, MAX_SIDE, Corners, PreprocessOptions


def _check_size(width: int, height: int) -> None:
    if min(width, height) < 1:
        raise ValueError("가로와 세로는 각각 1픽셀 이상이어야 합니다.")
    if max(width, height) > MAX_SIDE or width * height > MAX_PIXELS:
        raise ValueError(
            f"이미지 크기 제한을 초과합니다. 한 변 {MAX_SIDE:,}픽셀, 전체 {MAX_PIXELS:,}픽셀까지 허용합니다."
        )


def _read(source: Path, roi: tuple[int, int, int, int] | None = None) -> Image.Image:
    with Image.open(source) as image:
        _check_size(*image.size)
        # in_place=True는 픽셀을 미리 읽으므로 파일을 닫아도 사용할 수 있다.
        ImageOps.exif_transpose(image, in_place=True)
        if roi is not None:
            left, top, right, bottom = roi
            if not (0 <= left < right <= image.width and 0 <= top < bottom <= image.height):
                raise ValueError(f"ROI가 비어 있거나 이미지 {image.width}×{image.height} 범위를 벗어납니다.")
            image = image.crop(roi)

        if image.has_transparency_data:
            rgba = image.convert("RGBA")
            image = Image.new("RGB", rgba.size, "white")
            image.paste(rgba, mask=rgba.getchannel("A"))
        elif image.mode.startswith("I;16"):
            image = image.convert("I").point(lambda p: p / 257).convert("L")
        elif image.mode == "1":
            image = image.convert("L")
        elif image.mode not in ("RGB", "L"):
            image = image.convert("RGB")
        image.info.clear()  # 촬영 위치, 방향 등 원본 메타데이터는 출력에 복사하지 않는다.
        return image


def _rectify(image: Image.Image, corners: Corners) -> Image.Image:
    """좌상, 우상, 우하, 좌하 경계 좌표로 지정한 문서를 직사각형으로 펼친다."""
    if len(corners) != 4 or any(
        not (0 <= x <= image.width and 0 <= y <= image.height) for x, y in corners
    ):
        raise ValueError("이미지 범위 안의 꼭짓점 네 개를 입력하세요.")
    for i in range(4):
        ax, ay = corners[i - 2]
        bx, by = corners[i - 1]
        cx, cy = corners[i]
        if (bx - ax) * (cy - by) <= (by - ay) * (cx - bx):
            raise ValueError("꼭짓점은 좌상, 우상, 우하, 좌하 순서로 볼록한 사각형을 이뤄야 합니다.")

    tl, tr, br, bl = corners
    width = round(max(math.dist(tl, tr), math.dist(bl, br)))
    height = round(max(math.dist(tl, bl), math.dist(tr, br)))
    _check_size(width, height)

    # Pillow는 출력 좌표를 입력 좌표로 보내는 역변환을 받는다.
    # 단위 정사각형의 네 모서리가 corners에 대응하도록 분모의 계수 g, h를 구한다.
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = corners
    dx1, dx2, dx3 = x1 - x2, x3 - x2, x0 - x1 + x2 - x3
    dy1, dy2, dy3 = y1 - y2, y3 - y2, y0 - y1 + y2 - y3
    det = dx1 * dy2 - dx2 * dy1  # 볼록성 검사로 0을 제외했다.
    g = (dx3 * dy2 - dx2 * dy3) / det
    h = (dx1 * dy3 - dx3 * dy1) / det
    coeffs = (
        (x1 * (1 + g) - x0) / width, (x3 * (1 + h) - x0) / height, x0,
        (y1 * (1 + g) - y0) / width, (y3 * (1 + h) - y0) / height, y0,
        g / width, h / height,
    )
    return image.transform(
        (width, height), Image.Transform.PERSPECTIVE, coeffs,
        resample=Image.Resampling.BICUBIC, fillcolor="white",
    )


def _rotate(image: Image.Image, angle: float) -> Image.Image:
    # expand=True로 늘어날 캔버스 크기를 할당 전에 확인한다.
    if angle % 90:
        radians = math.radians(angle % 360)
        c, s = abs(math.cos(radians)), abs(math.sin(radians))
        w, h = image.size
        _check_size(math.ceil(w * c + h * s) + 1, math.ceil(w * s + h * c) + 1)
    return image.rotate(angle, Image.Resampling.BICUBIC, expand=True, fillcolor="white")


def _scaled_size(image: Image.Image, scale: float) -> tuple[int, int]:
    if not math.isfinite(scale) or not 0 < scale <= MAX_SIDE / max(image.size):
        raise ValueError("배율은 양수이고 확대 후 크기가 한 변 제한 이내여야 합니다.")
    size = round(image.width * scale), round(image.height * scale)
    _check_size(*size)
    return size


def _normalize_light(image: Image.Image) -> Image.Image:
    """흰 종이를 가정하고 축소한 명도 영상으로 완만한 그림자를 완화한다."""
    small = max(1, image.width // 24), max(1, image.height // 24)
    background = image.resize(small, Image.Resampling.BOX).convert("L")
    background = background.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(1.5))
    # 밝은 영역은 그대로 두고 어두운 영역의 증폭은 1.5배로 제한한다.
    gain = [min(127, max(0, round(255 * (245 / max(v, 1) - 1)))) for v in range(256)]
    correction = background.point(gain).resize(image.size, Image.Resampling.BILINEAR)
    if image.mode == "RGB":
        correction = correction.convert("RGB")
    return ImageChops.add(image, ImageChops.multiply(image, correction))


def _process(source: Path, options: PreprocessOptions) -> Image.Image:
    if not math.isfinite(options.rotate):
        raise ValueError("회전 각도는 유한한 수여야 합니다.")
    if not math.isfinite(options.contrast) or options.contrast <= 0:
        raise ValueError("대비는 0보다 큰 유한한 수여야 합니다.")
    if not math.isfinite(options.sharpness) or options.sharpness < 0:
        raise ValueError("선명도는 0 이상의 유한한 수여야 합니다.")
    if options.max_side is not None and (options.max_side < 1 or options.scale != 1):
        raise ValueError("긴 변은 1 이상의 정수로 지정하고 배율과 함께 사용하지 마세요.")

    image = _read(source, options.roi)
    if options.grayscale and image.mode != "L":
        image = image.convert("L")
    if options.corners is not None:
        image = _rectify(image, options.corners)
    if options.rotate % 360:
        image = _rotate(image, options.rotate)

    scale = options.scale
    if options.max_side is not None and options.max_side < max(image.size):
        scale = options.max_side / max(image.size)
    size = _scaled_size(image, scale)
    if options.normalize_light:
        image = _normalize_light(image)
    if options.denoise:
        # 중앙값 필터만 쓰면 얇은 획이나 소수점이 사라질 수 있어 원본을 70% 유지한다.
        image = Image.blend(image, image.filter(ImageFilter.MedianFilter(3)), 0.3)
    if size != image.size:
        image = image.resize(size, Image.Resampling.LANCZOS)
    if options.contrast != 1:
        image = ImageEnhance.Contrast(image).enhance(options.contrast)
    if options.sharpness != 1:
        image = ImageEnhance.Sharpness(image).enhance(options.sharpness)
    return image


def _check_target(path: Path) -> None:
    if path.suffix.lower() != ".png":
        raise ValueError("출력 파일의 확장자는 .png여야 합니다.")
    if path.exists() or path.is_symlink():
        raise FileExistsError(f"이미 존재하는 경로입니다. 다른 출력 경로를 지정하세요. {path}")


def _save_png(image: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = path.open("xb")
    try:
        with stream:
            image.save(stream, format="PNG")
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def preprocess_image(
    source: str | Path,
    destination: str | Path,
    options: PreprocessOptions = PreprocessOptions(),
) -> Path:
    """설정에 따라 한 장을 처리해 새 PNG로 저장하고 그 경로를 반환한다."""
    target = Path(destination)
    _check_target(target)
    with _process(Path(source), options) as image:
        _save_png(image, target)
    return target


def compare_variants(source: str | Path, output_dir: str | Path) -> dict[str, Path]:
    """한 번 읽은 입력으로 네 가지 비교본을 만든다. 확대본은 한 번에 하나만 보유한다."""
    paths = {name: Path(output_dir) / f"{name}.png" for name in ("original", "gray", "x2", "gray_x2")}
    for path in paths.values():
        _check_target(path)
    image = _read(Path(source))
    size = _scaled_size(image, 2)
    # 저장 공간 부족 등으로 실패하면 이번 실행에서 생성한 파일만 제거한다.
    with ExitStack() as rollback:
        for normal, enlarged in (("original", "x2"), ("gray", "gray_x2")):
            if normal == "gray" and image.mode != "L":
                image = image.convert("L")
            _save_png(image, paths[normal])
            rollback.callback(paths[normal].unlink, missing_ok=True)
            _save_png(image.resize(size, Image.Resampling.LANCZOS), paths[enlarged])
            rollback.callback(paths[enlarged].unlink, missing_ok=True)
        rollback.pop_all()
    return paths
