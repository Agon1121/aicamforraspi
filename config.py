"""이미지 전처리 기본값. 필터와 해상도 변경은 선택한 경우에만 적용한다."""

from dataclasses import dataclass
from pathlib import Path


OUTPUT_DIR = Path("output")
# 2592×1944의 가로·세로 2배 확대까지 허용하고 과도한 메모리 할당은 차단한다.
MAX_PIXELS = 24_000_000
MAX_SIDE = 16_384

Point = tuple[int, int]
Corners = tuple[Point, Point, Point, Point]


@dataclass(frozen=True, slots=True)
class PreprocessOptions:
    roi: tuple[int, int, int, int] | None = None
    corners: Corners | None = None
    rotate: float = 0.0
    grayscale: bool = False
    scale: float = 1.0
    max_side: int | None = None
    normalize_light: bool = False
    denoise: bool = False
    contrast: float = 1.0
    sharpness: float = 1.0
