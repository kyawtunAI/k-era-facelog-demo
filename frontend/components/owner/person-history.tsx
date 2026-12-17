"use client";

import { useEffect, useState } from "react";

import { PersonPhoto } from "@/components/owner/person-photo";
import { type Status, StatusPill } from "@/components/status-pill";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError } from "@/lib/api";
import { ownerFetch } from "@/lib/owner-session";
import { formatDate, formatTime } from "@/lib/time";

type History = {
  employee: {
    id: string;
    full_name: string;
    department: string;
    position: string | null;
    phone: string | null;
    is_sample: boolean;
    registered_at: string | null;
    expires_at: string | null;
  };
  days: { date: string; check_in: string | null; status: Status }[];
};

const dayFmt = new Intl.DateTimeFormat("en-GB", {
  weekday: "short",
  day: "numeric",
  month: "short",
  timeZone: "UTC",
});

const isWeekend = (iso: string) =>
  [0, 6].includes(new Date(`${iso}T00:00:00Z`).getUTCDay());

/** One person: details, the last 7 days, and (owner only) Remove. */
export function PersonHistory({
  employeeId,
  photoUrl,
  canDelete,
  onClose,
  onDeleted,
}: {
  employeeId: string;
  photoUrl: string | null;
  canDelete: boolean;
  onClose: () => void;
  onDeleted: (name: string) => void;
}) {
  const [data, setData] = useState<History | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    // The parent gives each person a fresh instance (key), so state starts empty.
    let live = true;
    ownerFetch<History>(`/api/owner/employees/${employeeId}/history`)
      .then((h) => live && setData(h))
      .catch(
        (err) =>
          live &&
          setError(
            err instanceof ApiError
              ? err.message
              : "Couldn't load this person.",
          ),
      );
    return () => {
      live = false;
    };
  }, [employeeId]);

  async function remove() {
    if (!data) return;
    setDeleting(true);
    setError(null);
    try {
      await ownerFetch(`/api/owner/employees/${employeeId}`, {
        method: "DELETE",
      });
      onDeleted(data.employee.full_name);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Couldn't remove this person.",
      );
      setDeleting(false);
      setConfirming(false);
    }
  }

  const e = data?.employee;
  const workDays = data?.days.filter((d) => !isWeekend(d.date)) ?? [];
  const onTime = workDays.filter((d) => d.status === "on_time").length;
  const late = workDays.filter((d) => d.status === "late").length;

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <PersonPhoto name={e?.full_name ?? ""} url={photoUrl} size={48} />
          <div className="flex flex-col">
            <CardTitle className="text-base">
              {e?.full_name ?? "Loading…"}
            </CardTitle>
            {e && (
              <p className="text-sm text-muted-foreground">
                {e.department}
                {e.position ? ` · ${e.position}` : ""}
              </p>
            )}
          </div>
        </div>
        <Button variant="ghost" size="sm" onClick={onClose} aria-label="Close">
          ✕
        </Button>
      </CardHeader>
      <CardContent className="flex flex-col gap-4 text-sm">
        {error && <p className="text-destructive">{error}</p>}
        {e && (
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
            {e.is_sample ? (
              <>
                <dt className="text-muted-foreground">Type</dt>
                <dd>
                  <Badge variant="outline">Sample</Badge> made-up employee
                </dd>
              </>
            ) : (
              <>
                <dt className="text-muted-foreground">Phone</dt>
                <dd>{e.phone ?? (canDelete ? "–" : "hidden in demo view")}</dd>
                {e.registered_at && (
                  <>
                    <dt className="text-muted-foreground">Registered</dt>
                    <dd>{formatDate(e.registered_at)}</dd>
                  </>
                )}
                {e.expires_at && (
                  <>
                    <dt className="text-muted-foreground">Auto-delete</dt>
                    <dd>{formatDate(e.expires_at)}</dd>
                  </>
                )}
              </>
            )}
          </dl>
        )}

        {data && (
          <div className="flex flex-col gap-2">
            <p className="font-medium">
              Last 7 days{" "}
              <span className="font-normal text-muted-foreground">
                · {onTime} on time, {late} late of {workDays.length} work days
              </span>
            </p>
            <ul className="flex flex-col divide-y rounded-md border">
              {[...data.days].reverse().map((d) => (
                <li
                  key={d.date}
                  className="flex items-center justify-between gap-2 px-3 py-1.5"
                >
                  <span>{dayFmt.format(new Date(`${d.date}T00:00:00Z`))}</span>
                  <span className="flex items-center gap-3">
                    <span className="tabular-nums text-muted-foreground">
                      {d.check_in ? formatTime(d.check_in) : ""}
                    </span>
                    {isWeekend(d.date) && d.status === "not_arrived" ? (
                      <span className="text-xs text-muted-foreground">
                        Weekend
                      </span>
                    ) : (
                      <StatusPill
                        status={d.status}
                        label={
                          d.status === "not_arrived" &&
                          d.date !== data.days[data.days.length - 1].date
                            ? "Absent"
                            : undefined
                        }
                      />
                    )}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {e && canDelete && !e.is_sample && (
          <div className="flex flex-wrap items-center gap-2 border-t pt-4">
            {confirming ? (
              <>
                <span>
                  Remove {e.full_name}&apos;s face data, details and attendance?
                  This can&apos;t be undone.
                </span>
                <Button
                  variant="destructive"
                  size="sm"
                  disabled={deleting}
                  onClick={remove}
                >
                  {deleting ? "Removing…" : "Yes, remove"}
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={deleting}
                  onClick={() => setConfirming(false)}
                >
                  Cancel
                </Button>
              </>
            ) : (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setConfirming(true)}
              >
                Remove employee
              </Button>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
