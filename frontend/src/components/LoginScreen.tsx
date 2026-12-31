import { useState, useRef, useEffect, type FormEvent } from "react";
import { api } from "../api";
import BrandMark from "../Brand";

interface Props {
  onSuccess: () => void;
}

/** Split-screen access screen shown when APP_PASSWORD is enabled. */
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
      <div className="login-shell">
        <section className="login-intro">
          <div className="login-brand">
            <BrandMark size={28} inverted />
            <span>Praes · Private workspace</span>
          </div>
          <h1 className="login-statement">One system for every layer of the deal.</h1>
          <div className="login-note">Sourcing · Screening · Due diligence · IC · Portfolio</div>
        </section>

        <section className="login-panel">
          <div className="login-panel-inner">
            <div className="login-eyebrow">Private access</div>
            <h2>Enter workspace</h2>
            <p className="login-copy">
              This workspace holds confidential deal data. Enter your access code to continue.
            </p>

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
              <div className="login-error" role="alert">
                {error || ""}
              </div>
              <button type="submit" className="login-btn" disabled={busy || !code.trim()}>
                {busy ? "Checking…" : "Enter workspace"}
              </button>
            </form>

            <div className="login-foot">
              <span>Access is reserved for the Praes team.</span>
              <a className="login-back" href="/">← Back to Praes</a>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
