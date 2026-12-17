"use client";

import { ApiError, apiFetch } from "@/lib/api";
import { supabase } from "@/lib/supabase";

/**
 * Owner-view session. Either:
 *  - owner: signed in with Supabase Auth (email + password); token refreshed by supabase-js
 *  - demo_viewer: "Try owner view" token from our backend, kept in sessionStorage for 2 hours
 */

export type Role = "owner" | "demo_viewer";
export type Me = { role: Role; email: string | null };

const DEMO_KEY = "kera.demoSession";

type DemoSession = { token: string; expires_at: string };

function readDemo(): DemoSession | null {
  const raw = sessionStorage.getItem(DEMO_KEY);
  if (!raw) return null;
  try {
    const demo = JSON.parse(raw) as DemoSession;
    if (new Date(demo.expires_at).getTime() > Date.now() + 30_000) return demo;
  } catch {
    // ignore
  }
  sessionStorage.removeItem(DEMO_KEY);
  return null;
}

/** Bearer token for owner-view API calls, or null if not signed in. */
export async function getToken(): Promise<string | null> {
  const demo = readDemo();
  if (demo) return demo.token;
  const sb = supabase();
  if (!sb) return null;
  const { data } = await sb.auth.getSession();
  return data.session?.access_token ?? null;
}

/** fetch() for owner-view endpoints with the Authorization header added. */
export async function ownerFetch<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const token = await getToken();
  if (!token) throw new ApiError(401, "not_signed_in", "Please sign in.");
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  return apiFetch<T>(path, { ...init, headers });
}

/** Who is signed in (verified by the backend), or null. */
export async function getMe(): Promise<Me | null> {
  try {
    return await ownerFetch<Me>("/api/owner/me");
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      await signOut();
      return null;
    }
    throw err;
  }
}

export async function signInOwner(
  email: string,
  password: string,
): Promise<Me> {
  const sb = supabase();
  if (!sb)
    throw new ApiError(
      503,
      "not_configured",
      "Owner sign-in is not configured.",
    );
  sessionStorage.removeItem(DEMO_KEY);
  const { error } = await sb.auth.signInWithPassword({ email, password });
  if (error)
    throw new ApiError(401, "bad_credentials", "Wrong email or password.");
  try {
    const me = await getMe();
    if (!me)
      throw new ApiError(
        401,
        "not_signed_in",
        "Sign-in failed. Please try again.",
      );
    return me;
  } catch (err) {
    await signOut(); // signed in to Supabase but not an owner: don't keep that session
    throw err;
  }
}

export async function startDemoSession(): Promise<Me> {
  await supabase()?.auth.signOut();
  const demo = await apiFetch<DemoSession>("/api/owner/demo-session", {
    method: "POST",
  });
  sessionStorage.setItem(DEMO_KEY, JSON.stringify(demo));
  return { role: "demo_viewer", email: null };
}

export async function signOut(): Promise<void> {
  sessionStorage.removeItem(DEMO_KEY);
  await supabase()?.auth.signOut();
}
