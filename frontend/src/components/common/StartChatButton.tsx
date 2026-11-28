import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { MessageSquare } from "lucide-react";
import { Button } from "../ui/Button";
import { Modal } from "../ui/Modal";
import { chatApi } from "../../api/chat";
import { getApiErrorMessage } from "../../api/client";
import { useAuth } from "../../hooks/useAuth";

/** Recruiters pass candidateId; candidates pass jobId (the job they applied to). */
export function StartChatButton({ toName, candidateId, jobId, size = "sm" }: { toName: string; candidateId?: string; jobId?: string; size?: "sm" | "md" }) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send(e: FormEvent) {
    e.preventDefault();
    if (!message.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const thread = await chatApi.start({ message, candidate_id: candidateId, job_id: jobId });
      setOpen(false);
      setMessage("");
      navigate(`${user?.role === "RECRUITER" ? "/recruiter" : "/candidate"}/messages?thread=${thread.id}`);
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Button type="button" size={size} variant="secondary" icon={<MessageSquare className="h-4 w-4" />} onClick={() => setOpen(true)}>
        Message
      </Button>
      <Modal open={open} onClose={() => setOpen(false)} title={`Message ${toName}`}>
        <form onSubmit={send} className="flex flex-col gap-3">
          <textarea
            required
            rows={4}
            maxLength={2000}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="Write your message…"
            className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-brand-500"
          />
          {error && <p className="text-sm text-red-600">{error}</p>}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" isLoading={busy}>
              Send
            </Button>
          </div>
        </form>
      </Modal>
    </>
  );
}
