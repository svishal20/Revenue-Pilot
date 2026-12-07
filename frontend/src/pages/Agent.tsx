import { useEffect, useRef, useState } from "react";
import { sendChatMessage } from "../lib/api/agent";
import { Button } from "../components/ui/Button";
import { Textarea } from "../components/ui/Input";
import { Badge } from "../components/ui/Badge";
import { Card } from "../components/ui/Card";
import { ApiError } from "../lib/apiClient";
import type { ToolCallSummaryOut } from "../types/api";

interface ChatTurn {
  role: "user" | "assistant";
  content: string;
  toolCalls?: ToolCallSummaryOut[];
  llmAvailable?: boolean;
}

const SUGGESTIONS = [
  "Find my biggest revenue leakage today.",
  "Recover revenue from failed payments.",
  "Which failed payments are most worth recovering?",
  "Create a recovery plan for today's failed payments.",
  "Show my highest-value recovery opportunity.",
  "What should I focus on this week?",
];

export function AgentPage() {
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [input, setInput] = useState("");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns]);

  async function send(message: string) {
    if (!message.trim() || sending) return;
    setError(null);
    setTurns((t) => [...t, { role: "user", content: message }]);
    setInput("");
    setSending(true);
    try {
      const response = await sendChatMessage(message, sessionId);
      setSessionId(response.session_id);
      setTurns((t) => [
        ...t,
        {
          role: "assistant",
          content: response.message,
          toolCalls: response.tool_calls,
          llmAvailable: response.llm_available,
        },
      ]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The agent could not respond. Please try again.");
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="flex h-[calc(100vh-8rem)] flex-col">
      <div>
        <h1 className="text-xl font-semibold text-ink">AI Growth Agent</h1>
        <p className="mt-1 text-sm text-ink-muted">
          Focused on AI-assisted revenue recovery: failed payments, customer value, and recovery opportunities —
          answers use real data only, never fabricated figures. The agent proposes recovery actions; the
          deterministic policy engine always has the final say, and Razorpay execution only ever runs in Test Mode.
        </p>
      </div>

      <div className="mt-4 flex-1 space-y-4 overflow-y-auto rounded-xl border border-border bg-surface p-4">
        {turns.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center gap-3 text-center">
            <p className="text-sm text-ink-muted">Start a conversation, or try one of these:</p>
            <div className="flex flex-wrap justify-center gap-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => send(s)}
                  className="rounded-full border border-border px-3 py-1.5 text-xs text-ink-muted hover:bg-surface-muted hover:text-ink"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          turns.map((turn, i) => (
            <div key={i} className={`flex ${turn.role === "user" ? "justify-end" : "justify-start"}`}>
              <div
                className={`max-w-[75%] rounded-2xl px-4 py-2.5 text-sm ${
                  turn.role === "user" ? "bg-brand text-white" : "bg-surface-muted text-ink"
                }`}
              >
                <p className="whitespace-pre-wrap">{turn.content}</p>
                {turn.role === "assistant" && turn.llmAvailable === false ? (
                  <Badge tone="warning" className="mt-2">
                    LLM unavailable — fallback response
                  </Badge>
                ) : null}
                {turn.toolCalls && turn.toolCalls.length > 0 ? (
                  <div className="mt-2 flex flex-wrap gap-1">
                    {turn.toolCalls.map((tc, j) => (
                      <Badge key={j} tone={tc.status === "success" ? "success" : "danger"}>
                        {tc.tool_name}
                      </Badge>
                    ))}
                  </div>
                ) : null}
              </div>
            </div>
          ))
        )}
        {sending ? (
          <div className="flex justify-start">
            <div className="max-w-[75%] rounded-2xl bg-surface-muted px-4 py-2.5 text-sm text-ink-muted">
              Thinking…
            </div>
          </div>
        ) : null}
        <div ref={bottomRef} />
      </div>

      {error ? (
        <Card className="mt-3 border-danger/30 bg-red-50 py-2 text-sm text-danger">{error}</Card>
      ) : null}

      <form
        className="mt-3 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          send(input);
        }}
      >
        <Textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              send(input);
            }
          }}
          placeholder="Ask the growth agent anything about your business…"
          rows={2}
          className="flex-1 resize-none"
        />
        <Button type="submit" disabled={sending || !input.trim()}>
          Send
        </Button>
      </form>
    </div>
  );
}
