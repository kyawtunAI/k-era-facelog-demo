"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { LivenessCapture } from "@/components/liveness-capture";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ApiError, apiFetch } from "@/lib/api";
import { cn } from "@/lib/utils";

type Employee = {
  id: string;
  full_name: string;
  department: string;
  position: string | null;
};

type ScanResult =
  | { matched: false; reason: string; message: string }
  | {
      matched: true;
      cooldown: true;
      employee: Employee;
      last_event_type: "check_in" | "check_out";
      last_time: string;
    }
  | {
      matched: true;
      cooldown: false;
      employee: Employee;
      event_type: "check_in" | "check_out";
      status: "on_time" | "late" | null;
      time: string;
    };

type Stage = "ready" | "camera" | "sending" | "result" | "failed";

const RESET_SECONDS = 8;

const timeFmt = new Intl.DateTimeFormat("en-GB", {
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "Asia/Yangon",
});
const yangonTime = (iso: string) => timeFmt.format(new Date(iso));

type Tone = "good" | "warn" | "info" | "neutral" | "bad";

const toneClass: Record<Tone, string> = {
  good: "border-emerald-500/40 bg-emerald-500/10",
  warn: "border-amber-500/40 bg-amber-500/10",
  info: "border-sky-500/40 bg-sky-500/10",
  neutral: "",
  bad: "border-destructive/40 bg-destructive/10",
};

function describe(r: ScanResult): {
  tone: Tone;
  title: string;
  detail: string;
} {
  if (!r.matched) {
    return {
      tone: "bad",
      title: "We don't recognize this face",
      detail:
        "If you're new, register first. If you are registered, try again with better light.",
    };
  }
  const name = r.employee.full_name;
  if (r.cooldown) {
    const what = r.last_event_type === "check_in" ? "check-in" : "check-out";
    return {
      tone: "neutral",
      title: `Already recorded, ${name}`,
      detail: `Your ${what} at ${yangonTime(r.last_time)} is saved. Scan again after a minute to ${
        r.last_event_type === "check_in" ? "check out" : "update your check-out"
      }.`,
    };
  }
  const at = yangonTime(r.time);
  if (r.event_type === "check_out") {
    return {
      tone: "info",
      title: `Goodbye, ${name}! 👋`,
      detail: `Checked out at ${at}.`,
    };
  }
  if (r.status === "late") {
    return {
      tone: "warn",
      title: `Welcome, ${name}`,
      detail: `Checked in at ${at}. Late today.`,
    };
  }
  return {
    tone: "good",
    title: `Good morning, ${name}! ✓`,
    detail: `Checked in at ${at}. On time.`,
  };
}

export default function ScanPage() {
  const [stage, setStage] = useState<Stage>("ready");
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<ScanResult | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [countdown, setCountdown] = useState(RESET_SECONDS);

  // Kiosk style: after a result, go back to "ready" for the next person.
  useEffect(() => {
    if (stage !== "result") return;
    const started = Date.now();
    const timer = setInterval(() => {
      const left = RESET_SECONDS - Math.floor((Date.now() - started) / 1000);
      if (left <= 0) {
        clearInterval(timer);
        setStage("ready");
        setResult(null);
      } else {
        setCountdown(left);
      }
    }, 250);
    return () => clearInterval(timer);
  }, [stage]);

  function startScan() {
    setResult(null);
    setMessage(null);
    setCountdown(RESET_SECONDS);
    setAttempt((n) => n + 1);
    setStage("camera");
  }

  async function onFrames(frames: Blob[]) {
    setStage("sending");
    const body = new FormData();
    frames.forEach((f, i) => body.append("frames", f, `frame${i}.jpg`));
    try {
      setResult(
        await apiFetch<ScanResult>("/api/scan", { method: "POST", body }),
      );
      setCountdown(RESET_SECONDS);
      setStage("result");
    } catch (err) {
      setMessage(
        err instanceof ApiError
          ? err.message
          : "Something went wrong. Please try again.",
      );
      setStage("failed");
    }
  }

  const shown = result ? describe(result) : null;

  return (
    <main className="mx-auto flex w-full max-w-xl flex-1 flex-col gap-6 px-6 py-10">
      <div className="flex items-center justify-between">
        <Link
          href="/"
          className="text-sm text-muted-foreground hover:underline"
        >
          ← K-Era FaceLog
        </Link>
        <Link
          href="/attendance"
          className="text-sm text-muted-foreground hover:underline"
        >
          Attendance list →
        </Link>
      </div>
      <h1 className="text-3xl font-semibold tracking-tight">Scan</h1>

      {stage === "ready" && (
        <Card>
          <CardHeader>
            <CardTitle>Check in or out</CardTitle>
            <CardDescription>
              Look at the camera and blink. Your first scan today checks you in;
              a later scan checks you out. On time until 09:10 (Yangon time).
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            <Button size="lg" onClick={startScan}>
              Start scan
            </Button>
            <Button
              size="lg"
              variant="outline"
              nativeButton={false}
              render={<Link href="/register" />}
            >
              Not registered yet?
            </Button>
          </CardContent>
        </Card>
      )}

      {stage === "camera" && (
        <div className="flex flex-col items-center">
          <LivenessCapture key={attempt} mode="scan" onComplete={onFrames} />
        </div>
      )}

      {stage === "sending" && <p className="text-lg">Recognizing…</p>}

      {stage === "result" && shown && result && (
        <Card className={cn("border", toneClass[shown.tone])} role="status">
          <CardHeader>
            <CardTitle className="text-2xl">{shown.title}</CardTitle>
            <CardDescription className="text-base text-foreground/80">
              {shown.detail}
            </CardDescription>
            {result.matched && (
              <p className="text-sm text-muted-foreground">
                {result.employee.department}
              </p>
            )}
          </CardHeader>
          <CardContent className="flex flex-wrap items-center gap-2">
            {!result.matched && (
              <Button nativeButton={false} render={<Link href="/register" />}>
                Register
              </Button>
            )}
            <Button variant="outline" onClick={startScan}>
              Scan again
            </Button>
            <Button
              variant="outline"
              nativeButton={false}
              render={<Link href="/attendance" />}
            >
              Attendance list
            </Button>
            <span className="ml-auto text-sm text-muted-foreground tabular-nums">
              Next person in {countdown}s
            </span>
          </CardContent>
        </Card>
      )}

      {stage === "failed" && (
        <Card className={cn("border", toneClass.bad)}>
          <CardHeader>
            <CardTitle>That didn&apos;t work</CardTitle>
            <CardDescription>{message}</CardDescription>
          </CardHeader>
          <CardContent>
            <Button onClick={startScan}>Try again</Button>
          </CardContent>
        </Card>
      )}
    </main>
  );
}
