import Link from "next/link";

import { BackendStatus } from "@/components/backend-status";
import {
  Card,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

// Pages from steps after this one show a "coming soon" note.
const BUILT_UP_TO = 11;

const pages = [
  {
    href: "/register",
    title: "Register",
    description: "Liveness video (blink + head turn), then fill in your info.",
    step: 9,
  },
  {
    href: "/scan",
    title: "Scan",
    description: "Scan your face to check in.",
    step: 10,
  },
  {
    href: "/attendance",
    title: "Attendance",
    description: "Today's attendance list. Remove your face data any time.",
    step: 11,
  },
  {
    href: "/owner",
    title: "Owner view",
    description:
      "Dashboard and AI assistant (sign in, or try as a demo viewer).",
    step: 12,
  },
];

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-8 px-6 py-16">
      <header className="flex flex-col gap-3">
        <p className="text-sm font-medium text-muted-foreground">Demo</p>
        <h1 className="text-4xl font-semibold tracking-tight">K-Era FaceLog</h1>
        <p className="text-lg text-muted-foreground">
          Face-recognition attendance with a liveness check. Register once, scan
          to check in, and see yourself on the attendance list.
        </p>
      </header>

      <div className="grid gap-4 sm:grid-cols-2">
        {pages.map((p) => (
          <Link key={p.href} href={p.href} className="group">
            <Card className="h-full transition-colors group-hover:bg-muted/50">
              <CardHeader>
                <CardTitle>{p.title}</CardTitle>
                <CardDescription>{p.description}</CardDescription>
                {p.step > BUILT_UP_TO && (
                  <p className="pt-2 text-xs text-muted-foreground">
                    Coming in step {p.step}
                  </p>
                )}
              </CardHeader>
            </Card>
          </Link>
        ))}
      </div>

      <footer className="mt-auto flex flex-col gap-2 text-sm text-muted-foreground">
        <BackendStatus />
        <p>
          Demo data (face vector, thumbnail, info) is deleted automatically
          after 7 days. No video is stored.
        </p>
      </footer>
    </main>
  );
}
