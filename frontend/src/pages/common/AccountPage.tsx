import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Download, Trash2 } from "lucide-react";
import { accountApi, type AccountProfile } from "../../api/account";
import { authApi } from "../../api/auth";
import { getApiErrorMessage } from "../../api/client";
import { useAuth } from "../../hooks/useAuth";
import { Button } from "../../components/ui/Button";
import { Input } from "../../components/ui/Input";
import { LoadingBlock } from "../../components/ui/Spinner";
import { ErrorState } from "../../components/ui/ErrorState";

interface Field {
  key: string;
  label: string;
  type?: "text" | "number" | "url" | "tel" | "textarea";
  required?: boolean;
}

const COMMON: Field[] = [
  { key: "full_name", label: "Full name", required: true },
  { key: "phone", label: "Phone", type: "tel" },
];
const CANDIDATE: Field[] = [
  { key: "headline", label: "Headline" },
  { key: "desired_role", label: "Desired role" },
  { key: "location", label: "Location" },
  { key: "total_years_experience", label: "Years of experience", type: "number" },
  { key: "linkedin_url", label: "LinkedIn URL", type: "url" },
  { key: "github_url", label: "GitHub URL", type: "url" },
  { key: "summary", label: "Summary", type: "textarea" },
];
const RECRUITER: Field[] = [
  { key: "company_name", label: "Company name", required: true },
  { key: "designation", label: "Your designation" },
  { key: "company_website", label: "Company website", type: "url" },
  { key: "industry", label: "Industry" },
  { key: "company_size", label: "Company size" },
  { key: "location", label: "Location" },
];

function Section({ title, description, children }: { title: string; description?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6">
      <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
      {description && <p className="mt-1 text-sm text-slate-500">{description}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}

function ProfileForm({ profile, onSaved }: { profile: AccountProfile; onSaved: (p: AccountProfile) => void }) {
  const { refreshUser } = useAuth();
  const fields = [...COMMON, ...(profile.role === "CANDIDATE" ? CANDIDATE : profile.role === "RECRUITER" ? RECRUITER : [])];
  const initial = () => Object.fromEntries(fields.map((f) => [f.key, profile[f.key] == null ? "" : String(profile[f.key])]));
  const [values, setValues] = useState<Record<string, string>>(initial);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setMsg(null);
    const original = initial();
    const changes: Record<string, string | number | null> = {};
    for (const f of fields) {
      if (values[f.key] === original[f.key]) continue;
      const v = values[f.key].trim();
      changes[f.key] = f.type === "number" ? (v === "" ? null : Number(v)) : v;
    }
    if (Object.keys(changes).length === 0) {
      setMsg({ ok: true, text: "Nothing to save." });
      return;
    }
    setSaving(true);
    try {
      const updated = await accountApi.update(changes);
      onSaved(updated);
      await refreshUser();
      setMsg({ ok: true, text: "Profile saved." });
    } catch (err) {
      setMsg({ ok: false, text: getApiErrorMessage(err) });
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-4 sm:grid-cols-2">
      {fields.map((f) =>
        f.type === "textarea" ? (
          <div key={f.key} className="sm:col-span-2">
            <label htmlFor={f.key} className="mb-1.5 block text-sm font-medium text-slate-700">
              {f.label}
            </label>
            <textarea
              id={f.key}
              rows={4}
              maxLength={4000}
              value={values[f.key]}
              onChange={(e) => setValues({ ...values, [f.key]: e.target.value })}
              className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-brand-500"
            />
          </div>
        ) : (
          <Input
            key={f.key}
            label={f.label}
            type={f.type ?? "text"}
            required={f.required}
            step={f.type === "number" ? "0.5" : undefined}
            min={f.type === "number" ? 0 : undefined}
            max={f.type === "number" ? 60 : undefined}
            value={values[f.key]}
            onChange={(e) => setValues({ ...values, [f.key]: e.target.value })}
          />
        )
      )}
      <div className="flex items-center gap-3 sm:col-span-2">
        <Button type="submit" isLoading={saving}>
          Save changes
        </Button>
        {msg && <span className={`text-sm ${msg.ok ? "text-green-700" : "text-red-600"}`}>{msg.text}</span>}
      </div>
    </form>
  );
}

function PasswordForm() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (next !== confirm) {
      setError("New passwords do not match.");
      return;
    }
    setSaving(true);
    try {
      await authApi.changePassword(current, next);
      logout(); // every session was revoked server-side; sign in again with the new password
      navigate("/login", { replace: true });
    } catch (err) {
      setError(getApiErrorMessage(err));
      setSaving(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid max-w-md gap-4">
      <Input label="Current password" type="password" required autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
      <Input label="New password" type="password" required minLength={8} autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} />
      <Input label="Confirm new password" type="password" required autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
      {error && <p className="text-sm text-red-600">{error}</p>}
      <div>
        <Button type="submit" isLoading={saving}>
          Change password
        </Button>
      </div>
    </form>
  );
}

function DataAndDeletion() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");

  async function download() {
    setError(null);
    setBusy(true);
    try {
      const data = await accountApi.exportData();
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = "careeriq-my-data.json";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function onDelete(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await accountApi.deleteAccount(password, confirm);
      logout();
      navigate("/login", { replace: true });
    } catch (err) {
      setError(getApiErrorMessage(err));
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <Button variant="secondary" onClick={download} isLoading={busy} icon={<Download className="h-4 w-4" />}>
          Download my data
        </Button>
      </div>
      <form onSubmit={onDelete} className="grid max-w-md gap-3 rounded-lg border border-red-200 bg-red-50/50 p-4">
        <p className="text-sm font-medium text-red-700">Delete account</p>
        <p className="text-xs text-slate-600">
          Permanently removes your profile, resumes, applications and conversations. Recruiters: your job postings and their applications are removed too. This cannot be undone.
        </p>
        <Input label="Password" type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        <Input label='Type "DELETE" to confirm' required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        <div>
          <Button type="submit" variant="danger" isLoading={busy} disabled={confirm !== "DELETE"} icon={<Trash2 className="h-4 w-4" />}>
            Delete my account
          </Button>
        </div>
      </form>
      {error && <p className="text-sm text-red-600">{error}</p>}
    </div>
  );
}

/** Shared by candidates and recruiters. */
export function AccountPage() {
  const [profile, setProfile] = useState<AccountProfile | null>(null);
  const [error, setError] = useState<string | null>(null);

  function load() {
    setError(null);
    accountApi.get().then(setProfile).catch((e) => setError(getApiErrorMessage(e)));
  }
  useEffect(load, []);

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Account</h1>
        <p className="mt-1 text-sm text-slate-500">{profile ? `${profile.email}${profile.email_verified ? "" : " (email not verified)"}` : "Your profile and security settings."}</p>
      </div>
      {error ? (
        <ErrorState message={error} onRetry={load} />
      ) : !profile ? (
        <LoadingBlock />
      ) : (
        <>
          <Section title="Profile">
            <ProfileForm profile={profile} onSaved={setProfile} />
          </Section>
          <Section title="Password" description="Changing your password signs you out everywhere.">
            <PasswordForm />
          </Section>
          <Section title="Your data" description="Download a copy of what we store about you, or delete your account.">
            <DataAndDeletion />
          </Section>
        </>
      )}
    </div>
  );
}
