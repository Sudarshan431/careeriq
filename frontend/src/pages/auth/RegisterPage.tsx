import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../../hooks/useAuth";
import { Input } from "../../components/ui/Input";
import { Button } from "../../components/ui/Button";
import { getApiErrorMessage } from "../../api/client";
import type { Role } from "../../types/auth";

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<Extract<Role, "CANDIDATE" | "RECRUITER">>("CANDIDATE");
  const [form, setForm] = useState<Record<string, string>>({});
  const set = (k: string) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setIsLoading(true);
    try {
      const optional = (k: string) => (form[k]?.trim() ? form[k].trim() : undefined);
      const common = { email, password, role, full_name: (form.full_name ?? "").trim(), phone: optional("phone"), location: optional("location") };
      await register(
        role === "CANDIDATE"
          ? {
              ...common,
              headline: optional("headline"),
              desired_role: optional("desired_role"),
              total_years_experience: form.years ? Number(form.years) : undefined,
              linkedin_url: optional("linkedin_url"),
              github_url: optional("github_url"),
            }
          : {
              ...common,
              company_name: (form.company_name ?? "").trim(),
              designation: optional("designation"),
              company_website: optional("company_website"),
              industry: optional("industry"),
              company_size: optional("company_size"),
            }
      );
      navigate(role === "RECRUITER" ? "/recruiter/dashboard" : "/candidate/dashboard", { replace: true });
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }

  return (
    <div>
      <h1 className="mb-1 text-xl font-semibold text-slate-900">Create your account</h1>
      <p className="mb-6 text-sm text-slate-500">Get started with CareerIQ.</p>
      <form onSubmit={onSubmit} className="flex flex-col gap-4">
        <Input label="Full name" required minLength={2} maxLength={120} value={form.full_name ?? ""} onChange={set("full_name")} placeholder="Your full name" />
        <Input label="Email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" />
        <Input
          label="Password"
          type="password"
          required
          minLength={8}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="At least 8 characters, letters and numbers"
        />
        <div>
          <label className="mb-1.5 block text-sm font-medium text-slate-700">I am a</label>
          <div className="grid grid-cols-2 gap-2">
            {(["CANDIDATE", "RECRUITER"] as const).map((r) => (
              <button
                type="button"
                key={r}
                onClick={() => setRole(r)}
                className={`rounded-lg border px-3 py-2 text-sm font-medium capitalize transition-colors ${
                  role === r ? "border-brand-600 bg-brand-50 text-brand-700" : "border-slate-300 text-slate-600 hover:bg-slate-50"
                }`}
              >
                {r.toLowerCase()}
              </button>
            ))}
          </div>
        </div>
        <Input label="Phone (optional)" type="tel" value={form.phone ?? ""} onChange={set("phone")} placeholder="+91 98765 43210" />
        <Input label="Location (optional)" value={form.location ?? ""} onChange={set("location")} placeholder="City, Country" />
        {role === "CANDIDATE" ? (
          <>
            <Input label="Headline (optional)" value={form.headline ?? ""} onChange={set("headline")} placeholder="e.g. Final-year CSE student" />
            <Input label="Desired role (optional)" value={form.desired_role ?? ""} onChange={set("desired_role")} placeholder="e.g. Java Developer" />
            <Input label="Years of experience (optional)" type="number" min={0} max={60} step="0.5" value={form.years ?? ""} onChange={set("years")} />
            <Input label="LinkedIn URL (optional)" type="url" value={form.linkedin_url ?? ""} onChange={set("linkedin_url")} placeholder="https://linkedin.com/in/…" />
            <Input label="GitHub URL (optional)" type="url" value={form.github_url ?? ""} onChange={set("github_url")} placeholder="https://github.com/…" />
          </>
        ) : (
          <>
            <Input label="Company name" required value={form.company_name ?? ""} onChange={set("company_name")} placeholder="Your company" />
            <Input label="Your designation (optional)" value={form.designation ?? ""} onChange={set("designation")} placeholder="e.g. Talent Acquisition Lead" />
            <Input label="Company website (optional)" type="url" value={form.company_website ?? ""} onChange={set("company_website")} placeholder="https://…" />
            <Input label="Industry (optional)" value={form.industry ?? ""} onChange={set("industry")} placeholder="e.g. Software" />
            <Input label="Company size (optional)" value={form.company_size ?? ""} onChange={set("company_size")} placeholder="e.g. 51-200" />
          </>
        )}
        {error && <p className="text-sm text-red-600">{error}</p>}
        <Button type="submit" isLoading={isLoading} className="w-full">
          Create account
        </Button>
      </form>
      <p className="mt-5 text-center text-sm text-slate-500">
        Already have an account?{" "}
        <Link to="/login" className="font-medium text-brand-600 hover:text-brand-700">
          Sign in
        </Link>
      </p>
    </div>
  );
}
