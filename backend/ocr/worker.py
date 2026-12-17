"""One CPU-only PaddleOCR process per drawing. Never send a drawing to a model host."""
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / ".models"
DETECTION = "PP-OCRv5_mobile_det"
RECOGNITION = "PP-OCRv5_mobile_rec"


def create_reader(setup=False):
    os.environ.update(PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True", OMP_NUM_THREADS="2",
                      PADDLE_PDX_CACHE_HOME=str(MODELS), PADDLE_PDX_MODEL_SOURCE="BOS")
    if not setup:
        os.environ.update(HF_HUB_OFFLINE="1", MODELSCOPE_OFFLINE="1")
    from paddleocr import PaddleOCR

    paths = {}
    if not setup:
        for task, model in (("detection", DETECTION), ("recognition", RECOGNITION)):
            directory = MODELS / "official_models" / model
            if not (directory / "inference.pdiparams").is_file():
                raise RuntimeError("Run worker.py --setup to prepare the OCR models.")
            paths[f"text_{task}_model_dir"] = str(directory)
    return PaddleOCR(
        device="cpu", cpu_threads=2, enable_mkldnn=False,
        text_detection_model_name=DETECTION, text_recognition_model_name=RECOGNITION,
        use_doc_orientation_classify=False, use_doc_unwarping=False,
        use_textline_orientation=False, text_det_limit_type="max",
        text_det_limit_side_len=1536, text_recognition_batch_size=4,
        **paths,
    )


def main():
    if sys.argv[1:] == ["--setup"]:
        create_reader(setup=True)
        print("PaddleOCR models initialized.")
        return
    directory = Path(sys.argv[1])
    reader = create_reader()
    with (directory / "labels.jsonl").open("w", encoding="utf-8") as output:
        for tile in sorted(directory.glob("*.png")):
            for result in reader.predict(str(tile)):
                records = zip(result["rec_texts"], result["rec_scores"], result["rec_polys"], strict=True)
                for text, score, polygon in records:
                    line = [int(tile.stem), text, float(score), polygon.tolist()]
                    output.write(json.dumps(line, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
