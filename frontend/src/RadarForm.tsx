import { useState, type FormEvent } from "react";
import { ArrowRight, Loader2 } from "lucide-react";
import { navigate, publicApi, PublicApiError } from "./publicApi";
import type { TFunc } from "./i18n";
import type { Lang, PublicConfig, RadarCreateResponse } from "./publicTypes";

function toNumberOrNull(value: string): number | null {
  if (!value.trim()) return null;
  const n = Number(value.replace(",", "."));
  return Number.isFinite(n) && n >= 0 ? n : null;
}

interface Props {
  config: PublicConfig;
  lang: Lang;
  t: TFunc;
  onCreated?: (res: RadarCreateResponse) => void;
}

export function RadarForm({ config, lang, t, onCreated }: Props) {
  const [companyName, setCompanyName] = useState("");
  const [sectors, setSectors] = useState<string[]>([]);
  const [region, setRegion] = useState("all");
  const [minEquity, setMinEquity] = useState("");
  const [minNetIncome, setMinNetIncome] = useState("");
  const [minYears, setMinYears] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const toggleSector = (id: string) => {
    setSectors((cur) => (cur.includes(id) ? cur.filter((s) => s !== id) : [...cur, id]));
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    if (sectors.length === 0) {
      setError(lang === "nl" ? "Kies minstens één sector." : "Pick at least one sector.");
      return;
    }
    setBusy(true);
    try {
      const res = await publicApi.createRadar({
        company_name: companyName.trim() || undefined,
        lang,
        sector_nace_codes: sectors,
        region,
        min_equity_eur: toNumberOrNull(minEquity),
        min_net_income_eur: toNumberOrNull(minNetIncome),
        min_years_active: toNumberOrNull(minYears),
      });
      if (onCreated) onCreated(res);
      else navigate(res.radar_url);
    } catch (err) {
      setError(err instanceof PublicApiError ? err.message : lang === "nl" ? "Er ging iets mis. Probeer opnieuw." : "Something went wrong. Please try again.");
      setBusy(false);
    }
  };

  return (
    <form className="radar-form" onSubmit={submit} noValidate>
      <label className="field">
        <span>{t("modal.radar.company")}</span>
        <input
          type="text"
          autoComplete="organization"
          placeholder={t("modal.radar.companyPh")}
          value={companyName}
          onChange={(e) => setCompanyName(e.target.value)}
          maxLength={200}
        />
      </label>

      <fieldset className="field sectors-field">
        <legend>{t("modal.radar.sectors")}</legend>
        <div className="sector-grid">
          {config.presets.map((p) => {
            const active = sectors.includes(p.id);
            return (
              <button
                type="button"
                key={p.id}
                className={`sector-chip ${active ? "active" : ""}`}
                aria-pressed={active}
                onClick={() => toggleSector(p.id)}
              >
                {lang === "nl" ? p.label_nl : p.label_en}
              </button>
            );
          })}
        </div>
        <span className="field-hint">{t("modal.radar.sectorsHint")}</span>
      </fieldset>

      <div className="form-row form-row-2">
        <label className="field">
          <span>{t("modal.radar.region")}</span>
          <select value={region} onChange={(e) => setRegion(e.target.value)}>
            {config.regions.map((r) => (
              <option key={r.id} value={r.id}>
                {lang === "nl" ? r.label_nl : r.label_en}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>{t("modal.radar.minYears")} <em>({t("modal.radar.optional")})</em></span>
          <input
            type="number"
            min={0}
            max={200}
            inputMode="numeric"
            placeholder="5"
            value={minYears}
            onChange={(e) => setMinYears(e.target.value)}
          />
        </label>
      </div>
      <div className="form-row">
        <label className="field">
          <span>{t("modal.radar.minEquity")} <em>({t("modal.radar.optional")})</em></span>
          <input
            type="number"
            min={0}
            inputMode="numeric"
            placeholder="500000"
            value={minEquity}
            onChange={(e) => setMinEquity(e.target.value)}
          />
        </label>
        <label className="field">
          <span>{t("modal.radar.minNetIncome")} <em>({t("modal.radar.optional")})</em></span>
          <input
            type="number"
            min={0}
            inputMode="numeric"
            placeholder="100000"
            value={minNetIncome}
            onChange={(e) => setMinNetIncome(e.target.value)}
          />
        </label>
      </div>

      {error && <div className="form-error" role="alert">{error}</div>}

      <button type="submit" className="btn btn-primary btn-block btn-lg" disabled={busy}>
        {busy ? <Loader2 size={16} className="spin" /> : <ArrowRight size={15} />}
        {busy ? t("modal.radar.scanning") : t("modal.radar.submit")}
      </button>
      {busy && <p className="pay-secure">{t("modal.radar.scanningNote")}</p>}
      {!busy && <p className="pay-secure">{t("modal.radar.secure")}</p>}
    </form>
  );
}
