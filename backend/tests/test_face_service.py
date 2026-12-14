"""Face service tests on public-domain NASA portraits (see tests/fixtures/CREDITS.md)."""

from pathlib import Path

import cv2
import numpy as np
import pytest

import face_service as fs
from config import settings

FIXTURES = Path(__file__).parent / "fixtures"


def jpeg(img: np.ndarray) -> bytes:
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()


def load(name: str) -> np.ndarray:
    img = cv2.imread(str(FIXTURES / f"{name}.jpg"))
    assert img is not None, name
    return img


def live_like(img: np.ndarray) -> list[bytes]:
    """Three slightly different frames of one photo, like consecutive webcam frames."""
    h, w = img.shape[:2]
    shifted = cv2.warpAffine(img, np.float32([[1, 0, 6], [0, 1, 4]]), (w, h), borderMode=1)
    brighter = cv2.convertScaleAbs(img, alpha=1.0, beta=20)
    return [jpeg(img), jpeg(shifted), jpeg(brighter)]


def first_face_vector(name: str) -> np.ndarray:
    img = load(name)
    faces = fs.detect_faces(img)
    assert len(faces) == 1
    return fs.embed(img, faces[0])


# --- detection -----------------------------------------------------------------


@pytest.mark.parametrize("name", ["meir_a", "meir_b", "chawla", "godwin"])
def test_portraits_have_one_face(name):
    faces = fs.detect_faces(load(name))
    assert len(faces) == 1
    assert faces[0].score > 0.8


def test_group_photo_has_several_faces():
    assert len(fs.detect_faces(load("group"))) >= 2


def test_blank_image_has_no_face():
    assert fs.detect_faces(np.full((480, 640, 3), 127, np.uint8)) == []


# --- matching ------------------------------------------------------------------


def test_vectors_are_normalized_128d():
    vec = first_face_vector("meir_a")
    assert vec.shape == (128,)
    assert abs(float(np.linalg.norm(vec)) - 1.0) < 1e-5


def test_same_person_different_photos_match():
    sim = fs.similarity(first_face_vector("meir_a"), first_face_vector("meir_b"))
    assert sim >= settings.match_threshold


@pytest.mark.parametrize("a,b", [("meir_a", "chawla"), ("meir_a", "godwin"), ("chawla", "godwin")])
def test_different_people_do_not_match(a, b):
    assert fs.similarity(first_face_vector(a), first_face_vector(b)) < settings.match_threshold


# --- process_frames: success -----------------------------------------------------


def test_process_frames_returns_vector_and_thumbnail():
    result = fs.process_frames(live_like(load("meir_a")), min_frames=3)
    assert result.embedding.shape == (128,)
    assert abs(float(np.linalg.norm(result.embedding)) - 1.0) < 1e-5
    assert result.frame_count == 3
    assert result.min_pair_similarity > 0.9

    thumb = cv2.imdecode(np.frombuffer(result.thumbnail_jpeg, np.uint8), cv2.IMREAD_COLOR)
    assert thumb.shape == (fs.THUMB_SIZE, fs.THUMB_SIZE, 3)
    assert len(result.thumbnail_jpeg) < 200_000  # fits the storage bucket limit


def test_registered_vector_matches_another_photo():
    registered = fs.process_frames(live_like(load("meir_a"))).embedding
    assert fs.similarity(registered, first_face_vector("meir_b")) >= settings.match_threshold
    assert fs.similarity(registered, first_face_vector("chawla")) < settings.match_threshold


def test_large_image_is_shrunk():
    big = cv2.resize(load("meir_a"), None, fx=4, fy=4)
    assert max(fs.decode_image(jpeg(big)).shape[:2]) <= fs.MAX_SIDE


# --- process_frames: rejections ----------------------------------------------------


def reason_of(frames, **kwargs) -> str:
    with pytest.raises(fs.FaceError) as exc:
        fs.process_frames(frames, **kwargs)
    return exc.value.reason


def test_rejects_no_face():
    assert reason_of([jpeg(np.full((480, 640, 3), 127, np.uint8))]) == "no_face"


def test_rejects_multiple_faces():
    assert reason_of([jpeg(load("group"))]) == "multiple_faces"


def test_rejects_invalid_image():
    assert reason_of([b"not an image"]) == "invalid_image"


def test_rejects_too_large_frame():
    assert reason_of([b"x" * (fs.MAX_FRAME_BYTES + 1)]) == "payload_too_large"


def test_rejects_wrong_frame_count():
    frame = jpeg(load("meir_a"))
    assert reason_of([frame] * 6, max_frames=5) == "bad_frame_count"
    assert reason_of([frame], min_frames=3) == "bad_frame_count"


def test_rejects_same_picture_repeated():
    frame = jpeg(load("meir_a"))
    assert reason_of([frame, frame, frame]) == "frames_identical"


def test_rejects_different_people_in_one_set():
    frames = [jpeg(load("meir_a")), jpeg(load("chawla"))]
    assert reason_of(frames) == "frames_different_people"


def test_register_requires_head_movement():
    assert reason_of(live_like(load("meir_a")), require_pose_variation=True) == "no_head_movement"


def test_rejects_face_far_from_camera():
    small = cv2.resize(load("meir_a"), None, fx=0.3, fy=0.3)
    assert reason_of([jpeg(small)]) in {"face_too_small", "no_face"}
