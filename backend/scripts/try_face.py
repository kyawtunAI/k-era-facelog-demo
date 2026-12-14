"""Try the face service on your own face (webcam) or on photos.

Usage (from backend/):
  .venv\\Scripts\\python scripts\\try_face.py              webcam: register, then 3 test scans
  .venv\\Scripts\\python scripts\\try_face.py --camera 1   use a specific camera
  .venv\\Scripts\\python scripts\\try_face.py a.jpg b.jpg  compare two photos

Webcam mode has no preview window (the server build of OpenCV has no GUI). Sit about
an arm's length from the camera, face it, and follow the prompts. Captured frames and
the thumbnail are saved to backend/.try_face/ (git-ignored) so you can look at them.
Nothing is uploaded or stored anywhere else.
"""

import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import face_service as fs  # noqa: E402
from config import settings  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / ".try_face"

MESSAGES = {
    "no_face": "No face found. Face the camera with your whole face in view and good light.",
    "multiple_faces": "More than one face. Make sure only you are in view.",
    "face_too_small": "Face too small. Move closer to the camera.",
    "frames_identical": "All frames were the same picture.",
    "no_head_movement": "Head didn't turn enough. Turn a bit more to each side.",
    "frames_different_people": "Frames looked like different people.",
}


def jpeg(img) -> bytes:
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()


def countdown(prompt: str, seconds: int = 3) -> None:
    print(f"\n>> {prompt}", flush=True)
    for s in range(seconds, 0, -1):
        print(f"   {s}...", flush=True)
        time.sleep(1)


def grab(cap: cv2.VideoCapture, name: str):
    for _ in range(5):  # drop stale buffered frames
        cap.read()
    ok, frame = cap.read()
    if not ok:
        sys.exit("Could not read from the webcam.")
    cv2.imwrite(str(OUT / f"{name}.jpg"), frame)
    faces = fs.detect_faces(frame)
    info = ", ".join(f"width {f.box[2]:.0f}px yaw {f.yaw:+.2f}" for f in faces) or "none"
    print(f"   captured {name}: {len(faces)} face(s) [{info}]")
    return frame


def explain(err: fs.FaceError) -> str:
    return f"{MESSAGES.get(err.reason, err.reason)} ({err.reason}: {err.detail})"


BACKEND = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY


def open_camera(index: int) -> cv2.VideoCapture | None:
    cap = cv2.VideoCapture(index, BACKEND)
    if not cap.isOpened():
        return None
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    for _ in range(15):  # let exposure settle
        cap.read()
    return cap


def camera_problem(cap: cv2.VideoCapture) -> str | None:
    """Why this camera can't be used for faces, or None if it gives a live color picture."""
    ok1, a = cap.read()
    time.sleep(0.4)
    ok2, b = cap.read()
    if not (ok1 and ok2):
        return "no picture"
    if np.array_equal(a, b):
        return "frozen picture (virtual camera, e.g. NVIDIA Broadcast or OBS?)"
    if float(np.mean(np.abs(a[:, :, 0].astype(int) - a[:, :, 2].astype(int)))) < 2:
        return "black-and-white picture (infrared camera?)"
    return None


def pick_camera(requested: int | None) -> tuple[cv2.VideoCapture, int] | None:
    indexes = [requested] if requested is not None else list(range(5))
    for i in indexes:
        cap = open_camera(i)
        if cap is None:
            if requested is not None:
                print(f"camera {i}: can't open")
            continue
        problem = camera_problem(cap)
        if problem is None:
            print(f"camera {i}: live color picture -> using it")
            return cap, i
        print(f"camera {i}: skipped, {problem}")
        cap.release()
    return None


def webcam(requested: int | None) -> int:
    OUT.mkdir(exist_ok=True)
    picked = pick_camera(requested)
    if picked is None:
        print("No usable camera found. Close other apps using the camera, or try --camera N.")
        return 1
    cap, _ = picked

    print("=== REGISTER: 3 poses ===")
    frames = []
    for name, prompt in [
        ("reg_straight", "Look STRAIGHT at the camera"),
        ("reg_left", "Turn your head a little to the LEFT"),
        ("reg_right", "Turn your head a little to the RIGHT"),
    ]:
        countdown(prompt)
        frames.append(jpeg(grab(cap, name)))

    try:
        reg = fs.process_frames(frames, min_frames=3, require_pose_variation=True)
    except fs.FaceError as err:
        print(f"\n✗ Register rejected: {explain(err)}")
        cap.release()
        return 1
    (OUT / "thumbnail.jpg").write_bytes(reg.thumbnail_jpeg)
    print(
        f"\n✓ Registered. Head-turn range {reg.yaw_range:.2f} (need ≥ {fs.POSE_RANGE_MIN}), "
        f"lowest similarity between your frames {reg.min_pair_similarity:.3f}"
    )

    print("\n=== SCAN: 3 tries (try one with a friend or a photo on your phone) ===")
    for n in range(1, 4):
        countdown(f"Scan {n}: look at the camera")
        f1 = grab(cap, f"scan{n}_a")
        time.sleep(0.3)
        f2 = grab(cap, f"scan{n}_b")
        try:
            scan = fs.process_frames([jpeg(f1), jpeg(f2)], min_frames=2)
        except fs.FaceError as err:
            print(f"   ✗ Scan rejected: {explain(err)}")
            continue
        sim = fs.similarity(reg.embedding, scan.embedding)
        verdict = "MATCH ✓" if sim >= settings.match_threshold else "NO MATCH ✗"
        print(f"   similarity {sim:.3f} (threshold {settings.match_threshold}) → {verdict}")

    cap.release()
    print(f"\nFrames and thumbnail saved in {OUT}")
    return 0


def compare(a: str, b: str) -> int:
    vecs = []
    for path in (a, b):
        img = cv2.imread(path)
        if img is None:
            print(f"Can't read {path}")
            return 1
        faces = fs.detect_faces(img)
        if len(faces) != 1:
            print(f"{path}: found {len(faces)} faces, need exactly 1")
            return 1
        vecs.append(fs.embed(img, faces[0]))
    sim = fs.similarity(*vecs)
    verdict = "same person ✓" if sim >= settings.match_threshold else "different people ✗"
    print(f"similarity {sim:.3f} (threshold {settings.match_threshold}) → {verdict}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if len(args) == 2 and args[0] != "--camera":
        sys.exit(compare(args[0], args[1]))
    if not args:
        sys.exit(webcam(None))
    if len(args) == 2 and args[0] == "--camera" and args[1].isdigit():
        sys.exit(webcam(int(args[1])))
    print(__doc__)
    sys.exit(2)
