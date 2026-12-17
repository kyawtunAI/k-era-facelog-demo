"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ApiError } from "@/lib/api";
import { type Me, getMe, ownerFetch } from "@/lib/owner-session";
import { cn } from "@/lib/utils";

type ToolUse = { name: string; arguments: Record<string, unknown> };
type Message =
  | { role: "user"; content: string }
  | { role: "assistant"; content: string; tools: ToolUse[] }
  | { role: "error"; content: string };

type Reply = { answer: string; tools_used: ToolUse[]; model: string };

const SUGGESTIONS = [
  "Who was late today?",
  "How many people are present today?",
  "Who was late most often this week?",
  "Which department had the most late check-ins this week?",
  "How many times was Ko Zaw Min Htet late this week?",
  "ဒီနေ့ ဘယ်သူတွေ နောက်ကျခဲ့လဲ။",
];

const TOOL_LABEL: Record<string, string> = {
  get_day_summary: "Day summary",
  list_people: "List people",
  find_employee: "Find employee",
  get_person_attendance: "Person's attendance",
  get_department_stats: "Department stats",
  get_late_ranking: "Late ranking",
};

function ToolsUsed({ tools }: { tools: ToolUse[] }) {
  if (tools.length === 0) return null;
  return (
    <details className="mt-2 rounded-md border bg-background/60 text-xs">
      <summary className="cursor-pointer px-2 py-1 text-muted-foreground select-none">
        🔧 Tools used ({tools.length})
      </summary>
      <ul className="flex flex-col gap-1 border-t px-2 py-1.5">
        {tools.map((t, i) => (
          <li key={i}>
            <span className="font-medium">{TOOL_LABEL[t.name] ?? t.name}</span>{" "}
            <code className="text-muted-foreground">
              {Object.keys(t.arguments).length
                ? JSON.stringify(t.arguments)
                : "(today)"}
            </code>
          </li>
        ))}
      </ul>
    </details>
  );
}

export default function AssistantPage() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    getMe()
      .then((who) => (who ? setMe(who) : router.replace("/owner/login")))
      .catch(() => router.replace("/owner/login"));
  }, [router]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  async function ask(text: string) {
    const question = text.trim();
    if (!question || busy) return;
    const history = messages
      .filter((m) => m.role !== "error")
      .slice(-12)
      .map((m) => ({ role: m.role, content: m.content }));
    setMessages((m) => [...m, { role: "user", content: question }]);
    setInput("");
    setBusy(true);
    try {
      const r = await ownerFetch<Reply>("/api/owner/assistant", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, history }),
      });
      setMessages((m) => [
        ...m,
        { role: "assistant", content: r.answer, tools: r.tools_used },
      ]);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/owner/login");
        return;
      }
      setMessages((m) => [
        ...m,
        {
          role: "error",
          content:
            err instanceof ApiError
              ? err.message
              : "Something went wrong. Please try again.",
        },
      ]);
    } finally {
      setBusy(false);
      inputRef.current?.focus();
    }
  }

  if (!me) {
    return (
      <main className="mx-auto w-full max-w-3xl flex-1 px-6 py-16 text-muted-foreground">
        Checking your session…
      </main>
    );
  }

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-4 px-6 py-12">
      <header className="flex flex-col gap-1">
        <Link
          href="/owner"
          className="text-sm text-muted-foreground hover:underline"
        >
          ← Dashboard
        </Link>
        <h1 className="text-3xl font-semibold tracking-tight">AI assistant</h1>
        <p className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
          {me.role === "owner" ? (
            <Badge>Owner</Badge>
          ) : (
            <Badge variant="secondary">Demo viewer</Badge>
          )}
          Ask about attendance in English or Burmese. It reads the last 7 days
          and can&apos;t change anything.
        </p>
      </header>

      <section
        className="flex min-h-[18rem] flex-1 flex-col gap-3 rounded-lg border p-4"
        aria-live="polite"
        aria-label="Conversation"
      >
        {messages.length === 0 && (
          <div className="flex flex-col gap-3">
            <p className="text-sm text-muted-foreground">Try one of these:</p>
            <div className="flex flex-wrap gap-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  onClick={() => ask(s)}
                  className="rounded-full border px-3 py-1 text-sm hover:bg-muted"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m, i) => (
          <div
            key={i}
            className={cn(
              "max-w-[85%] rounded-lg px-3 py-2 text-sm whitespace-pre-wrap",
              m.role === "user" &&
                "self-end bg-primary text-primary-foreground",
              m.role === "assistant" && "self-start bg-muted",
              m.role === "error" &&
                "self-start border border-destructive/40 bg-destructive/10",
            )}
          >
            {m.content}
            {m.role === "assistant" && <ToolsUsed tools={m.tools} />}
          </div>
        ))}

        {busy && (
          <div className="self-start rounded-lg bg-muted px-3 py-2 text-sm text-muted-foreground">
            Checking attendance…
          </div>
        )}
        <div ref={endRef} />
      </section>

      <form
        className="flex items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          ask(input);
        }}
      >
        <label htmlFor="question" className="sr-only">
          Your question
        </label>
        <textarea
          id="question"
          ref={inputRef}
          rows={2}
          maxLength={500}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (
              e.key === "Enter" &&
              !e.shiftKey &&
              !e.nativeEvent.isComposing
            ) {
              e.preventDefault();
              ask(input);
            }
          }}
          placeholder="e.g. Who was late on Monday?"
          className="min-h-[2.75rem] flex-1 resize-none rounded-lg border bg-transparent px-3 py-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
        />
        <Button type="submit" size="lg" disabled={busy || !input.trim()}>
          Ask
        </Button>
      </form>
      <p className="text-xs text-muted-foreground">
        Answers are written by an AI model from attendance numbers computed by
        the app. Questions are limited per minute and per day.
        {messages.length > 0 && (
          <>
            {" "}
            <button
              className="underline"
              onClick={() => setMessages([])}
              disabled={busy}
            >
              Clear conversation
            </button>
          </>
        )}
      </p>
    </main>
  );
}
