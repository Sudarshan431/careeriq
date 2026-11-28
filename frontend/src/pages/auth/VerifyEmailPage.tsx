import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { getApiErrorMessage } from "../../api/client";
import { authApi } from "../../api/auth";

export function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = params.get("token");
  const [state, setState] = useState<"working" | "ok" | "error">(token ? "working" : "error");
  const [message, setMessage] = useState(token ? "" : "This verification link is missing its token.");
  const ran = useRef(false); // links are single-use: don't let React strict-mode fire it twice

  useEffect(() => {
    if (!token || ran.current) return;
    ran.current = true;
    authApi
      .verifyEmail(token)
      .then(() => setState("ok"))
      .catch((e) => {
        setState("error");
        setMessage(getApiErrorMessage(e));
      });
  }, [token]);

  return (
    <div>
      <h1 className="mb-3 text-xl font-semibold text-slate-900">Email verification</h1>
      {state === "working" && <p className="text-sm text-slate-500">Verifying…</p>}
      {state === "ok" && <p className="text-sm text-green-700">Your email address is verified. You can sign in now.</p>}
      {state === "error" && <p className="text-sm text-red-600">{message}</p>}
      <p className="mt-5 text-center text-sm text-slate-500">
        <Link to="/login" className="font-medium text-brand-600 hover:text-brand-700">
          Go to sign in
        </Link>
      </p>
    </div>
  );
}
