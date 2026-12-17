"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import {
  type LivenessDebug,
  LivenessCapture,
} from "@/components/liveness-capture";
import { Button } from "@/components/ui/button";
import { ApiError, apiFetch } from "@/lib/api";
import type { Mode } from "@/lib/liveness";

/** Debug page for the liveness component. Nothing is saved: the server check only reads. */
export default function LivenessTestPage() {
  const [mode, setMode] = useState<Mode>("register");
  const [attempt, setAttempt] = useState(0);
  const [debug, setDebug] = useState<LivenessDebug | null>(null);
  const [frames, setFrames] = useState<Blob[] | null>(null);
  const [urls, setUrls] = useState<string[]>([]);
  const [server, setServer] = useState<string | null>(null);

  useEffect(() => {
    if (!frames) return;
    const made = frames.map((f) => URL.createObjectURL(f));
    // eslint-disable-next-line react-hooks/set-state-in-effect -- object URLs need cleanup
    setUrls(made);
    return () => made.forEach((u) => URL.revokeObjectURL(u));
  }, [frames]);

  const restart = (next: Mode = mode) => {
    setMode(next);
    setFrames(null);
    setServer(null);
    setAttempt((n) => n + 1);
  };

  async function checkWithServer() {
    if (!frames) return;
    setServer("Checking…");
    const body = new FormData();
    frames.forEach((f, i) => body.append("frames", f, `frame${i}.jpg`));
    try {
      await apiFetch("/api/faces/check", { method: "POST", body });
      setServer("✓ Server: live face, not registered yet");
    } catch (err) {
      setServer(
        err instanceof ApiError
          ? `✗ Server: ${err.reason}: ${err.message}`
          : "✗ Error",
      );
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-6 py-10">
      <Link href="/" className="text-sm text-muted-foreground hover:underline">
        ← K-Era FaceLog
      </Link>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight">Liveness test</h1>
        <div className="flex gap-2">
          {(["register", "scan"] as const).map((m) => (
            <Button
              key={m}
              variant={m === mode ? "default" : "outline"}
              onClick={() => restart(m)}
            >
              {m === "register" ? "Register (blink + turns)" : "Scan (blink)"}
            </Button>
          ))}
        </div>
      </div>

      <div className="grid gap-6 md:grid-cols-[1fr_14rem]">
        {frames ? (
          <div className="flex flex-col gap-4">
            <p className="font-medium">Captured {frames.length} frames</p>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {urls.map((u, i) => (
                // eslint-disable-next-line @next/next/no-img-element -- local blob preview
                <img
                  key={u}
                  src={u}
                  alt={`Frame ${i + 1}`}
                  className="rounded-md"
                />
              ))}
            </div>
            <div className="flex flex-wrap gap-2">
              {mode === "register" && (
                <Button onClick={checkWithServer}>Check with server</Button>
              )}
              <Button variant="outline" onClick={() => restart()}>
                Again
              </Button>
            </div>
            {server && <p className="text-sm">{server}</p>}
          </div>
        ) : (
          <LivenessCapture
            key={`${mode}-${attempt}`}
            mode={mode}
            onComplete={setFrames}
            onDebug={setDebug}
          />
        )}

        <dl className="grid h-fit grid-cols-2 gap-x-3 gap-y-1 rounded-lg border p-3 font-mono text-xs">
          {debug ? (
            <>
              <dt>step</dt>
              <dd>{debug.step}</dd>
              <dt>hint</dt>
              <dd>{debug.hint ?? "–"}</dd>
              <dt>faces</dt>
              <dd>{debug.faces}</dd>
              <dt>yaw</dt>
              <dd>{debug.yaw.toFixed(2)}</dd>
              <dt>blink L</dt>
              <dd>{debug.blinkLeft.toFixed(2)}</dd>
              <dt>blink R</dt>
              <dd>{debug.blinkRight.toFixed(2)}</dd>
              <dt>eye dist</dt>
              <dd>{debug.eyeDistance.toFixed(2)}</dd>
              <dt>fps</dt>
              <dd>{debug.fps}</dd>
            </>
          ) : (
            <dd className="col-span-2 text-muted-foreground">
              Debug values appear here
            </dd>
          )}
        </dl>
      </div>
      <p className="text-xs text-muted-foreground">
        Everything runs in your browser. &quot;Check with server&quot; sends the
        captured frames to the face check, which reads them and saves nothing.
      </p>
    </main>
  );
}
