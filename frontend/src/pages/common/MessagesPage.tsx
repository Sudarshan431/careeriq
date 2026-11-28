import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { MessageSquare, Send } from "lucide-react";
import { chatApi } from "../../api/chat";
import { getApiErrorMessage } from "../../api/client";
import { Button } from "../../components/ui/Button";
import { LoadingBlock } from "../../components/ui/Spinner";
import { ErrorState } from "../../components/ui/ErrorState";
import { EmptyState } from "../../components/ui/EmptyState";
import { useChatSocket } from "../../hooks/useChatSocket";
import type { ChatMessage, ChatThread } from "../../types/chat";

const POLL_MS = 5000; // fallback when the WebSocket is not connected
const POLL_CONNECTED_MS = 60000; // safety net while it is

/** Shared by candidates and recruiters. Plain React text rendering only (auto-escaped, no HTML injection). */
export function MessagesPage() {
  const [params, setParams] = useSearchParams();
  const activeId = params.get("thread");
  const [threads, setThreads] = useState<ChatThread[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  const loadThreads = useCallback(() => chatApi.listThreads().then(setThreads), []);

  useEffect(() => {
    loadThreads()
      .catch((e) => setError(getApiErrorMessage(e)))
      .finally(() => setLoading(false));
  }, [loadThreads]);

  const loadMessages = useCallback(() => {
    if (!activeId) return Promise.resolve();
    return chatApi.messages(activeId).then((r) => setMessages(r.messages));
  }, [activeId]);

  // Real-time nudge: refetch the open conversation (if it is the one that changed) and the thread list.
  const connected = useChatSocket((threadId) => {
    if (threadId === activeId) loadMessages().catch(() => undefined);
    loadThreads().catch(() => undefined);
  });

  useEffect(() => {
    setMessages([]);
    loadMessages().catch((e) => setError(getApiErrorMessage(e)));
  }, [loadMessages]);

  // Polling stays as the fallback (and a slow safety net) so chat still works if the socket is blocked or down.
  useEffect(() => {
    const timer = setInterval(() => {
      loadMessages().catch(() => undefined);
      loadThreads().catch(() => undefined);
    }, connected ? POLL_CONNECTED_MS : POLL_MS);
    return () => clearInterval(timer);
  }, [loadMessages, loadThreads, connected]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length]);

  async function onSend(e: FormEvent) {
    e.preventDefault();
    if (!activeId || !draft.trim() || sending) return;
    setSending(true);
    setError(null);
    try {
      const sent = await chatApi.send(activeId, draft);
      setMessages((m) => [...m, sent]);
      setDraft("");
      loadThreads().catch(() => undefined);
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setSending(false);
    }
  }

  const active = threads.find((t) => t.id === activeId);

  return (
    <div>
      <h1 className="text-2xl font-semibold text-slate-900">Messages</h1>
      <p className="mt-1 text-sm text-slate-500">Conversations between candidates and recruiters.</p>

      <div className="mt-6 grid min-h-[28rem] grid-cols-1 overflow-hidden rounded-xl border border-slate-200 bg-white md:grid-cols-3">
        <div className="border-b border-slate-200 md:border-b-0 md:border-r">
          {loading ? (
            <LoadingBlock />
          ) : threads.length === 0 ? (
            <EmptyState icon={<MessageSquare className="h-8 w-8" />} title="No conversations yet." description="Start one from a candidate, applicant or job page." />
          ) : (
            <ul className="max-h-[32rem] divide-y divide-slate-100 overflow-y-auto">
              {threads.map((t) => (
                <li key={t.id}>
                  <button
                    onClick={() => setParams({ thread: t.id })}
                    className={`w-full px-4 py-3 text-left hover:bg-slate-50 ${t.id === activeId ? "bg-brand-50" : ""}`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-sm font-medium text-slate-900">{t.other_party_name}</span>
                      {t.unread_count > 0 && <span className="rounded-full bg-brand-600 px-2 py-0.5 text-xs font-medium text-white">{t.unread_count}</span>}
                    </div>
                    {t.other_party_detail && <p className="truncate text-xs text-slate-500">{t.other_party_detail}</p>}
                    <p className="mt-0.5 truncate text-xs text-slate-400">{t.last_message}</p>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="flex flex-col md:col-span-2">
          {!activeId ? (
            <div className="flex flex-1 items-center justify-center p-8 text-sm text-slate-400">Select a conversation</div>
          ) : (
            <>
              <div className="border-b border-slate-100 px-4 py-3">
                <p className="text-sm font-semibold text-slate-900">{active?.other_party_name ?? "Conversation"}</p>
                {active?.job_title && <p className="text-xs text-slate-500">Re: {active.job_title}</p>}
              </div>
              <div className="flex max-h-[24rem] flex-1 flex-col gap-2 overflow-y-auto p-4">
                {messages.map((m) => (
                  <div key={m.id} className={`max-w-[80%] whitespace-pre-wrap break-words rounded-2xl px-3.5 py-2 text-sm ${m.sent_by_me ? "self-end bg-brand-600 text-white" : "self-start bg-slate-100 text-slate-900"}`}>
                    {m.body}
                  </div>
                ))}
                <div ref={bottomRef} />
              </div>
              {error && (
                <div className="px-4">
                  <ErrorState message={error} />
                </div>
              )}
              <form onSubmit={onSend} className="flex gap-2 border-t border-slate-100 p-3">
                <input
                  value={draft}
                  maxLength={2000}
                  onChange={(e) => setDraft(e.target.value)}
                  placeholder="Type a message…"
                  className="flex-1 rounded-lg border border-slate-300 px-3.5 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
                <Button type="submit" isLoading={sending} icon={<Send className="h-4 w-4" />}>
                  Send
                </Button>
              </form>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
