import { useState, type FormEvent } from "react";
import { Check, CheckCircle2, Loader2 } from "lucide-react";
import { publicApi, PublicApiError } from "../publicApi";
import type { TFunc } from "../i18n";
import type { Lang } from "../publicTypes";

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

interface Props {
  lang: Lang;
  t: TFunc;
}

/** Custom screening inquiry section (shared by the home and access pages). */
export default function CustomInquiry({ lang, t }: Props) {
  const [inquiry, setInquiry] = useState({ name: "", firm: "", email: "", criteria: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    if (inquiry.name.trim().length < 2) {
      setError(lang === "nl" ? "Vul je naam in." : "Enter your name.");
      return;
    }
    if (!EMAIL_RE.test(inquiry.email.trim())) {
      setError(lang === "nl" ? "Vul een geldig e-mailadres in." : "Enter a valid email address.");
      return;
    }
    if (inquiry.criteria.trim().length < 10) {
      setError(lang === "nl" ? "Beschrijf je criteria in minstens 10 tekens." : "Describe your criteria in at least 10 characters.");
      return;
    }
    setBusy(true);
    try {
      const res = await publicApi.inquiry({
        name: inquiry.name.trim(),
        firm: inquiry.firm.trim() || undefined,
        email: inquiry.email.trim(),
        criteria_text: inquiry.criteria.trim(),
        lang,
      });
      setSuccess(res.message);
    } catch (err) {
      setError(err instanceof PublicApiError ? err.message : lang === "nl" ? "Er ging iets mis." : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="section" id="maatwerk">
      <div className="site-container custom-grid">
        <div className="custom-copy">
          <div className="overline"><span className="rule" /> {t("custom.eyebrow")}</div>
          <h2 className="serif section-title">{t("custom.title")}</h2>
          <p className="section-sub">{t("custom.desc")}</p>
          <ul className="custom-points">
            {[1, 2, 3, 4].map((i) => (
              <li key={i}><Check size={15} /> {t(`pricing.card3.f${i}`)}</li>
            ))}
          </ul>
          <p className="custom-note">{t("custom.note")}</p>
        </div>

        <div className="custom-form-card">
          {success ? (
            <div className="form-success" role="status">
              <CheckCircle2 size={28} />
              <h3 className="serif">{lang === "nl" ? "Aanvraag ontvangen" : "Request received"}</h3>
              <p>{success}</p>
            </div>
          ) : (
            <form onSubmit={submit} noValidate>
              <div className="form-row">
                <label className="field">
                  <span>{t("custom.name")}</span>
                  <input
                    type="text"
                    autoComplete="name"
                    placeholder={t("custom.namePh")}
                    value={inquiry.name}
                    onChange={(e) => setInquiry({ ...inquiry, name: e.target.value })}
                    maxLength={120}
                    required
                  />
                </label>
                <label className="field">
                  <span>{t("custom.firm")}</span>
                  <input
                    type="text"
                    autoComplete="organization"
                    placeholder={t("custom.firmPh")}
                    value={inquiry.firm}
                    onChange={(e) => setInquiry({ ...inquiry, firm: e.target.value })}
                    maxLength={160}
                  />
                </label>
              </div>
              <label className="field">
                <span>{t("custom.email")}</span>
                <input
                  type="email"
                  autoComplete="email"
                  placeholder={t("custom.emailPh")}
                  value={inquiry.email}
                  onChange={(e) => setInquiry({ ...inquiry, email: e.target.value })}
                  maxLength={254}
                  required
                />
              </label>
              <label className="field">
                <span>{t("custom.criteria")}</span>
                <textarea
                  rows={5}
                  placeholder={t("custom.criteriaPh")}
                  value={inquiry.criteria}
                  onChange={(e) => setInquiry({ ...inquiry, criteria: e.target.value })}
                  maxLength={2000}
                  required
                />
              </label>
              {error && <div className="form-error" role="alert">{error}</div>}
              <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={busy}>
                {busy ? <Loader2 size={16} className="spin" /> : null}
                {busy ? t("custom.sending") : t("custom.cta")}
              </button>
            </form>
          )}
        </div>
      </div>
    </section>
  );
}
