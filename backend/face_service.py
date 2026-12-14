"""Face models: YuNet (detect) + SFace (recognize).

Step 1 only loads the models so /api/health can confirm they work.
Detection, embedding and frame checks are added in step 4.
"""

from functools import lru_cache

import cv2

from config import settings

YUNET_FILE = "face_detection_yunet_2023mar.onnx"
SFACE_FILE = "face_recognition_sface_2021dec.onnx"


@lru_cache(maxsize=1)
def get_models() -> tuple["cv2.FaceDetectorYN", "cv2.FaceRecognizerSF"]:
    """Load both models once per server instance."""
    detector = cv2.FaceDetectorYN.create(
        str(settings.models_dir / YUNET_FILE),
        "",
        (320, 320),
        score_threshold=0.8,
        nms_threshold=0.3,
        top_k=5000,
    )
    recognizer = cv2.FaceRecognizerSF.create(str(settings.models_dir / SFACE_FILE), "")
    return detector, recognizer


def models_ok() -> bool:
    try:
        get_models()
        return True
    except Exception:
        return False
