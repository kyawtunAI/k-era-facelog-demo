"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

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
import { ApiError } from "@/lib/api";
import { signInOwner, startDemoSession } from "@/lib/owner-session";

export default function OwnerLoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState<"signin" | "demo" | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function run(kind: "signin" | "demo", action: () => Promise<unknown>) {
    setBusy(kind);
    setError(null);
    try {
      await action();
      router.replace("/owner");
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Something went wrong. Please try again.",
      );
      setBusy(null);
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center gap-6 px-6 py-16">
      <Link href="/" className="text-sm text-muted-foreground hover:underline">
        ← K-Era FaceLog
      </Link>

      <Card>
        <CardHeader>
          <CardTitle>Owner sign-in</CardTitle>
          <CardDescription>
            Dashboard and AI assistant for the company owner.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            className="flex flex-col gap-4"
            onSubmit={(e) => {
              e.preventDefault();
              run("signin", () => signInOwner(email.trim(), password));
            }}
          >
            <div className="flex flex-col gap-2">
              <Label htmlFor="email">Email</Label>
              <Input
                id="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div className="flex flex-col gap-2">
              <Label htmlFor="password">Password</Label>
              <Input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
            <Button type="submit" size="lg" disabled={busy !== null}>
              {busy === "signin" ? "Signing in…" : "Sign in"}
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Just looking?</CardTitle>
          <CardDescription>
            Try the owner view with sample data. No account needed. You can look
            and ask the AI, but not delete anything. The session lasts 2 hours.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Button
            variant="outline"
            size="lg"
            className="w-full"
            disabled={busy !== null}
            onClick={() => run("demo", startDemoSession)}
          >
            {busy === "demo" ? "Opening…" : "Try owner view"}
          </Button>
        </CardContent>
      </Card>
    </main>
  );
}
