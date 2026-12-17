"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ApiError, apiFetch } from "@/lib/api";
import { cn } from "@/lib/utils";

type Status = "on_time" | "late" | "not_arrived";

type Row = {
  full_name: string;
  department: string;
  check_in: string | null;
  check_out: string | null;
  status: Status;
  is_sample: boolean;
};

type Today = {
  date: string;
  timezone: string;
  summary: {
    registered: number;
    present: number;
    on_time: number;
    late: number;
    not_arrived: number;
    checked_out: number;
  };
  rows: Row[];
};

const REFRESH_MS = 30_000;

const timeFmt = new Intl.DateTimeFormat("en-GB", {
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "Asia/Yangon",
});
const dateFmt = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "full",
  timeZone: "UTC",
});

const STATUS: Record<Status, { label: string; className: string }> = {
  on_time: {
    label: "On time",
    className: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300",
  },
  late: {
    label: "Late",
    className: "bg-amber-500/15 text-amber-700 dark:text-amber-300",
  },
  not_arrived: {
    label: "Not arrived",
    className: "bg-muted text-muted-foreground",
  },
};

const ORDER: Record<Status, number> = { on_time: 0, late: 0, not_arrived: 1 };

export default function AttendancePage() {
  const [data, setData] = useState<Today | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showSamples, setShowSamples] = useState(true);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await apiFetch<Today>("/api/attendance/today"));
      setUpdatedAt(new Date());
      setError(null);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Couldn't load the list.",
      );
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial fetch
    load();
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") load();
    }, REFRESH_MS);
    const onVisible = () => document.visibilityState === "visible" && load();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [load]);

  const rows = useMemo(() => {
    const list = (data?.rows ?? []).filter((r) => showSamples || !r.is_sample);
    return [...list].sort(
      (a, b) =>
        ORDER[a.status] - ORDER[b.status] ||
        (a.check_in ?? "").localeCompare(b.check_in ?? "") ||
        a.full_name.localeCompare(b.full_name),
    );
  }, [data, showSamples]);

  const realCount = data?.rows.filter((r) => !r.is_sample).length ?? 0;

  return (
    <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-6 px-6 py-10">
      <div className="flex items-center justify-between">
        <Link
          href="/"
          className="text-sm text-muted-foreground hover:underline"
        >
          ← K-Era FaceLog
        </Link>
        <Link
          href="/scan"
          className="text-sm text-muted-foreground hover:underline"
        >
          Scan →
        </Link>
      </div>

      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-3xl font-semibold tracking-tight">
            Today&apos;s attendance
          </h1>
          <p className="text-sm text-muted-foreground">
            {data ? dateFmt.format(new Date(`${data.date}T00:00:00Z`)) : "…"} ·
            Yangon time · on time until 09:10
          </p>
        </div>
        <Button
          variant="outline"
          nativeButton={false}
          render={<Link href="/attendance/remove" />}
        >
          🗑 Remove my data
        </Button>
      </header>

      {data && (
        <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[
            ["Present", data.summary.present, `of ${data.summary.registered}`],
            ["On time", data.summary.on_time, ""],
            ["Late", data.summary.late, ""],
            ["Not arrived", data.summary.not_arrived, ""],
          ].map(([label, value, extra]) => (
            <div key={label} className="rounded-lg border p-3">
              <dt className="text-xs text-muted-foreground">{label}</dt>
              <dd className="text-2xl font-semibold tabular-nums">
                {value}{" "}
                <span className="text-sm font-normal text-muted-foreground">
                  {extra}
                </span>
              </dd>
            </div>
          ))}
        </dl>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-muted-foreground">
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            className="size-4 accent-primary"
            checked={showSamples}
            onChange={(e) => setShowSamples(e.target.checked)}
          />
          Show sample company ({(data?.rows.length ?? 0) - realCount} people)
        </label>
        <span aria-live="polite">
          {updatedAt
            ? `Updated ${timeFmt.format(updatedAt)} · refreshes every 30 s`
            : "Loading…"}
        </span>
      </div>

      {error && (
        <p role="alert" className="text-destructive">
          {error}{" "}
          <button className="underline" onClick={load}>
            Retry
          </button>
        </p>
      )}

      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-sm">
          <thead className="bg-muted/50 text-left text-muted-foreground">
            <tr>
              <th className="px-3 py-2 font-medium">Name</th>
              <th className="px-3 py-2 font-medium">Department</th>
              <th className="px-3 py-2 font-medium">In</th>
              <th className="px-3 py-2 font-medium">Out</th>
              <th className="px-3 py-2 font-medium">Status</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr
                key={`${r.full_name}-${r.department}-${r.is_sample}`}
                className="border-t"
              >
                <td className="px-3 py-2">
                  <span className="font-medium">{r.full_name}</span>
                  {r.is_sample && (
                    <Badge variant="outline" className="ml-2 text-[10px]">
                      Sample
                    </Badge>
                  )}
                </td>
                <td className="px-3 py-2">{r.department}</td>
                <td className="px-3 py-2 tabular-nums">
                  {r.check_in ? timeFmt.format(new Date(r.check_in)) : "–"}
                </td>
                <td className="px-3 py-2 tabular-nums">
                  {r.check_out ? timeFmt.format(new Date(r.check_out)) : "–"}
                </td>
                <td className="px-3 py-2">
                  <span
                    className={cn(
                      "rounded-full px-2 py-0.5 text-xs font-medium",
                      STATUS[r.status].className,
                    )}
                  >
                    {STATUS[r.status].label}
                  </span>
                </td>
              </tr>
            ))}
            {data && rows.length === 0 && (
              <tr>
                <td
                  colSpan={5}
                  className="px-3 py-8 text-center text-muted-foreground"
                >
                  Nobody registered yet.{" "}
                  <Link href="/register" className="underline">
                    Register
                  </Link>
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <p className="text-xs text-muted-foreground">
        This list is public and read-only: names, departments and times only.
        Photos and phone numbers are visible to the owner only.
        &quot;Sample&quot; rows are a made-up company so the demo never looks
        empty.
      </p>
    </main>
  );
}
