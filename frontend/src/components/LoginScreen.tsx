import { useState, useRef, useEffect, type FormEvent } from "react";
import { api } from "../api";

interface Props {
  onSuccess: () => void;
}

/** Letterhead-style access screen shown when APP_PASSWORD is enabled. */
export default function LoginScreen({ onSuccess }: Props) {
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const value = code.trim();
    if (!value || busy) return;
    setBusy(true);
    setError(null);
    try {
      await api.login(value);
      onSuccess();
    } catch (err) {
      const msg = (err as Error).message || "Login failed";
      setError(/invalid/i.test(msg) ? "That access code is not correct." : msg);
      inputRef.current?.select();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login">
      <div className="login-frame"></div>
      <div className="login-dot tl"></div>
      <div className="login-dot tr"></div>
      <div className="login-dot bl"></div>
      <div className="login-dot br"></div>

      <div className="login-inner">
        <div className="login-mark">PE</div>
        <div className="login-wordmark">Deal OS</div>
        <div className="login-rule"></div>
        <div className="login-tagline">One system, six layers.</div>
        <div className="login-note">Private Equity Operating System</div>

        <form className="login-form" onSubmit={submit}>
          <label className="login-label" htmlFor="access-code">
            Access code
          </label>
          <input
            id="access-code"
            ref={inputRef}
            className="login-input"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder="••••••"
            autoComplete="off"
            autoCapitalize="characters"
            spellCheck={false}
            maxLength={64}
            disabled={busy}
          />
          <button type="submit" className="login-btn" disabled={busy || !code.trim()}>
            {busy ? "Checking…" : "Enter workspace"}
          </button>
          <div className="login-error" role="alert">
            {error || ""}
          </div>
        </form>
      </div>

      <div className="login-foot">Private access · the code is printed in your terminal</div>
    </div>
  );
}
