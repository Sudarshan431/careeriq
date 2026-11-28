import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Input } from "../../components/ui/Input";
import { Button } from "../../components/ui/Button";
import { getApiErrorMessage } from "../../api/client";
import { authApi } from "../../api/auth";

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (password !== confirm) {
      setError("Passwords do not match.");
      return;
    }
    setLoading(true);
    try {
      await authApi.resetPassword(token, password);
      setDone(true);
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  if (!token) return <p className="text-sm text-red-600">This reset link is missing its token. Request a new one.</p>;

  return (
    <div>
      <h1 className="mb-1 text-xl font-semibold text-slate-900">Choose a new password</h1>
      {done ? (
        <p className="mt-3 text-sm text-slate-600">Your password was updated. You were signed out on all devices.</p>
      ) : (
        <>
          <p className="mb-6 text-sm text-slate-500">At least 8 characters, with letters and numbers.</p>
          <form onSubmit={onSubmit} className="flex flex-col gap-4">
            <Input label="New password" type="password" required minLength={8} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
            <Input label="Confirm new password" type="password" required autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
            {error && <p className="text-sm text-red-600">{error}</p>}
            <Button type="submit" isLoading={loading} className="w-full">
              Update password
            </Button>
          </form>
        </>
      )}
      <p className="mt-5 text-center text-sm text-slate-500">
        <Link to="/login" className="font-medium text-brand-600 hover:text-brand-700">
          Go to sign in
        </Link>
      </p>
    </div>
  );
}
