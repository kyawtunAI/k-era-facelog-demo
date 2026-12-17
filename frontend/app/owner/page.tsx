"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import {
  AttendanceChart,
  type ChartDay,
} from "@/components/owner/attendance-chart";
import { PersonHistory } from "@/components/owner/person-history";
import { PersonPhoto } from "@/components/owner/person-photo";
import {
  type Status,
  STATUS_ORDER,
  StatusPill,
} from "@/components/status-pill";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ApiError } from "@/lib/api";
import { type Me, getMe, ownerFetch, signOut } from "@/lib/owner-session";
import { TIMEZONE_LABEL, formatTime } from "@/lib/time";
import { cn } from "@/lib/utils";

type Person = {
  id: string;
  full_name: string;
  department: string;
  position: string | null;
  is_sample: boolean;
  photo_url: string | null;
  check_in: string | null;
  status: Status;
};

type Dashboard = {
  date: string;
  timezone: string;
  role: Me["role"];
  summary: {
    registered: number;
    present: number;
    on_time: number;
    late: number;
    not_arrived: number;
  };
  people: Person[];
  chart: ChartDay[];
  departments: {
    department: string;
    registered: number;
    present: number;
    late: number;
  }[];
};

const REFRESH_MS = 30_000;

const dateFmt = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "full",
  timeZone: "UTC",
});

function byArrival(a: Person, b: Person) {
  return (
    STATUS_ORDER[a.status] - STATUS_ORDER[b.status] ||
    (a.check_in ?? "").localeCompare(b.check_in ?? "") ||
    a.full_name.localeCompare(b.full_name)
  );
}

export default function OwnerPage() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const [showSample, setShowSample] = useState(true);
  const [selected, setSelected] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await ownerFetch<Dashboard>("/api/owner/dashboard"));
      setUpdatedAt(new Date());
      setError(null);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        await signOut();
        router.replace("/owner/login");
        return;
      }
      setError(
        err instanceof ApiError ? err.message : "Couldn't load the dashboard.",
      );
    }
  }, [router]);

  useEffect(() => {
    getMe()
      .then((who) => {
        if (!who) return router.replace("/owner/login");
        setMe(who);
        load();
      })
      .catch(() =>
        setError("Couldn't check your session. Please sign in again."),
      );
  }, [router, load]);

  useEffect(() => {
    if (!me) return;
    const id = setInterval(() => {
      if (document.visibilityState === "visible") load();
    }, REFRESH_MS);
    return () => clearInterval(id);
  }, [me, load]);

  function choose(id: string) {
    setSelected(id);
    // Narrow screens: the panel sits below the table, so bring it into view.
    if (window.innerWidth < 1024) {
      requestAnimationFrame(() =>
        document
          .getElementById("person-panel")
          ?.scrollIntoView({ behavior: "smooth" }),
      );
    }
  }

  if (!me) {
    return (
      <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-4 px-6 py-16">
        {error ? (
          <>
            <p className="text-destructive">{error}</p>
            <Link href="/owner/login" className="underline">
              Go to sign-in
            </Link>
          </>
        ) : (
          <p className="text-muted-foreground">Checking your session…</p>
        )}
      </main>
    );
  }

  const isOwner = me.role === "owner";
  const people = (data?.people ?? [])
    .filter((p) => showSample || !p.is_sample)
    .sort(byArrival);
  const realCount = (data?.people ?? []).filter((p) => !p.is_sample).length;
  const selectedPerson = data?.people.find((p) => p.id === selected) ?? null;
  const s = data?.summary;

  return (
    <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-6 px-6 py-12">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <Link
            href="/"
            className="text-sm text-muted-foreground hover:underline"
          >
            ← K-Era FaceLog
          </Link>
          <h1 className="text-3xl font-semibold tracking-tight">
            Owner dashboard
          </h1>
          <p className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            {isOwner ? (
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
        <div className="flex gap-2">
          <Button
            variant="outline"
            nativeButton={false}
            render={<Link href="/owner/assistant" />}
          >
            Ask the AI
          </Button>
          <Button
            variant="outline"
            onClick={async () => {
              await signOut();
              router.replace("/owner/login");
            }}
          >
            Sign out
          </Button>
        </div>
      </header>

      <p className="text-sm text-muted-foreground">
        {data ? dateFmt.format(new Date(`${data.date}T00:00:00Z`)) : "…"}
        {` · ${TIMEZONE_LABEL} · on time until 09:10`}
        {updatedAt &&
          ` · updated ${formatTime(updatedAt)}, refreshes every 30 s`}
      </p>

      {error && <p className="text-destructive">{error}</p>}
      {notice && (
        <p
          className="rounded-md border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-sm"
          role="status"
        >
          {notice}
        </p>
      )}

      {/* summary */}
      <section
        className="grid grid-cols-2 gap-3 sm:grid-cols-4"
        aria-label="Today"
      >
        {[
          {
            label: "Present",
            value: s?.present,
            sub: s ? `of ${s.registered}` : "",
          },
          { label: "On time", value: s?.on_time },
          { label: "Late", value: s?.late },
          { label: "Not arrived", value: s?.not_arrived },
        ].map((t) => (
          <Card key={t.label} size="sm">
            <CardContent className="flex flex-col gap-1">
              <span className="text-xs text-muted-foreground">{t.label}</span>
              <span className="text-2xl font-semibold tabular-nums">
                {t.value ?? "–"}
                {t.sub && (
                  <span className="ml-1 text-sm font-normal text-muted-foreground">
                    {t.sub}
                  </span>
                )}
              </span>
            </CardContent>
          </Card>
        ))}
      </section>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        {/* today's people */}
        <section className="flex flex-col gap-3" aria-label="Today's people">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold">Today</h2>
            <label className="flex items-center gap-2 text-sm text-muted-foreground">
              <input
                type="checkbox"
                checked={showSample}
                onChange={(e) => setShowSample(e.target.checked)}
              />
              Show sample company
            </label>
          </div>
          <div className="overflow-x-auto rounded-lg border">
            <table className="w-full text-sm">
              <thead className="bg-muted/50 text-left text-muted-foreground">
                <tr>
                  <th className="px-3 py-2 font-medium">Name</th>
                  <th className="px-3 py-2 font-medium">Department</th>
                  <th className="px-3 py-2 font-medium">Check-in</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                </tr>
              </thead>
              <tbody>
                {people.map((p) => (
                  <tr
                    key={p.id}
                    onClick={() => choose(p.id)}
                    className={cn(
                      "cursor-pointer border-t hover:bg-muted/40",
                      selected === p.id && "bg-muted/60",
                    )}
                  >
                    <td className="px-3 py-2">
                      <button
                        className="flex items-center gap-2 text-left"
                        onClick={(e) => {
                          e.stopPropagation();
                          choose(p.id);
                        }}
                      >
                        <PersonPhoto
                          name={p.full_name}
                          url={p.photo_url}
                          size={32}
                        />
                        <span className="flex flex-col">
                          <span className="font-medium">
                            {p.full_name}
                            {p.is_sample && (
                              <Badge
                                variant="outline"
                                className="ml-2 text-[10px]"
                              >
                                Sample
                              </Badge>
                            )}
                          </span>
                          {p.position && (
                            <span className="text-xs text-muted-foreground">
                              {p.position}
                            </span>
                          )}
                        </span>
                      </button>
                    </td>
                    <td className="px-3 py-2">{p.department}</td>
                    <td className="px-3 py-2 tabular-nums">
                      {p.check_in ? formatTime(p.check_in) : "–"}
                    </td>
                    <td className="px-3 py-2">
                      <StatusPill status={p.status} />
                    </td>
                  </tr>
                ))}
                {data && people.length === 0 && (
                  <tr>
                    <td
                      colSpan={4}
                      className="px-3 py-8 text-center text-muted-foreground"
                    >
                      {showSample
                        ? "Nobody registered yet."
                        : "No real users registered right now."}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-muted-foreground">
            Click a person to see their last 7 days.
          </p>
        </section>

        {/* side column: selected person, or the chart and departments */}
        <aside className="flex flex-col gap-6">
          {selected && (
            <div id="person-panel" className="scroll-mt-4">
              <PersonHistory
                key={selected}
                employeeId={selected}
                photoUrl={selectedPerson?.photo_url ?? null}
                canDelete={isOwner}
                onClose={() => setSelected(null)}
                onDeleted={(name) => {
                  setSelected(null);
                  setNotice(
                    `${name} was removed: face data, details, attendance and photo.`,
                  );
                  load();
                }}
              />
            </div>
          )}

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Last 7 days</CardTitle>
              <CardDescription>
                Check-ins per day. Absent = registered but no check-in on a work
                day.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {data ? <AttendanceChart days={data.chart} /> : "…"}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Departments today</CardTitle>
            </CardHeader>
            <CardContent>
              <table className="w-full text-sm">
                <thead className="text-left text-muted-foreground">
                  <tr>
                    <th className="py-1 font-medium">Department</th>
                    <th className="py-1 text-right font-medium">Present</th>
                    <th className="py-1 text-right font-medium">Late</th>
                  </tr>
                </thead>
                <tbody>
                  {data?.departments.map((d) => (
                    <tr key={d.department} className="border-t">
                      <td className="py-1.5">{d.department}</td>
                      <td className="py-1.5 text-right tabular-nums">
                        {d.present}{" "}
                        <span className="text-muted-foreground">
                          / {d.registered}
                        </span>
                      </td>
                      <td className="py-1.5 text-right tabular-nums">
                        {d.late}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">AI assistant</CardTitle>
              <CardDescription>
                Ask about attendance in English or Burmese, e.g. &ldquo;Who was
                late most often this week?&rdquo;
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Button
                nativeButton={false}
                render={<Link href="/owner/assistant" />}
              >
                Ask the AI
              </Button>
            </CardContent>
          </Card>

          {isOwner && (
            <WipeCard
              realCount={realCount}
              onDone={(n) => {
                setSelected(null);
                setNotice(
                  `Removed ${n} registered ${n === 1 ? "person" : "people"}. The sample company stays.`,
                );
                load();
              }}
            />
          )}
        </aside>
      </div>
    </main>
  );
}

/** Owner only: delete every real (registered) person. */
function WipeCard({
  realCount,
  onDone,
}: {
  realCount: number;
  onDone: (deleted: number) => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function wipe() {
    setBusy(true);
    setError(null);
    try {
      const r = await ownerFetch<{ deleted_count: number }>("/api/owner/wipe", {
        method: "DELETE",
      });
      setConfirming(false);
      onDone(r.deleted_count);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Couldn't remove everyone.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="border-destructive/40">
      <CardHeader>
        <CardTitle className="text-base">
          Remove all registered people
        </CardTitle>
        <CardDescription>
          Deletes every real user&apos;s face data, details, attendance and
          photo ({realCount} now). The sample company stays. Use it after a
          demo.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-wrap items-center gap-2 text-sm">
        {error && <p className="w-full text-destructive">{error}</p>}
        {confirming ? (
          <>
            <span>Remove all {realCount}? This can&apos;t be undone.</span>
            <Button
              variant="destructive"
              size="sm"
              disabled={busy}
              onClick={wipe}
            >
              {busy ? "Removing…" : "Yes, remove all"}
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={() => setConfirming(false)}
            >
              Cancel
            </Button>
          </>
        ) : (
          <Button
            variant="outline"
            size="sm"
            disabled={realCount === 0}
            onClick={() => setConfirming(true)}
          >
            Remove all…
          </Button>
        )}
      </CardContent>
    </Card>
  );
}
