/** Errors from our backend look like {"detail": {"reason": "...", "message": "..."}}. */
export class ApiError extends Error {
  constructor(
    public status: number,
    public reason: string,
    message: string,
  ) {
    super(message || reason);
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(path, init);
  if (res.ok) return (await res.json()) as T;
  let reason = "error";
  let message = `Request failed (${res.status})`;
  try {
    const body = await res.json();
    if (body?.detail?.reason) {
      reason = body.detail.reason;
      message = body.detail.message || message;
    } else if (typeof body?.detail === "string") {
      message = body.detail;
    }
  } catch {
    // not JSON
  }
  throw new ApiError(res.status, reason, message);
}
