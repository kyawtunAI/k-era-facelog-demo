import { cn } from "@/lib/utils";

/** Face thumbnail, or initials for people without one (the sample company). */
export function PersonPhoto({
  name,
  url,
  size = 36,
  className,
}: {
  name: string;
  url: string | null;
  size?: number;
  className?: string;
}) {
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(-2)
    .map((w) => w[0]?.toUpperCase())
    .join("");
  return url ? (
    // Signed Supabase URL that expires; next/image would cache it, so a plain img is right here.
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={url}
      alt=""
      width={size}
      height={size}
      className={cn("shrink-0 rounded-full object-cover", className)}
      style={{ width: size, height: size }}
    />
  ) : (
    <span
      aria-hidden
      className={cn(
        "flex shrink-0 items-center justify-center rounded-full bg-muted text-xs font-medium text-muted-foreground",
        className,
      )}
      style={{ width: size, height: size }}
    >
      {initials}
    </span>
  );
}
