/** Errors from our backend look like {"detail": {"reason": "...", "message": "...", ...extra}}. */
export class ApiError extends Error {
  constructor(
    public status: number,
    public reason: string,
    message: string,
    public extra: Record<string, unknown> = {},
  ) {
    super(message || reason);
  }
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch {
    throw new ApiError(
      0,
      "network",
      "Can't reach the server. Check your connection and try again.",
    );
  }
  if (res.ok) return (await res.json()) as T;
  let reason = "error";
  let message = `Request failed (${res.status})`;
  let extra: Record<string, unknown> = {};
  try {
    const body = await res.json();
    if (body?.detail?.reason) {
      const { reason: r, message: m, ...rest } = body.detail;
      reason = r;
      message = m || message;
      extra = rest;
    } else if (typeof body?.detail === "string") {
      message = body.detail;
    }
  } catch {
    // not JSON (for example a proxy error page)
  }
  if (res.status === 413 && reason === "error") {
    reason = "payload_too_large";
    message = "The pictures were too large. Please try again.";
  }
  throw new ApiError(res.status, reason, message, extra);
}
