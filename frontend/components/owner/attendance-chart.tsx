"use client";

import { useState } from "react";

import { STATUS_COLOR } from "@/components/status-pill";
import { cn } from "@/lib/utils";

export type ChartDay = {
  date: string;
  weekend: boolean;
  on_time: number;
  late: number;
  absent: number;
};

const SERIES = [
  { key: "on_time", label: "On time", color: STATUS_COLOR.on_time },
  { key: "late", label: "Late", color: STATUS_COLOR.late },
  { key: "absent", label: "Absent", color: STATUS_COLOR.not_arrived },
] as const;

const PLOT_HEIGHT = 160;

const weekdayFmt = new Intl.DateTimeFormat("en-GB", {
  weekday: "short",
  timeZone: "UTC",
});
const longFmt = new Intl.DateTimeFormat("en-GB", {
  weekday: "long",
  day: "numeric",
  month: "short",
  timeZone: "UTC",
});
const asDate = (iso: string) => new Date(`${iso}T00:00:00Z`);

/** Round the axis maximum up to a clean even number, so the middle tick is whole too. */
function niceMax(value: number): number {
  for (const step of [
    2, 4, 6, 8, 10, 12, 14, 16, 20, 24, 30, 40, 50, 60, 80, 100,
  ])
    if (value <= step) return step;
  return Math.ceil(value / 100) * 100;
}

/** Last 7 days: one stacked column per day (on time, late, absent). */
export function AttendanceChart({ days }: { days: ChartDay[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const [asTable, setAsTable] = useState(false);
  const max = niceMax(
    Math.max(1, ...days.map((d) => d.on_time + d.late + d.absent)),
  );
  const ticks = [0, max / 2, max];
  const px = (n: number) => (n / max) * PLOT_HEIGHT;

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <ul
          className="flex flex-wrap gap-4 text-xs text-muted-foreground"
          aria-label="Legend"
        >
          {SERIES.map((s) => (
            <li key={s.key} className="flex items-center gap-1.5">
              <span
                className="size-2.5 rounded-[3px]"
                style={{ background: s.color }}
                aria-hidden
              />
              {s.label}
            </li>
          ))}
        </ul>
        <button
          className="text-xs text-muted-foreground underline"
          onClick={() => setAsTable((v) => !v)}
        >
          {asTable ? "Show chart" : "Show as table"}
        </button>
      </div>

      {asTable ? (
        <table className="w-full text-sm">
          <thead className="text-left text-muted-foreground">
            <tr>
              <th className="py-1 font-medium">Day</th>
              {SERIES.map((s) => (
                <th key={s.key} className="py-1 text-right font-medium">
                  {s.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {days.map((d) => (
              <tr key={d.date} className="border-t">
                <td className="py-1">
                  {longFmt.format(asDate(d.date))}
                  {d.weekend && (
                    <span className="text-muted-foreground"> · weekend</span>
                  )}
                </td>
                <td className="py-1 text-right tabular-nums">{d.on_time}</td>
                <td className="py-1 text-right tabular-nums">{d.late}</td>
                <td className="py-1 text-right tabular-nums">
                  {d.weekend ? "–" : d.absent}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <div className="flex gap-2">
          {/* y axis */}
          <div
            className="relative w-6 shrink-0 text-right text-[10px] text-muted-foreground"
            style={{ height: PLOT_HEIGHT }}
          >
            {ticks.map((t) => (
              <span
                key={t}
                className="absolute right-0 translate-y-1/2 tabular-nums"
                style={{ bottom: px(t) }}
              >
                {t}
              </span>
            ))}
          </div>
          <div className="relative flex-1">
            {/* gridlines */}
            {ticks.map((t) => (
              <div
                key={t}
                className={
                  t === 0
                    ? "absolute inset-x-0 h-px bg-[#c2c2c2]"
                    : "absolute inset-x-0 h-px bg-[#e7e7e7] dark:bg-[#303030]"
                }
                style={{ bottom: px(t) }}
                aria-hidden
              />
            ))}
            <div
              className="relative flex items-end gap-2"
              style={{ height: PLOT_HEIGHT }}
            >
              {days.map((d, i) => {
                const total = d.on_time + d.late + d.absent;
                const parts = SERIES.map((s) => ({
                  ...s,
                  value: d[s.key],
                })).filter((p) => p.value > 0);
                return (
                  <div
                    key={d.date}
                    className="group relative flex h-full flex-1 cursor-default flex-col justify-end"
                    onMouseEnter={() => setHover(i)}
                    onMouseLeave={() => setHover(null)}
                    onFocus={() => setHover(i)}
                    onBlur={() => setHover(null)}
                    tabIndex={0}
                    aria-label={`${longFmt.format(asDate(d.date))}: ${
                      d.weekend
                        ? "weekend"
                        : `${d.on_time} on time, ${d.late} late, ${d.absent} absent`
                    }`}
                  >
                    {hover === i && (
                      <div
                        className="absolute inset-x-0 bottom-0 top-0 rounded-md bg-muted/60"
                        aria-hidden
                      />
                    )}
                    {/* stack: bottom → top, 2px surface gap, 4px rounded top end */}
                    <div className="relative mx-auto flex w-full max-w-10 flex-col-reverse gap-[2px]">
                      {parts.map((p, k) => (
                        <div
                          key={p.key}
                          style={{
                            height: Math.max(px(p.value) - 2, 2),
                            background: p.color,
                          }}
                          className={
                            k === parts.length - 1 ? "rounded-t-[4px]" : ""
                          }
                        />
                      ))}
                    </div>
                    {d.weekend && total === 0 && (
                      <span className="relative mb-1 text-center text-[10px] text-muted-foreground">
                        weekend
                      </span>
                    )}
                    {hover === i && (
                      <div
                        className={cn(
                          "pointer-events-none absolute top-2 z-10 w-max rounded-md border bg-popover px-2.5 py-1.5 text-xs text-popover-foreground shadow-md",
                          // keep the tooltip inside the card: edge bars open inward
                          i < 2
                            ? "left-0"
                            : i >= days.length - 2
                              ? "right-0"
                              : "left-1/2 -translate-x-1/2",
                        )}
                      >
                        <p className="mb-1 font-medium">
                          {longFmt.format(asDate(d.date))}
                        </p>
                        {d.weekend && total === 0 ? (
                          <p className="text-muted-foreground">Weekend</p>
                        ) : (
                          SERIES.map((s) => (
                            <p
                              key={s.key}
                              className="flex items-center gap-1.5"
                            >
                              <span
                                className="size-2 rounded-[2px]"
                                style={{ background: s.color }}
                                aria-hidden
                              />
                              {s.label}
                              <span className="ml-auto pl-3 font-medium tabular-nums">
                                {d[s.key]}
                              </span>
                            </p>
                          ))
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
            {/* x axis */}
            <div className="mt-1 flex gap-2 text-center text-[11px] text-muted-foreground">
              {days.map((d) => (
                <span key={d.date} className="flex-1">
                  <span className="block">
                    {weekdayFmt.format(asDate(d.date))}
                  </span>
                  <span className="block tabular-nums">
                    {asDate(d.date).getUTCDate()}
                  </span>
                </span>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
