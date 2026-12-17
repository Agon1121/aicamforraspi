"""촬영 GUI와 이미지 전처리 명령행 도구."""

import argparse
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from config import OUTPUT_DIR, PreprocessOptions
from preprocess import compare_variants, preprocess_image


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="한국어 문제 이미지를 OCR용 PNG로 준비합니다.")
    commands = parser.add_subparsers(dest="command", required=True)
    gui = commands.add_parser("gui", help="문제 카메라 실행")
    gui.add_argument("--demo", action="store_true", help="카메라와 AI 없이 예시 문제로 시연")
    gui.add_argument("--files", action="store_true", help="저장된 사진을 선택해 실제 OCR과 풀이 실행")
    gui.add_argument("--gpio", action="store_true", help="Pi 버튼, LED, 수동 피에조 활성화")
    gui.add_argument("--power-pin", choices=(17, 3), default=17, type=int, help="전원 버튼의 BCM 번호")
    gui.add_argument("--system-power", action="store_true", help="물리 버튼에서 시스템 재시작 및 종료 허용")
    gui.add_argument("--fullscreen", action="store_true", help="전체 화면")
    gui.add_argument("--models", type=Path, default=Path.home()/".paddlex"/"official_models",
                     help="로컬 PaddleOCR-VL 모델 상위 폴더")
    compare = commands.add_parser("compare", help="디지털 이미지 비교본 4종 생성")
    compare.add_argument("source", type=Path, help="입력 이미지")
    compare.add_argument("-o", "--output", type=Path, help="결과를 저장할 폴더")

    process = commands.add_parser("preprocess", help="선택한 보정을 적용해 PNG 한 장 저장")
    process.add_argument("source", type=Path, help="입력 이미지")
    process.add_argument("-o", "--output", type=Path, help="저장할 PNG 파일 경로")
    process.add_argument("--roi", type=int, nargs=4, metavar=("L", "T", "R", "B"),
                         help="EXIF 보정 후 왼쪽, 위, 오른쪽, 아래 경계")
    process.add_argument("--corners", type=int, nargs=8, metavar="N",
                         help="ROI 안의 좌상, 우상, 우하, 좌하 꼭짓점 x y 네 쌍")
    process.add_argument("--rotate", type=float, default=0, help="보정 각도(도), 반시계 방향이 양수")
    process.add_argument("--grayscale", action="store_true", help="8비트 회색조 변환")
    resize = process.add_mutually_exclusive_group()
    resize.add_argument("--scale", type=float, default=1, help="가로와 세로 배율")
    resize.add_argument("--max-side", type=int, help="긴 변이 지정한 픽셀 수를 넘을 때만 축소")
    process.add_argument("--normalize-light", action="store_true", help="흰 종이에 생긴 완만한 그림자 완화")
    process.add_argument("--denoise", action="store_true", help="중앙값 필터를 약하게 적용")
    process.add_argument("--contrast", type=float, default=1, help="대비 배수, 기본 1")
    process.add_argument("--sharpness", type=float, default=1, help="선명도 배수, 기본 1")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "gui":
        if args.files and (args.demo or args.gpio):
            parser.error("--files는 --demo 또는 --gpio와 함께 쓸 수 없습니다.")
        if args.system_power and (not args.gpio or args.demo):
            parser.error("시스템 전원 제어는 실제 촬영 모드에서 --gpio와 함께 사용하세요.")
        from gui import run
        run(args)
        return
    folder = OUTPUT_DIR / args.source.stem
    try:
        if args.command == "compare":
            paths = compare_variants(args.source, args.output or folder / "compare")
            for path in paths.values():
                print(path)
            return

        coords = args.corners
        options = PreprocessOptions(
            roi=tuple(args.roi) if args.roi else None,
            corners=tuple(zip(coords[::2], coords[1::2])) if coords else None,
            rotate=args.rotate,
            grayscale=args.grayscale,
            scale=args.scale,
            max_side=args.max_side,
            normalize_light=args.normalize_light,
            denoise=args.denoise,
            contrast=args.contrast,
            sharpness=args.sharpness,
        )
        print(preprocess_image(args.source, args.output or folder / "processed.png", options))
    except UnidentifiedImageError:
        parser.error(f"이미지 형식을 읽을 수 없습니다. {args.source}")
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
