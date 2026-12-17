"use client";

import Link from "next/link";
import { useState } from "react";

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

type Identified = {
  employee: {
    id: string;
    full_name: string;
    department: string;
    position: string | null;
  };
  delete_token: string;
};

type Stage =
  | "intro"
  | "camera"
  | "checking"
  | "confirm"
  | "deleting"
  | "deleted"
  | "unknown"
  | "failed";

/**
 * Remove my data: prove it's you with a face scan, confirm, and everything is deleted
 * (face vector, thumbnail, info, attendance). The delete token is valid for 2 minutes.
 */
export default function RemoveMyDataPage() {
  const [stage, setStage] = useState<Stage>("intro");
  const [attempt, setAttempt] = useState(0);
  const [me, setMe] = useState<Identified | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  function startCamera() {
    setMe(null);
    setMessage(null);
    setAttempt((n) => n + 1);
    setStage("camera");
  }

  async function onFrames(frames: Blob[]) {
    setStage("checking");
    const body = new FormData();
    frames.forEach((f, i) => body.append("frames", f, `frame${i}.jpg`));
    try {
      setMe(
        await apiFetch<Identified>("/api/me/identify", {
          method: "POST",
          body,
        }),
      );
      setStage("confirm");
    } catch (err) {
      if (err instanceof ApiError && err.reason === "unknown_face") {
        setStage("unknown");
        return;
      }
      setMessage(
        err instanceof ApiError
          ? err.message
          : "Something went wrong. Please try again.",
      );
      setStage("failed");
    }
  }

  async function deleteEverything() {
    if (!me) return;
    setStage("deleting");
    try {
      await apiFetch("/api/me", {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ delete_token: me.delete_token }),
      });
      setStage("deleted");
    } catch (err) {
      setMessage(
        err instanceof ApiError
          ? err.message
          : "Something went wrong. Please try again.",
      );
      setStage("failed");
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-xl flex-1 flex-col gap-6 px-6 py-10">
      <Link
        href="/attendance"
        className="text-sm text-muted-foreground hover:underline"
      >
        ← Attendance list
      </Link>
      <h1 className="text-3xl font-semibold tracking-tight">Remove my data</h1>

      {stage === "intro" && (
        <Card>
          <CardHeader>
            <CardTitle>Delete everything about you</CardTitle>
            <CardDescription>
              Scan your face so we know it&apos;s really you. Then we delete
              your face vector, thumbnail, name and details, and all your
              attendance records. This can&apos;t be undone. (Your data is also
              deleted automatically after 7 days.)
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button size="lg" onClick={startCamera}>
              Scan my face
            </Button>
          </CardContent>
        </Card>
      )}

      {stage === "camera" && (
        <div className="flex flex-col items-center">
          <LivenessCapture key={attempt} mode="scan" onComplete={onFrames} />
        </div>
      )}

      {stage === "checking" && <p className="text-lg">Finding you…</p>}

      {(stage === "confirm" || stage === "deleting") && me && (
        <Card className="border border-destructive/40">
          <CardHeader>
            <CardTitle>This is you: {me.employee.full_name}</CardTitle>
            <CardDescription>
              {me.employee.department}
              {me.employee.position ? ` · ${me.employee.position}` : ""}. Delete
              all your data now? Please confirm within 2 minutes.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            <Button
              variant="destructive"
              disabled={stage === "deleting"}
              onClick={deleteEverything}
            >
              {stage === "deleting" ? "Deleting…" : "Yes, delete everything"}
            </Button>
            <Button
              variant="outline"
              disabled={stage === "deleting"}
              nativeButton={false}
              render={<Link href="/attendance" />}
            >
              Cancel
            </Button>
            <Button
              variant="ghost"
              disabled={stage === "deleting"}
              onClick={startCamera}
            >
              That&apos;s not me
            </Button>
          </CardContent>
        </Card>
      )}

      {stage === "deleted" && (
        <Card>
          <CardHeader>
            <CardTitle>Deleted ✓</CardTitle>
            <CardDescription>
              Your face data, thumbnail, details and attendance are gone. Thanks
              for trying the demo!
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            <Button nativeButton={false} render={<Link href="/" />}>
              Home
            </Button>
            <Button
              variant="outline"
              nativeButton={false}
              render={<Link href="/register" />}
            >
              Register again
            </Button>
          </CardContent>
        </Card>
      )}

      {stage === "unknown" && (
        <Card>
          <CardHeader>
            <CardTitle>No data found for this face</CardTitle>
            <CardDescription>
              We couldn&apos;t match your face to anyone registered, so
              there&apos;s nothing to delete. If you are registered, try again
              with better light.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button onClick={startCamera}>Try again</Button>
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
            <Button onClick={startCamera}>Try again</Button>
          </CardContent>
        </Card>
      )}
    </main>
  );
}
