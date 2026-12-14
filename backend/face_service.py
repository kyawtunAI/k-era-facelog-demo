"""Face service: YuNet (detect) + SFace (recognize).

Turns a few video frames from the liveness check into one face vector:

    frames (JPEG bytes) -> decode -> exactly one face per frame -> align + SFace
    -> checks (not identical frames, head moved, same person) -> averaged vector

All vectors are L2-normalized, so cosine similarity is a dot product and matches
pgvector's cosine distance in the database (similarity = 1 - distance).
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations

import cv2
import numpy as np

from config import settings

YUNET_FILE = "face_detection_yunet_2023mar.onnx"
SFACE_FILE = "face_recognition_sface_2021dec.onnx"

MAX_FRAME_BYTES = 1_000_000  # 1 MB per uploaded frame
MAX_SIDE = 1280  # larger images are shrunk before detection
MIN_FACE_PX = 60  # face box narrower than this is too far from the camera (SFace aligns to 112 px)
IDENTICAL_MAX_DIFF = 1.0  # mean gray-level difference (0-255) below which frames are copies
POSE_RANGE_MIN = 0.12  # required spread of the head-turn measure across register frames
THUMB_SIZE = 160  # thumbnail is THUMB_SIZE x THUMB_SIZE JPEG

# OpenCV models are not safe to call from several threads at once, and FastAPI
# runs sync endpoints in a thread pool, so every model call takes this lock.
_lock = threading.Lock()


class FaceError(Exception):
    """A frame set was rejected. `reason` is a stable code shown to the user as a message."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


@dataclass(frozen=True)
class Face:
    box: tuple[float, float, float, float]  # x, y, w, h
    landmarks: np.ndarray  # 5 x 2: right eye, left eye, nose tip, right/left mouth corner
    score: float
    raw: np.ndarray  # the 15-number YuNet row, needed by SFace alignCrop

    @property
    def yaw(self) -> float:
        """Head-turn measure: nose offset from the eye midpoint, in eye-distances.

        About 0 when looking straight; grows (positive or negative) when turning.
        """
        right_eye, left_eye, nose = self.landmarks[0], self.landmarks[1], self.landmarks[2]
        eye_mid_x = (right_eye[0] + left_eye[0]) / 2
        eye_dist = float(np.linalg.norm(left_eye - right_eye)) or 1.0
        return float((nose[0] - eye_mid_x) / eye_dist)


@dataclass(frozen=True)
class FaceResult:
    embedding: np.ndarray  # shape (128,), float32, L2-normalized
    thumbnail_jpeg: bytes
    frame_count: int
    min_pair_similarity: float  # lowest similarity between any two frames (1.0 for one frame)
    yaw_range: float


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def get_models() -> tuple[cv2.FaceDetectorYN, cv2.FaceRecognizerSF]:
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


# ---------------------------------------------------------------------------
# Building blocks
# ---------------------------------------------------------------------------


def decode_image(data: bytes) -> np.ndarray:
    """JPEG/PNG bytes -> BGR image, shrunk so the longest side is at most MAX_SIDE."""
    if len(data) > MAX_FRAME_BYTES:
        raise FaceError("payload_too_large", f"{len(data)} bytes")
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise FaceError("invalid_image")
    h, w = img.shape[:2]
    scale = MAX_SIDE / max(h, w)
    if scale < 1:
        img = cv2.resize(img, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)
    return img


def detect_faces(img: np.ndarray) -> list[Face]:
    """All faces in the image, best score first."""
    detector, _ = get_models()
    h, w = img.shape[:2]
    with _lock:
        detector.setInputSize((w, h))
        _, rows = detector.detect(img)
    if rows is None:
        return []
    faces = [
        Face(
            box=(float(r[0]), float(r[1]), float(r[2]), float(r[3])),
            landmarks=r[4:14].reshape(5, 2).astype(np.float32),
            score=float(r[14]),
            raw=r.copy(),
        )
        for r in rows
    ]
    return sorted(faces, key=lambda f: f.score, reverse=True)


def embed(img: np.ndarray, face: Face) -> np.ndarray:
    """Aligned SFace vector for one face, L2-normalized, shape (128,)."""
    _, recognizer = get_models()
    with _lock:
        aligned = recognizer.alignCrop(img, face.raw)
        feature = recognizer.feature(aligned)
    vec = feature.flatten().astype(np.float32)
    return vec / (np.linalg.norm(vec) or 1.0)


def similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity of two normalized vectors (1 = identical, ~0 = unrelated)."""
    return float(np.dot(a, b))


def make_thumbnail(img: np.ndarray, face: Face) -> bytes:
    """Square crop around the face with some margin, THUMB_SIZE px, JPEG."""
    x, y, w, h = face.box
    side = int(max(w, h) * 1.6)
    cx, cy = int(x + w / 2), int(y + h / 2)
    pad = side  # pad so crops near the edge stay square
    padded = cv2.copyMakeBorder(img, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
    x0, y0 = cx - side // 2 + pad, cy - side // 2 + pad
    crop = padded[y0 : y0 + side, x0 : x0 + side]
    thumb = cv2.resize(crop, (THUMB_SIZE, THUMB_SIZE), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", thumb, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise FaceError("thumbnail_failed")
    return buf.tobytes()


def _gray_small(img: np.ndarray) -> np.ndarray:
    return cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (64, 64)).astype(np.float32)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


def process_frames(
    frames: list[bytes],
    *,
    min_frames: int = 1,
    max_frames: int = 5,
    require_pose_variation: bool = False,
) -> FaceResult:
    """Validate a set of liveness frames and return one face vector.

    Raises FaceError with one of: bad_frame_count, payload_too_large, invalid_image,
    no_face, multiple_faces, face_too_small, frames_identical, no_head_movement,
    frames_different_people.
    """
    if not (min_frames <= len(frames) <= max_frames):
        raise FaceError("bad_frame_count", f"got {len(frames)}, need {min_frames}-{max_frames}")

    images: list[np.ndarray] = []
    faces: list[Face] = []
    for i, data in enumerate(frames):
        img = decode_image(data)
        found = detect_faces(img)
        if not found:
            raise FaceError("no_face", f"frame {i + 1}")
        if len(found) > 1:
            raise FaceError("multiple_faces", f"frame {i + 1}: {len(found)} faces")
        if found[0].box[2] < MIN_FACE_PX:
            raise FaceError("face_too_small", f"frame {i + 1}: {found[0].box[2]:.0f}px wide")
        images.append(img)
        faces.append(found[0])

    # Same picture uploaded several times (not a live video)
    if len(images) > 1:
        smalls = [_gray_small(img) for img in images]
        diffs = [float(np.mean(np.abs(a - b))) for a, b in combinations(smalls, 2)]
        if max(diffs) < IDENTICAL_MAX_DIFF:
            raise FaceError("frames_identical")

    yaws = [f.yaw for f in faces]
    yaw_range = max(yaws) - min(yaws)
    if require_pose_variation and yaw_range < POSE_RANGE_MIN:
        raise FaceError("no_head_movement", f"yaw range {yaw_range:.2f}")

    vectors = [embed(img, face) for img, face in zip(images, faces, strict=True)]
    pair_sims = [similarity(a, b) for a, b in combinations(vectors, 2)]
    min_pair = min(pair_sims) if pair_sims else 1.0
    if min_pair < settings.match_threshold:
        raise FaceError("frames_different_people", f"lowest pair similarity {min_pair:.3f}")

    mean = np.mean(vectors, axis=0)
    embedding = (mean / (np.linalg.norm(mean) or 1.0)).astype(np.float32)

    # Thumbnail from the most frontal frame (ties: best detection score)
    best = min(range(len(faces)), key=lambda i: (abs(yaws[i]), -faces[i].score))
    thumbnail = make_thumbnail(images[best], faces[best])

    return FaceResult(
        embedding=embedding,
        thumbnail_jpeg=thumbnail,
        frame_count=len(frames),
        min_pair_similarity=min_pair,
        yaw_range=yaw_range,
    )
