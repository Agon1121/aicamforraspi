"""전처리본의 순서를 유지하고 같은 픽셀의 PNG는 한 번만 읽는다."""
import hashlib
import os
from pathlib import Path
import sys
import time


def recognize(folder: Path, models: Path, *, fast_init=False) -> None:
    layout = models / "PP-DocLayoutV4"
    vl = models / "PaddleOCR-VL-1.8"
    for model in (layout, vl):
        if not model.is_dir():
            raise FileNotFoundError(f"로컬 OCR 모델을 찾을 수 없습니다. {model}")
    os.environ["PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"] = "True"
    os.environ["HF_HUB_OFFLINE"] = "1"
    threads = int(os.environ.get("CAMERA_OCR_THREADS", min(8,os.cpu_count() or 1)))
    if not 1 <= threads <= 64:
        raise ValueError("CAMERA_OCR_THREADS는 1~64 범위입니다.")
    if sys.platform=="win32":
        for name in ("MKL_NUM_THREADS","OMP_NUM_THREADS","OPENBLAS_NUM_THREADS"):
            os.environ[name] = str(threads)
        os.environ["KMP_BLOCKTIME"] = "0"
        os.environ["OMP_WAIT_POLICY"] = "PASSIVE"
    start = time.monotonic()
    from paddleocr import PaddleOCRVL
    if fast_init:
        # 전체 사전학습 가중치로 덮어쓸 기본 난수 초기화만 생략한다.
        from paddle.nn import initializer
        initializer.set_global_initializer(initializer.Constant(0))
    try:
        pipeline = PaddleOCRVL(
            pipeline_version="v1.8", device="cpu", use_queues=False, cpu_threads=threads,
            layout_detection_model_dir=str(layout), vl_rec_model_dir=str(vl),
            use_doc_orientation_classify=False, use_doc_unwarping=False,
            markdown_ignore_labels=[],
        )
    finally:
        if fast_init:
            initializer.set_global_initializer(None)

    pages = sorted(folder.glob("page-*.png"))
    loaded = time.monotonic()-start
    cache = {}
    minimum = int(os.environ.get("CAMERA_OCR_MIN_PIXELS", "50176"))
    for index,page in enumerate(pages,1):
        with page.open("rb") as source:
            digest = hashlib.file_digest(source,"sha256").digest()
        if digest not in cache:
            results = pipeline.predict(str(page),min_pixels=minimum)
            text = "\n\n".join(r.markdown["markdown_texts"] for r in results)
            if not text.strip():
                raise ValueError(f"{page.stem}에서 글자를 읽지 못했습니다.")
            cache[digest] = text
        page.with_suffix(".md").write_text(cache[digest], encoding="utf-8")
    (folder/"ocr-time.txt").write_text(
        f"준비 {loaded:.2f}s / 인식 {time.monotonic()-start-loaded:.2f}s / {len(cache)}장",encoding="utf-8")


if __name__ == "__main__":
    recognize(Path(sys.argv[1]),Path(sys.argv[2]),fast_init=os.environ.get("CAMERA_OCR_FAST_INIT","1")=="1")
