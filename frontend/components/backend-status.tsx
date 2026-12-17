"use client";

import { useEffect, useState } from "react";

type Health = {
  ok: boolean;
  models: boolean;
  supabase: boolean;
  version: string;
};

/** Small status line that calls /api/health through the Next.js rewrite. */
export function BackendStatus() {
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    fetch("/api/health")
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then(setHealth)
      .catch(() => setError(true));
  }, []);

  const color = error
    ? "bg-red-500"
    : health?.ok
      ? "bg-green-500"
      : "bg-amber-500";
  const text = error
    ? "Backend unreachable"
    : health
      ? `Backend v${health.version} · models ${health.models ? "loaded" : "missing"} · database ${
          health.supabase ? "connected" : "unreachable"
        }`
      : "Checking backend…";

  return (
    <p className="flex items-center gap-2">
      <span
        className={`inline-block size-2 rounded-full ${color}`}
        aria-hidden
      />
      {text}
    </p>
  );
}
