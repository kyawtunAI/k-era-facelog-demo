"""Download the YuNet and SFace ONNX models from the official OpenCV model zoo.

Usage (from backend/):  .venv\\Scripts\\python scripts\\download_models.py
The files are committed to the repo, so this only needs to run once.
"""

import hashlib
import sys
import urllib.request
from pathlib import Path

MODELS_DIR = Path(__file__).resolve().parent.parent / "models"
ZOO = "https://github.com/opencv/opencv_zoo/raw/main/models"
YUNET = "face_detection_yunet_2023mar.onnx"
SFACE = "face_recognition_sface_2021dec.onnx"
MODELS = {
    YUNET: f"{ZOO}/face_detection_yunet/{YUNET}",
    SFACE: f"{ZOO}/face_recognition_sface/{SFACE}",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    MODELS_DIR.mkdir(exist_ok=True)
    for name, url in MODELS.items():
        target = MODELS_DIR / name
        if target.exists() and target.stat().st_size > 100_000:
            print(f"exists  {name}  {target.stat().st_size / 1e6:.1f} MB  sha256={sha256(target)}")
            continue
        print(f"get     {name} ...")
        urllib.request.urlretrieve(url, target)
        size = target.stat().st_size
        if size < 100_000:  # a Git LFS pointer file instead of the model
            target.unlink()
            print(f"error   {name}: downloaded file too small ({size} bytes)")
            return 1
        print(f"ok      {name}  {size / 1e6:.1f} MB  sha256={sha256(target)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
