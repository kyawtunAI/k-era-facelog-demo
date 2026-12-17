/**
 * Liveness challenge as a pure state machine (no camera, no MediaPipe), so it can be tested.
 *
 * Every video frame the component turns MediaPipe's result into an Observation and calls
 * `advance(state, observation, now)`. When the returned state has `capture` set, the
 * component grabs that video frame as a JPEG.
 *
 * Yaw is the nose offset from the eye midpoint in eye-distances, in the raw (unmirrored)
 * camera image, the same measure the backend uses. Positive yaw = nose toward the image's
 * right = the person turned to THEIR left.
 */

export type Mode = "register" | "scan";
export type StepKind = "straight" | "blink" | "left" | "right";

export type Step = { kind: StepKind; capture: boolean };

export type Observation = {
  faces: number; // faces found in the frame
  yaw: number; // see above; 0 = looking straight
  blinkLeft: number; // MediaPipe blendshape scores 0..1
  blinkRight: number;
  eyeDistance: number; // outer eye corners, as a fraction of the frame width
};

export type Hint =
  "no_face" | "multiple_faces" | "too_far" | "too_close" | null;

export type LivenessState = {
  steps: Step[];
  index: number; // current step
  startedAt: number;
  stepStartedAt: number;
  holdSince: number | null; // when the current pose condition started holding
  eyesClosedSeen: boolean; // blink: closed seen, now waiting for open
  hint: Hint;
  capture: StepKind | null; // set on the frame that should be captured
  status: "running" | "done" | "timeout";
};

export const LIMITS = {
  straightYaw: 0.12, // |yaw| below this = looking straight
  turnYaw: 0.25, // |yaw| above this = turned
  straightHoldMs: 500,
  turnHoldMs: 150,
  blinkClosed: 0.5, // both eyes above = closed
  blinkOpen: 0.2, // both eyes below = open again
  minEyeDistance: 0.08, // smaller = too far from the camera
  maxEyeDistance: 0.45, // larger = too close
  timeoutMs: 30_000,
};

/** The challenge for a mode. Turn order is random, so a recorded video can't be replayed. */
export function planSteps(
  mode: Mode,
  random: () => number = Math.random,
): Step[] {
  if (mode === "scan") {
    return [
      { kind: "straight", capture: true },
      { kind: "blink", capture: false },
      { kind: "straight", capture: true },
    ];
  }
  const turns: StepKind[] =
    random() < 0.5 ? ["left", "right"] : ["right", "left"];
  return [
    { kind: "straight", capture: true },
    { kind: "blink", capture: false },
    { kind: turns[0], capture: true },
    { kind: turns[1], capture: true },
    { kind: "straight", capture: true },
  ];
}

export function start(
  mode: Mode,
  now: number,
  random?: () => number,
): LivenessState {
  return {
    steps: planSteps(mode, random),
    index: 0,
    startedAt: now,
    stepStartedAt: now,
    holdSince: null,
    eyesClosedSeen: false,
    hint: null,
    capture: null,
    status: "running",
  };
}

function hintFor(obs: Observation): Hint {
  if (obs.faces === 0) return "no_face";
  if (obs.faces > 1) return "multiple_faces";
  if (obs.eyeDistance < LIMITS.minEyeDistance) return "too_far";
  if (obs.eyeDistance > LIMITS.maxEyeDistance) return "too_close";
  return null;
}

function poseHolds(kind: StepKind, yaw: number): boolean {
  if (kind === "straight") return Math.abs(yaw) < LIMITS.straightYaw;
  if (kind === "left") return yaw > LIMITS.turnYaw;
  if (kind === "right") return yaw < -LIMITS.turnYaw;
  return false;
}

export function advance(
  state: LivenessState,
  obs: Observation,
  now: number,
): LivenessState {
  if (state.status !== "running") return { ...state, capture: null };
  if (now - state.startedAt > LIMITS.timeoutMs) {
    return { ...state, status: "timeout", capture: null };
  }

  const hint = hintFor(obs);
  // Any problem resets the current hold, so every captured frame shows exactly one face.
  if (hint) return { ...state, hint, holdSince: null, capture: null };

  const step = state.steps[state.index];
  let done = false;
  let holdSince = state.holdSince;
  let eyesClosedSeen = state.eyesClosedSeen;

  if (step.kind === "blink") {
    const closed =
      obs.blinkLeft > LIMITS.blinkClosed && obs.blinkRight > LIMITS.blinkClosed;
    const open =
      obs.blinkLeft < LIMITS.blinkOpen && obs.blinkRight < LIMITS.blinkOpen;
    if (closed) eyesClosedSeen = true;
    else if (open && eyesClosedSeen) done = true;
  } else if (poseHolds(step.kind, obs.yaw)) {
    holdSince ??= now;
    const need =
      step.kind === "straight" ? LIMITS.straightHoldMs : LIMITS.turnHoldMs;
    done = now - holdSince >= need;
  } else {
    holdSince = null;
  }

  if (!done)
    return { ...state, hint: null, holdSince, eyesClosedSeen, capture: null };

  const last = state.index === state.steps.length - 1;
  return {
    ...state,
    index: last ? state.index : state.index + 1,
    stepStartedAt: now,
    holdSince: null,
    eyesClosedSeen: false,
    hint: null,
    capture: step.capture ? step.kind : null,
    status: last ? "done" : "running",
  };
}

/** Yaw from MediaPipe face landmarks (normalized x/y), corrected for the frame's aspect. */
export function yawFromLandmarks(
  landmarks: { x: number; y: number }[],
  width: number,
  height: number,
): { yaw: number; eyeDistance: number } {
  const nose = landmarks[1];
  const eyeA = landmarks[33];
  const eyeB = landmarks[263];
  const ax = eyeA.x * width;
  const bx = eyeB.x * width;
  const ay = eyeA.y * height;
  const by = eyeB.y * height;
  const dist = Math.hypot(bx - ax, by - ay);
  if (dist === 0) return { yaw: 0, eyeDistance: 0 };
  // Project the nose onto the eye line: signed offset from the midpoint, in eye distances.
  const ux = (bx - ax) / dist;
  const uy = (by - ay) / dist;
  const offset =
    (nose.x * width - (ax + bx) / 2) * ux +
    (nose.y * height - (ay + by) / 2) * uy;
  // Landmark 33 is on the image's left, so ux > 0 and positive offset = nose toward image right.
  return { yaw: offset / dist, eyeDistance: dist / width };
}

export const PROMPTS: Record<StepKind, string> = {
  straight: "Look straight at the camera",
  blink: "Blink slowly",
  left: "Turn your head to your left",
  right: "Turn your head to your right",
};

export const HINTS: Record<Exclude<Hint, null>, string> = {
  no_face: "Put your face inside the oval",
  multiple_faces: "Only one person, please",
  too_far: "Move a little closer",
  too_close: "Move back a little",
};
