"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { type Me, getMe, signOut } from "@/lib/owner-session";

export default function OwnerPage() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getMe()
      .then((who) => (who ? setMe(who) : router.replace("/owner/login")))
      .catch(() =>
        setError("Couldn't check your session. Please sign in again."),
      );
  }, [router]);

  if (error) {
    return (
      <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-4 px-6 py-16">
        <p className="text-destructive">{error}</p>
        <Link href="/owner/login" className="underline">
          Go to sign-in
        </Link>
      </main>
    );
  }

  if (!me) {
    return (
      <main className="mx-auto flex w-full max-w-3xl flex-1 px-6 py-16 text-muted-foreground">
        Checking your session…
      </main>
    );
  }

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-6 py-16">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-3xl font-semibold tracking-tight">Owner view</h1>
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            {me.role === "owner" ? (
              <>
                <Badge>Owner</Badge> {me.email}
              </>
            ) : (
              <>
                <Badge variant="secondary">Demo viewer</Badge> view only,
                deleting is disabled
              </>
            )}
          </p>
        </div>
        <Button
          variant="outline"
          onClick={async () => {
            await signOut();
            router.replace("/owner/login");
          }}
        >
          Sign out
        </Button>
      </header>

      <div className="grid gap-4 sm:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Dashboard</CardTitle>
            <CardDescription>
              Who is in, late or not arrived, with history. Coming in step 12.
            </CardDescription>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>AI assistant</CardTitle>
            <CardDescription>
              Ask about attendance in English or Burmese. Coming in step 13.
            </CardDescription>
          </CardHeader>
        </Card>
      </div>
    </main>
  );
}
