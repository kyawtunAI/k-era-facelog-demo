import { cn } from "@/lib/utils";

export type Status = "on_time" | "late" | "not_arrived";

/** Status colors, shared by the chart: good / warning / neutral. Always shown with a label. */
export const STATUS_COLOR: Record<Status, string> = {
  on_time: "#0aac23",
  late: "#fbb315",
  not_arrived: "#c2c2c2",
};

const STATUS: Record<
  Status,
  { label: string; icon: string; className: string }
> = {
  on_time: {
    label: "On time",
    icon: "✓",
    className: "bg-emerald-500/15 text-emerald-800 dark:text-emerald-300",
  },
  late: {
    label: "Late",
    icon: "!",
    className: "bg-amber-500/15 text-amber-800 dark:text-amber-300",
  },
  not_arrived: {
    label: "Not arrived",
    icon: "–",
    className: "bg-muted text-muted-foreground",
  },
};

export const STATUS_ORDER: Record<Status, number> = {
  on_time: 0,
  late: 0,
  not_arrived: 1,
};

export function StatusPill({
  status,
  label,
  className,
}: {
  status: Status;
  /** Override the text, e.g. "Absent" for a past day with no check-in. */
  label?: string;
  className?: string;
}) {
  const s = STATUS[status];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap",
        s.className,
        className,
      )}
    >
      <span aria-hidden>{s.icon}</span>
      {label ?? s.label}
    </span>
  );
}
