"use client";

import type {
  FaceLandmarker,
  FaceLandmarkerResult,
} from "@mediapipe/tasks-vision";
import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  HINTS,
  LIMITS,
  type Hint,
  type LivenessState,
  type Mode,
  type Observation,
  PROMPTS,
  advance,
  start,
  yawFromLandmarks,
} from "@/lib/liveness";
import { cn } from "@/lib/utils";

/**
 * Camera + liveness challenge. Runs MediaPipe Face Landmarker in the browser (self-hosted
 * files, nothing sent anywhere), guides the person through the steps and returns the
 * captured JPEG frames. No video is recorded or uploaded; only the captured frames are
 * passed to onComplete.
 */

export type LivenessDebug = Observation & {
  fps: number;
  step: string;
  hint: Hint;
};

type Props = {
  mode: Mode;
  onComplete: (frames: Blob[]) => void;
  onDebug?: (debug: LivenessDebug) => void;
  className?: string;
};

type Phase = "loading" | "running" | "finishing" | "timeout" | "error";

const CAMERA_KEY = "kera.cameraId";
const CAPTURE_WIDTH = 640;
const NO_FACE_CAMERA_HINT_MS = 4000;
// Virtual and infrared cameras that often come first in the list and show no usable face.
const UNLIKELY_CAMERA =
  /virtual|broadcast|obs|snap camera|ir camera|infrared|hello|depth/i;

let landmarkerPromise: Promise<FaceLandmarker> | null = null;

function loadLandmarker(): Promise<FaceLandmarker> {
  landmarkerPromise ??= (async () => {
    const { FaceLandmarker, FilesetResolver } =
      await import("@mediapipe/tasks-vision");
    const fileset = await FilesetResolver.forVisionTasks("/mediapipe");
    const create = (delegate: "GPU" | "CPU") =>
      FaceLandmarker.createFromOptions(fileset, {
        baseOptions: {
          modelAssetPath: "/models/face_landmarker.task",
          delegate,
        },
        runningMode: "VIDEO",
        numFaces: 2,
        outputFaceBlendshapes: true,
      });
    try {
      return await create("GPU");
    } catch {
      return await create("CPU");
    }
  })();
  landmarkerPromise.catch(() => {
    landmarkerPromise = null; // allow a retry after a failed load
  });
  return landmarkerPromise;
}

function observe(
  result: FaceLandmarkerResult,
  video: HTMLVideoElement,
): Observation {
  const faces = result.faceLandmarks.length;
  if (faces !== 1)
    return { faces, yaw: 0, blinkLeft: 0, blinkRight: 0, eyeDistance: 0 };
  const { yaw, eyeDistance } = yawFromLandmarks(
    result.faceLandmarks[0],
    video.videoWidth,
    video.videoHeight,
  );
  const scores = result.faceBlendshapes[0]?.categories ?? [];
  const score = (name: string) =>
    scores.find((c) => c.categoryName === name)?.score ?? 0;
  return {
    faces,
    yaw,
    eyeDistance,
    blinkLeft: score("eyeBlinkLeft"),
    blinkRight: score("eyeBlinkRight"),
  };
}

function captureFrame(video: HTMLVideoElement): Promise<Blob> {
  const scale = Math.min(1, CAPTURE_WIDTH / video.videoWidth);
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(video.videoWidth * scale);
  canvas.height = Math.round(video.videoHeight * scale);
  canvas.getContext("2d")!.drawImage(video, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) =>
    canvas.toBlob(
      (b) => (b ? resolve(b) : reject(new Error("capture failed"))),
      "image/jpeg",
      0.9,
    ),
  );
}

function cameraErrorMessage(err: unknown): string {
  const name = err instanceof DOMException ? err.name : "";
  if (name === "NotAllowedError")
    return "Camera permission was blocked. Allow the camera in your browser's address bar, then try again.";
  if (name === "NotFoundError" || name === "OverconstrainedError")
    return "No camera found. Connect a camera, or pick another one.";
  if (name === "NotReadableError")
    return "The camera is busy in another app. Close that app, then try again.";
  return "Couldn't start the camera or the face model. Please try again.";
}

export function LivenessCapture({
  mode,
  onComplete,
  onDebug,
  className,
}: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const onCompleteRef = useRef(onComplete);
  const onDebugRef = useRef(onDebug);
  useEffect(() => {
    onCompleteRef.current = onComplete;
    onDebugRef.current = onDebug;
  });

  const [cameras, setCameras] = useState<MediaDeviceInfo[]>([]);
  const [cameraId, setCameraId] = useState<string | null>(null); // chosen; restarts the camera
  const [activeCamera, setActiveCamera] = useState<string | null>(null); // actually running
  const [runId, setRunId] = useState(0);
  const [phase, setPhase] = useState<Phase>("loading");
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<{
    prompt: string;
    hint: Hint;
    index: number;
    total: number;
    remaining: number;
    cameraHint: boolean;
  } | null>(null);

  useEffect(() => {
    let cancelled = false;
    let stream: MediaStream | null = null;
    let frame = 0;

    async function run() {
      const stored = cameraId ?? localStorage.getItem(CAMERA_KEY);
      const [landmarker, media] = await Promise.all([
        loadLandmarker(),
        navigator.mediaDevices.getUserMedia({
          audio: false,
          video: {
            ...(stored
              ? { deviceId: { exact: stored } }
              : { facingMode: "user" }),
            width: { ideal: 1280 },
            height: { ideal: 720 },
          },
        }),
      ]).catch(async (err) => {
        // A remembered camera that is gone: forget it and fall back to the default.
        if (
          stored &&
          err instanceof DOMException &&
          err.name === "OverconstrainedError"
        ) {
          localStorage.removeItem(CAMERA_KEY);
          return Promise.all([
            loadLandmarker(),
            navigator.mediaDevices.getUserMedia({
              audio: false,
              video: { facingMode: "user" },
            }),
          ]);
        }
        throw err;
      });
      stream = media;
      if (cancelled) return;

      // Labels are only available after permission, so list cameras now.
      const devices = (await navigator.mediaDevices.enumerateDevices()).filter(
        (d) => d.kind === "videoinput",
      );
      if (cancelled) return;
      setCameras(devices);
      const activeId =
        media.getVideoTracks()[0]?.getSettings().deviceId ?? null;

      // First visit and the default camera looks virtual/infrared: switch to a better one.
      if (!stored && activeId) {
        const active = devices.find((d) => d.deviceId === activeId);
        const better = devices.find(
          (d) => d.label && !UNLIKELY_CAMERA.test(d.label),
        );
        if (active && UNLIKELY_CAMERA.test(active.label) && better) {
          setCameraId(better.deviceId);
          return; // the effect re-runs with the better camera
        }
      }
      setActiveCamera(activeId);

      const video = videoRef.current!;
      video.srcObject = media;
      await video.play();
      if (cancelled) return;

      let state: LivenessState = start(mode, performance.now());
      const captures: Promise<Blob>[] = [];
      let lastVideoTime = -1;
      let lastFaceAt = performance.now();
      let lastUi = "";
      let frames = 0;
      let fpsSince = performance.now();
      let fps = 0;
      setPhase("running");

      const tick = () => {
        if (cancelled) return;
        frame = requestAnimationFrame(tick);
        if (video.readyState < 2 || video.currentTime === lastVideoTime) return;
        lastVideoTime = video.currentTime;
        const now = performance.now();
        const obs = observe(landmarker.detectForVideo(video, now), video);
        state = advance(state, obs, now);
        if (state.capture) captures.push(captureFrame(video));
        if (obs.faces > 0) lastFaceAt = now;

        frames += 1;
        if (now - fpsSince > 1000) {
          fps = Math.round((frames * 1000) / (now - fpsSince));
          frames = 0;
          fpsSince = now;
        }
        const step = state.steps[state.index];
        onDebugRef.current?.({
          ...obs,
          fps,
          step: step.kind,
          hint: state.hint,
        });

        if (state.status === "timeout") {
          cancelAnimationFrame(frame);
          stream?.getTracks().forEach((t) => t.stop()); // camera light off while waiting
          setPhase("timeout");
          return;
        }
        if (state.status === "done") {
          cancelAnimationFrame(frame);
          setPhase("finishing");
          Promise.all(captures)
            .then((blobs) => {
              if (!cancelled) onCompleteRef.current(blobs);
            })
            .catch(() => {
              if (!cancelled) {
                setError("Couldn't capture the pictures. Please try again.");
                setPhase("error");
              }
            });
          stream?.getTracks().forEach((t) => t.stop());
          return;
        }

        const ui = {
          prompt: PROMPTS[step.kind],
          hint: state.hint,
          index: state.index,
          total: state.steps.length,
          remaining: Math.max(
            0,
            Math.ceil((LIMITS.timeoutMs - (now - state.startedAt)) / 1000),
          ),
          cameraHint: now - lastFaceAt > NO_FACE_CAMERA_HINT_MS,
        };
        const key = JSON.stringify(ui);
        if (key !== lastUi) {
          lastUi = key;
          setView(ui);
        }
      };
      frame = requestAnimationFrame(tick);
    }

    run().catch((err) => {
      if (cancelled) return;
      setError(cameraErrorMessage(err));
      setPhase("error");
    });

    return () => {
      cancelled = true;
      cancelAnimationFrame(frame);
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [cameraId, runId, mode]);

  const retry = useCallback(() => {
    setError(null);
    setView(null);
    setPhase("loading");
    setRunId((n) => n + 1);
  }, []);

  const pickCamera = (id: string) => {
    localStorage.setItem(CAMERA_KEY, id);
    setView(null);
    setPhase("loading");
    setCameraId(id);
  };

  const warn = view?.hint != null;

  return (
    <div className={cn("flex w-full max-w-md flex-col gap-4", className)}>
      <div className="relative aspect-[4/3] w-full overflow-hidden rounded-xl bg-muted">
        {/* Mirrored like a mirror; captured frames are not mirrored. */}
        <video
          ref={videoRef}
          className="absolute inset-0 h-full w-full -scale-x-100 object-cover"
          muted
          playsInline
        />
        <svg
          className="pointer-events-none absolute inset-0 h-full w-full"
          viewBox="0 0 400 300"
          preserveAspectRatio="none"
          aria-hidden
        >
          <defs>
            <mask id="oval-hole">
              <rect width="400" height="300" fill="white" />
              <ellipse cx="200" cy="145" rx="88" ry="115" fill="black" />
            </mask>
          </defs>
          <rect
            width="400"
            height="300"
            fill="black"
            opacity="0.45"
            mask="url(#oval-hole)"
          />
          <ellipse
            cx="200"
            cy="145"
            rx="88"
            ry="115"
            fill="none"
            strokeWidth="3"
            className={cn(
              "transition-colors",
              phase === "finishing"
                ? "stroke-emerald-400"
                : warn
                  ? "stroke-amber-400"
                  : "stroke-white",
            )}
          />
        </svg>
        {phase === "loading" && (
          <div className="absolute inset-0 flex items-center justify-center text-sm text-white">
            Starting camera…
          </div>
        )}
        {phase === "running" && view && (
          <div className="absolute right-3 top-3 rounded-full bg-black/60 px-2 py-0.5 text-xs text-white tabular-nums">
            {view.remaining}s
          </div>
        )}
      </div>

      <div
        className="flex min-h-20 flex-col items-center gap-2 text-center"
        aria-live="polite"
      >
        {phase === "running" && view && (
          <>
            <p className="text-xl font-medium">
              {warn ? HINTS[view.hint!] : view.prompt}
            </p>
            <div
              className="flex gap-1.5"
              aria-label={`Step ${view.index + 1} of ${view.total}`}
            >
              {Array.from({ length: view.total }, (_, i) => (
                <span
                  key={i}
                  className={cn(
                    "h-1.5 w-8 rounded-full",
                    i < view.index
                      ? "bg-primary"
                      : i === view.index
                        ? "bg-primary/50"
                        : "bg-muted",
                  )}
                />
              ))}
            </div>
            {view.cameraHint && (
              <p className="text-sm text-muted-foreground">
                Can&apos;t see a face. Wrong camera? Pick another one below.
              </p>
            )}
          </>
        )}
        {phase === "finishing" && <p className="text-xl font-medium">Done ✓</p>}
        {phase === "timeout" && (
          <>
            <p className="text-lg font-medium">That took too long.</p>
            <Button onClick={retry}>Try again</Button>
          </>
        )}
        {phase === "error" && (
          <>
            <p className="text-destructive">{error}</p>
            <Button onClick={retry}>Try again</Button>
          </>
        )}
      </div>

      {cameras.length > 1 && phase !== "finishing" && (
        <label className="flex items-center gap-2 text-sm text-muted-foreground">
          Camera
          <select
            className="h-8 min-w-0 flex-1 rounded-md border bg-background px-2 text-foreground"
            value={activeCamera ?? ""}
            onChange={(e) => pickCamera(e.target.value)}
          >
            {cameras.map((c, i) => (
              <option key={c.deviceId} value={c.deviceId}>
                {c.label || `Camera ${i + 1}`}
              </option>
            ))}
          </select>
        </label>
      )}
    </div>
  );
}
