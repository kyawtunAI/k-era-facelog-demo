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
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, apiFetch } from "@/lib/api";
import { formatDate } from "@/lib/time";

type Stage =
  | "intro"
  | "camera"
  | "checking"
  | "form"
  | "saving"
  | "done"
  | "duplicate"
  | "failed";

type Registered = {
  employee: {
    id: string;
    full_name: string;
    department: string;
    position: string | null;
  };
  expires_at: string | null;
};

const FALLBACK_DEPARTMENTS = [
  "Engineering",
  "Sales",
  "Marketing",
  "HR",
  "Finance",
  "Operations",
  "Other",
];

function framesForm(frames: Blob[]): FormData {
  const body = new FormData();
  frames.forEach((f, i) => body.append("frames", f, `frame${i}.jpg`));
  return body;
}

function deletionDate(iso: string | null): string {
  return iso ? formatDate(iso) : "in 7 days";
}

export default function RegisterPage() {
  const [stage, setStage] = useState<Stage>("intro");
  const [attempt, setAttempt] = useState(0);
  const [consent, setConsent] = useState(false);
  const [frames, setFrames] = useState<Blob[] | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [departments, setDepartments] =
    useState<string[]>(FALLBACK_DEPARTMENTS);
  const [form, setForm] = useState({
    full_name: "",
    department: "",
    position: "",
    phone: "",
  });
  const [fieldError, setFieldError] = useState<{
    field: string;
    message: string;
  } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [duplicateOf, setDuplicateOf] = useState<string | null>(null);
  const [result, setResult] = useState<Registered | null>(null);

  useEffect(() => {
    apiFetch<{ departments: string[] }>("/api/config")
      .then((c) => setDepartments(c.departments))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!frames?.length) return;
    const url = URL.createObjectURL(frames[0]);
    // eslint-disable-next-line react-hooks/set-state-in-effect -- object URL needs cleanup
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [frames]);

  function handleError(err: unknown) {
    if (err instanceof ApiError && err.reason === "duplicate_face") {
      setDuplicateOf((err.extra?.duplicate_of as string) ?? null);
      setStage("duplicate");
      return;
    }
    setMessage(
      err instanceof ApiError
        ? err.message
        : "Something went wrong. Please try again.",
    );
    setStage("failed");
  }

  async function onFrames(captured: Blob[]) {
    setFrames(captured);
    setStage("checking");
    try {
      await apiFetch("/api/faces/check", {
        method: "POST",
        body: framesForm(captured),
      });
      setStage("form");
    } catch (err) {
      handleError(err);
    }
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!frames) return;
    setFieldError(null);
    setStage("saving");
    const body = framesForm(frames);
    body.append("full_name", form.full_name);
    body.append("department", form.department);
    if (form.position.trim()) body.append("position", form.position);
    if (form.phone.trim()) body.append("phone", form.phone);
    body.append("consent", String(consent));
    try {
      setResult(
        await apiFetch<Registered>("/api/register", { method: "POST", body }),
      );
      setStage("done");
    } catch (err) {
      if (
        err instanceof ApiError &&
        err.reason === "invalid_field" &&
        err.extra?.field
      ) {
        setFieldError({ field: String(err.extra.field), message: err.message });
        setStage("form");
        return;
      }
      handleError(err);
    }
  }

  function tryAgain() {
    setFrames(null);
    setMessage(null);
    setAttempt((n) => n + 1);
    setStage("camera");
  }

  const errorFor = (field: string) =>
    fieldError?.field === field ? (
      <p role="alert" className="text-sm text-destructive">
        {fieldError.message}
      </p>
    ) : null;

  return (
    <main className="mx-auto flex w-full max-w-xl flex-1 flex-col gap-6 px-6 py-10">
      <Link href="/" className="text-sm text-muted-foreground hover:underline">
        ← K-Era FaceLog
      </Link>
      <h1 className="text-3xl font-semibold tracking-tight">Register</h1>

      {stage === "intro" && (
        <Card>
          <CardHeader>
            <CardTitle>How it works</CardTitle>
            <CardDescription>
              1. A short camera check: look straight, blink, turn your head left
              and right.
              <br />
              2. Fill in your name and department.
              <br />
              3. Then scan your face once a day to check in.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <label className="flex items-start gap-3 rounded-lg border p-3 text-sm">
              <input
                type="checkbox"
                className="mt-0.5 size-4 accent-primary"
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
              />
              <span>
                I agree that this demo stores my <b>face vector</b> (128
                numbers, not a photo of me), a <b>small face thumbnail</b> and
                the <b>info I enter</b>. Everything is deleted automatically
                after 7 days, or right away when I use <i>Remove my data</i>. No
                video is recorded.{" "}
                <Link href="/privacy" target="_blank" className="underline">
                  Privacy details
                </Link>
              </span>
            </label>
            <Button
              size="lg"
              disabled={!consent}
              onClick={() => setStage("camera")}
            >
              Start camera
            </Button>
          </CardContent>
        </Card>
      )}

      {stage === "camera" && (
        <div className="flex flex-col items-center gap-3">
          <LivenessCapture
            key={attempt}
            mode="register"
            onComplete={onFrames}
          />
        </div>
      )}

      {stage === "checking" && <p className="text-lg">Checking your face…</p>}

      {(stage === "form" || stage === "saving") && (
        <Card>
          <CardHeader className="flex flex-row items-center gap-4">
            {preview && (
              // eslint-disable-next-line @next/next/no-img-element -- local blob preview
              <img
                src={preview}
                alt="Your capture"
                className="size-16 rounded-full object-cover"
              />
            )}
            <div className="flex flex-col gap-1">
              <CardTitle>Face check passed ✓</CardTitle>
              <CardDescription>Now tell us who you are.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <form className="flex flex-col gap-4" onSubmit={save}>
              <div className="flex flex-col gap-2">
                <Label htmlFor="full_name">Full name</Label>
                <Input
                  id="full_name"
                  required
                  maxLength={80}
                  autoComplete="name"
                  value={form.full_name}
                  onChange={(e) =>
                    setForm({ ...form, full_name: e.target.value })
                  }
                />
                {errorFor("full name")}
              </div>
              <div className="flex flex-col gap-2">
                <Label htmlFor="department">Department</Label>
                <select
                  id="department"
                  required
                  className="h-9 rounded-md border bg-background px-2 text-sm"
                  value={form.department}
                  onChange={(e) =>
                    setForm({ ...form, department: e.target.value })
                  }
                >
                  <option value="" disabled>
                    Choose…
                  </option>
                  {departments.map((d) => (
                    <option key={d}>{d}</option>
                  ))}
                </select>
                {errorFor("department")}
              </div>
              <div className="flex flex-col gap-2">
                <Label htmlFor="position">
                  Position{" "}
                  <span className="text-muted-foreground">(optional)</span>
                </Label>
                <Input
                  id="position"
                  maxLength={60}
                  value={form.position}
                  onChange={(e) =>
                    setForm({ ...form, position: e.target.value })
                  }
                />
                {errorFor("position")}
              </div>
              <div className="flex flex-col gap-2">
                <Label htmlFor="phone">
                  Phone{" "}
                  <span className="text-muted-foreground">
                    (optional, owner only)
                  </span>
                </Label>
                <Input
                  id="phone"
                  type="tel"
                  maxLength={30}
                  autoComplete="tel"
                  value={form.phone}
                  onChange={(e) => setForm({ ...form, phone: e.target.value })}
                />
                {errorFor("phone")}
              </div>
              <Button type="submit" size="lg" disabled={stage === "saving"}>
                {stage === "saving" ? "Saving…" : "Register"}
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      {stage === "done" && result && (
        <Card>
          <CardHeader>
            <CardTitle className="text-2xl">
              Welcome, {result.employee.full_name}! 🎉
            </CardTitle>
            <CardDescription>
              You&apos;re registered in {result.employee.department}. Your data
              will be deleted automatically on {deletionDate(result.expires_at)}
              .
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            <Button nativeButton={false} render={<Link href="/scan" />}>
              Scan to check in
            </Button>
            <Button
              variant="outline"
              nativeButton={false}
              render={<Link href="/attendance" />}
            >
              Attendance list
            </Button>
          </CardContent>
        </Card>
      )}

      {stage === "duplicate" && (
        <Card>
          <CardHeader>
            <CardTitle>Already registered</CardTitle>
            <CardDescription>
              This face is already registered
              {duplicateOf ? (
                <>
                  {" "}
                  as <b>{duplicateOf}</b>
                </>
              ) : null}
              . Scan to check in, or remove your data first if you want to
              register again.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            <Button nativeButton={false} render={<Link href="/scan" />}>
              Scan
            </Button>
            <Button
              variant="outline"
              nativeButton={false}
              render={<Link href="/attendance/remove" />}
            >
              Remove my data
            </Button>
          </CardContent>
        </Card>
      )}

      {stage === "failed" && (
        <Card>
          <CardHeader>
            <CardTitle>That didn&apos;t work</CardTitle>
            <CardDescription>{message}</CardDescription>
          </CardHeader>
          <CardContent>
            <Button onClick={tryAgain}>Try again</Button>
          </CardContent>
        </Card>
      )}
    </main>
  );
}
