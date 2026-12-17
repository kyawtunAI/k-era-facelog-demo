import assert from "node:assert/strict";
import { test } from "node:test";

import {
  LIMITS,
  type LivenessState,
  type Observation,
  advance,
  planSteps,
  start,
  yawFromLandmarks,
} from "./liveness.ts";

const face = (o: Partial<Observation> = {}): Observation => ({
  faces: 1,
  yaw: 0,
  blinkLeft: 0,
  blinkRight: 0,
  eyeDistance: 0.2,
  ...o,
});

/** Feed the same observation every 50 ms for `ms`; collect captures. */
function hold(
  s: LivenessState,
  obs: Observation,
  ms: number,
  t: { now: number },
  caps: string[],
) {
  for (let i = 0; i <= ms; i += 50) {
    t.now += 50;
    s = advance(s, obs, t.now);
    if (s.capture) caps.push(s.capture);
  }
  return s;
}

function blink(s: LivenessState, t: { now: number }, caps: string[]) {
  s = hold(s, face({ blinkLeft: 0.8, blinkRight: 0.7 }), 100, t, caps);
  return hold(s, face(), 100, t, caps);
}

test("register plan: straight, blink, both turns in random order, straight", () => {
  const a = planSteps("register", () => 0.1).map((s) => s.kind);
  const b = planSteps("register", () => 0.9).map((s) => s.kind);
  assert.deepEqual(a, ["straight", "blink", "left", "right", "straight"]);
  assert.deepEqual(b, ["straight", "blink", "right", "left", "straight"]);
});

test("register completes with 4 captures", () => {
  const t = { now: 0 };
  const caps: string[] = [];
  let s = start("register", 0, () => 0.1);
  s = hold(s, face(), 600, t, caps);
  s = blink(s, t, caps);
  s = hold(s, face({ yaw: 0.35 }), 200, t, caps);
  s = hold(s, face({ yaw: -0.35 }), 200, t, caps);
  s = hold(s, face(), 600, t, caps);
  assert.equal(s.status, "done");
  assert.deepEqual(caps, ["straight", "left", "right", "straight"]);
});

test("scan completes with 2 captures", () => {
  const t = { now: 0 };
  const caps: string[] = [];
  let s = start("scan", 0);
  s = hold(s, face(), 600, t, caps);
  s = blink(s, t, caps);
  s = hold(s, face(), 600, t, caps);
  assert.equal(s.status, "done");
  assert.deepEqual(caps, ["straight", "straight"]);
});

test("a photo (eyes never close) never passes the blink step", () => {
  const t = { now: 0 };
  let s = start("scan", 0);
  s = hold(s, face(), 600, t, []);
  s = hold(s, face({ blinkLeft: 0.3, blinkRight: 0.3 }), 5000, t, []);
  assert.equal(s.steps[s.index].kind, "blink");
  assert.equal(s.status, "running");
});

test("opening eyes without closing first is not a blink", () => {
  const t = { now: 0 };
  let s = start("scan", 0);
  s = hold(s, face(), 600, t, []);
  s = hold(s, face(), 1000, t, []);
  assert.equal(s.steps[s.index].kind, "blink");
});

test("turning the wrong way does not count", () => {
  const t = { now: 0 };
  let s = start("register", 0, () => 0.1); // left first
  s = hold(s, face(), 600, t, []);
  s = blink(s, t, []);
  s = hold(s, face({ yaw: -0.4 }), 1000, t, []);
  assert.equal(s.steps[s.index].kind, "left");
});

test("a small turn is not enough", () => {
  const t = { now: 0 };
  let s = start("register", 0, () => 0.1);
  s = hold(s, face(), 600, t, []);
  s = blink(s, t, []);
  s = hold(s, face({ yaw: LIMITS.turnYaw - 0.05 }), 1000, t, []);
  assert.equal(s.steps[s.index].kind, "left");
});

test("looking straight must be held, and a second face resets the hold", () => {
  const t = { now: 0 };
  const caps: string[] = [];
  let s = start("scan", 0);
  s = hold(s, face(), 300, t, caps);
  s = hold(s, face({ faces: 2 }), 50, t, caps);
  assert.equal(s.hint, "multiple_faces");
  s = hold(s, face(), 300, t, caps);
  assert.deepEqual(caps, []);
  s = hold(s, face(), 300, t, caps);
  assert.deepEqual(caps, ["straight"]);
});

test("hints for no face, too far, too close", () => {
  const s = start("scan", 0);
  assert.equal(advance(s, face({ faces: 0 }), 10).hint, "no_face");
  assert.equal(advance(s, face({ eyeDistance: 0.05 }), 10).hint, "too_far");
  assert.equal(advance(s, face({ eyeDistance: 0.6 }), 10).hint, "too_close");
});

test("times out", () => {
  const s = start("scan", 0);
  assert.equal(advance(s, face(), LIMITS.timeoutMs + 1).status, "timeout");
});

test("yaw from landmarks: sign and aspect correction", () => {
  const lm = Array.from({ length: 300 }, () => ({ x: 0.5, y: 0.5 }));
  lm[33] = { x: 0.4, y: 0.4 };
  lm[263] = { x: 0.6, y: 0.4 };
  lm[1] = { x: 0.5, y: 0.5 };
  const straight = yawFromLandmarks(lm, 640, 480);
  assert.ok(Math.abs(straight.yaw) < 1e-9);
  assert.ok(Math.abs(straight.eyeDistance - 0.2) < 1e-9);
  lm[1] = { x: 0.56, y: 0.5 }; // nose toward image right
  assert.ok(yawFromLandmarks(lm, 640, 480).yaw > 0.25);
});
